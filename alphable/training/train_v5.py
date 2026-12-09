"""
Alphable V5 Multi-Head Value & Win-Probability Training Pipeline.

Trains V5ValueNetwork on PIMC residual distillation datasets with strict
game_id split isolation, combined Huber + BCEWithLogits loss, and offline
Gate 2 evaluation (residual correlation, win-probability Brier score, and
Top-8 PIMC recall lift over static KLV+PAT).
"""

from __future__ import annotations

import argparse
import os
import time
from collections import defaultdict
from typing import Any, Dict, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader, Dataset

from alphable.models.v5_value_net import V5ValueNetwork


class PIMCValueDataset(Dataset):
    """PyTorch Dataset loading PIMC residual distillation splits."""

    def __init__(self, npz_path: str):
        data = np.load(npz_path)
        self.board_tensors = torch.from_numpy(data["board_tensors"])
        self.state_vectors = torch.from_numpy(data["state_vectors"]).float()
        self.static_equities = torch.from_numpy(data["static_equities"]).float()
        self.static_equity_norm = (self.static_equities / 50.0).unsqueeze(1)
        self.delta_targets = torch.from_numpy(data["delta_targets"]).float().unsqueeze(1)
        self.win_prob_targets = (
            torch.from_numpy(data["win_prob_targets"]).float().unsqueeze(1)
        )
        self.game_ids = np.asarray(data["game_ids"], dtype=np.int64)
        self.turn_ids = np.asarray(data["turn_ids"], dtype=np.int64)

    def __len__(self) -> int:
        return len(self.delta_targets)

    def __getitem__(
        self, idx: int
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        return (
            self.board_tensors[idx].float(),
            self.state_vectors[idx],
            self.static_equity_norm[idx],
            self.delta_targets[idx],
            self.win_prob_targets[idx],
        )


def _check_game_id_disjointness(
    splits: Dict[str, PIMCValueDataset],
) -> None:
    """Raises ValueError if any two splits share a game_id."""
    names = list(splits.keys())
    game_sets = {name: set(ds.game_ids.tolist()) for name, ds in splits.items()}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            overlap = game_sets[a] & game_sets[b]
            if overlap:
                sample_ids = sorted(overlap)[:5]
                raise ValueError(
                    f"Split leakage detected: {a} and {b} share game_id(s) {sample_ids}"
                )


def _safe_pearsonr(x: np.ndarray, y: np.ndarray) -> float:
    """Computes Pearson correlation, returning 0.0 on degenerate inputs."""
    if len(x) < 2 or np.std(x) < 1e-12 or np.std(y) < 1e-12:
        return 0.0
    corr = float(np.corrcoef(x, y)[0, 1])
    return 0.0 if np.isnan(corr) else corr


@torch.no_grad()
def evaluate_offline_gate(
    model: nn.Module,
    npz_path: str,
    device: torch.device,
    batch_size: int = 512,
) -> Dict[str, float]:
    """
    Evaluates offline Gate 2 metrics on a split grouped by (game_id, turn_id):
    - residual_corr: Pearson r between pred_delta and delta_targets
    - wp_brier: Brier score MSE(sigmoid(wp_logit), win_prob_targets)
    - top8_pimc_recall_lift: Top-8 recall of ground-truth top-1 PIMC move using
      (static_equity + 25.0 * pred_delta) minus static_equity alone.
    """
    model.eval()
    ds = PIMCValueDataset(npz_path)
    loader = DataLoader(ds, batch_size=batch_size, shuffle=False)

    all_pred_delta = []
    all_pred_wp = []

    for boards, states, static_norm, _, _ in loader:
        boards = boards.to(device)
        states = states.to(device)
        static_norm = static_norm.to(device)
        pred_delta, wp_logit = model(boards, states, static_norm)
        all_pred_delta.append(pred_delta.squeeze(1).cpu().numpy())
        all_pred_wp.append(torch.sigmoid(wp_logit).squeeze(1).cpu().numpy())

    pred_delta_arr = np.concatenate(all_pred_delta) if all_pred_delta else np.empty((0,))
    pred_wp_arr = np.concatenate(all_pred_wp) if all_pred_wp else np.empty((0,))

    delta_targets_arr = ds.delta_targets.squeeze(1).numpy()
    wp_targets_arr = ds.win_prob_targets.squeeze(1).numpy()
    static_arr = ds.static_equities.numpy()

    residual_corr = _safe_pearsonr(pred_delta_arr, delta_targets_arr)
    wp_brier = (
        float(np.mean((pred_wp_arr - wp_targets_arr) ** 2))
        if len(wp_targets_arr) > 0
        else 0.0
    )

    # Group candidate indices by (game_id, turn_id)
    groups: Dict[Tuple[int, int], list[int]] = defaultdict(list)
    for idx in range(len(ds)):
        groups[(int(ds.game_ids[idx]), int(ds.turn_ids[idx]))].append(idx)

    neural_hits = []
    static_hits = []
    for idxs in groups.values():
        idx_arr = np.asarray(idxs, dtype=np.int64)
        gt_equity = static_arr[idx_arr] + 25.0 * delta_targets_arr[idx_arr]
        gt_top1 = int(np.argmax(gt_equity))

        neural_scores = static_arr[idx_arr] + 25.0 * pred_delta_arr[idx_arr]
        static_scores = static_arr[idx_arr]

        neural_top8 = set(np.argsort(-neural_scores)[:8].tolist())
        static_top8 = set(np.argsort(-static_scores)[:8].tolist())

        neural_hits.append(1.0 if gt_top1 in neural_top8 else 0.0)
        static_hits.append(1.0 if gt_top1 in static_top8 else 0.0)

    top8_lift = (
        float(np.mean(neural_hits) - np.mean(static_hits)) if neural_hits else 0.0
    )

    return {
        "residual_corr": residual_corr,
        "wp_brier": wp_brier,
        "top8_pimc_recall_lift": top8_lift,
    }


def _compute_loss(
    pred_delta: torch.Tensor,
    wp_logit: torch.Tensor,
    delta_target: torch.Tensor,
    wp_target: torch.Tensor,
    huber_fn: nn.Module,
    bce_fn: nn.Module,
) -> torch.Tensor:
    return huber_fn(pred_delta, delta_target) + 0.5 * bce_fn(wp_logit, wp_target)


def train_v5_network(
    train_path: str = "data/pimc_v5/train_pimc.npz",
    val_path: str = "data/pimc_v5/val_pimc.npz",
    test_path: Optional[str] = None,
    checkpoint_dir: str = "alphable/models/checkpoints",
    epochs: int = 25,
    batch_size: int = 512,
    lr: float = 3e-4,
    weight_decay: float = 1e-4,
    device_str: str = "cuda",
) -> Dict[str, Any]:
    """Trains V5ValueNetwork, saves best + TorchScript checkpoints, and runs Gate 2."""
    device = torch.device(
        device_str if (device_str == "cpu" or torch.cuda.is_available()) else "cpu"
    )

    train_dataset = PIMCValueDataset(train_path)
    val_dataset = PIMCValueDataset(val_path)
    splits: Dict[str, PIMCValueDataset] = {"train": train_dataset, "val": val_dataset}
    if test_path is not None:
        splits["test"] = PIMCValueDataset(test_path)
    _check_game_id_disjointness(splits)

    pin_mem = device.type == "cuda"
    drop_last = len(train_dataset) >= batch_size
    train_loader = DataLoader(
        train_dataset,
        batch_size=batch_size,
        shuffle=True,
        drop_last=drop_last,
        pin_memory=pin_mem,
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=batch_size,
        shuffle=False,
        pin_memory=pin_mem,
    )

    model = V5ValueNetwork(board_channels=32, state_dim=64, feature_dim=512, num_heads=8)
    model.to(device)

    huber_fn = nn.HuberLoss(delta=0.1)
    bce_fn = nn.BCEWithLogitsLoss()
    optimizer = AdamW(model.parameters(), lr=lr, weight_decay=weight_decay)
    scheduler = CosineAnnealingLR(optimizer, T_max=max(epochs, 1), eta_min=1e-6)

    os.makedirs(checkpoint_dir, exist_ok=True)
    best_checkpoint_path = os.path.join(checkpoint_dir, "v5_value_net_best.pt")
    compiled_path = os.path.join(checkpoint_dir, "v5_value_net_compiled.pt")

    best_val_loss = float("inf")
    history = []

    for epoch in range(1, epochs + 1):
        model.train()
        epoch_train_loss = 0.0
        seen = 0
        t0 = time.time()

        for boards, states, static_norm, delta_t, wp_t in train_loader:
            boards = boards.to(device)
            states = states.to(device)
            static_norm = static_norm.to(device)
            delta_t = delta_t.to(device)
            wp_t = wp_t.to(device)

            optimizer.zero_grad()
            pred_delta, wp_logit = model(boards, states, static_norm)
            loss = _compute_loss(pred_delta, wp_logit, delta_t, wp_t, huber_fn, bce_fn)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            optimizer.step()

            bs = len(delta_t)
            epoch_train_loss += loss.item() * bs
            seen += bs

        scheduler.step()
        train_loss = epoch_train_loss / max(seen, 1)

        model.eval()
        val_loss_sum = 0.0
        with torch.no_grad():
            for boards, states, static_norm, delta_t, wp_t in val_loader:
                boards = boards.to(device)
                states = states.to(device)
                static_norm = static_norm.to(device)
                delta_t = delta_t.to(device)
                wp_t = wp_t.to(device)

                pred_delta, wp_logit = model(boards, states, static_norm)
                loss = _compute_loss(
                    pred_delta, wp_logit, delta_t, wp_t, huber_fn, bce_fn
                )
                val_loss_sum += loss.item() * len(delta_t)

        val_loss = val_loss_sum / max(len(val_dataset), 1)
        elapsed = time.time() - t0
        print(
            f"Epoch {epoch:02d}/{epochs:02d} [{elapsed:.1f}s] "
            f"Train Loss: {train_loss:.5f} | Val Loss: {val_loss:.5f}"
        )
        history.append(
            {"epoch": epoch, "train_loss": train_loss, "val_loss": val_loss}
        )

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            torch.save(
                {
                    "epoch": epoch,
                    "model_state_dict": model.state_dict(),
                    "val_loss": best_val_loss,
                    "config": {
                        "board_channels": 32,
                        "state_dim": 64,
                        "feature_dim": 512,
                        "num_heads": 8,
                    },
                },
                best_checkpoint_path,
            )

    if os.path.exists(best_checkpoint_path):
        ckpt = torch.load(best_checkpoint_path, map_location=device, weights_only=True)
        model.load_state_dict(ckpt["model_state_dict"])

    model.eval()
    example_b = torch.zeros(1, 32, 15, 15, device=device)
    example_s = torch.zeros(1, 64, device=device)
    example_st = torch.zeros(1, 1, device=device)
    with torch.no_grad():
        traced = torch.jit.trace(model, (example_b, example_s, example_st))
        traced.save(compiled_path)

    eval_path = test_path if test_path is not None else val_path
    gate_metrics = evaluate_offline_gate(
        model, eval_path, device=device, batch_size=batch_size
    )

    return {
        "best_val_loss": best_val_loss,
        "checkpoint_path": best_checkpoint_path,
        "compiled_path": compiled_path,
        "residual_corr": gate_metrics["residual_corr"],
        "wp_brier": gate_metrics["wp_brier"],
        "top8_pimc_recall_lift": gate_metrics["top8_pimc_recall_lift"],
        "history": history,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Alphable V5 Value Network")
    parser.add_argument("--train-path", type=str, default="data/pimc_v5/train_pimc.npz")
    parser.add_argument("--val-path", type=str, default="data/pimc_v5/val_pimc.npz")
    parser.add_argument("--test-path", type=str, default=None)
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--batch-size", type=int, default=512)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--device", type=str, default="cuda")
    parser.add_argument(
        "--checkpoint-dir", type=str, default="alphable/models/checkpoints"
    )
    args = parser.parse_args()

    res = train_v5_network(
        train_path=args.train_path,
        val_path=args.val_path,
        test_path=args.test_path,
        checkpoint_dir=args.checkpoint_dir,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        device_str=args.device,
    )
    print(
        f"Gate 2 metrics: residual_corr={res['residual_corr']:.4f}, "
        f"wp_brier={res['wp_brier']:.4f}, "
        f"top8_pimc_recall_lift={res['top8_pimc_recall_lift']:+.4f}"
    )


if __name__ == "__main__":
    main()
