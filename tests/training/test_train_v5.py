from pathlib import Path
import numpy as np
import pytest
import torch

from alphable.models.v5_value_net import V5ValueNetwork
from alphable.training.generate_pimc_dataset import generate_pimc_distillation_dataset
from alphable.training.train_v5 import train_v5_network


def test_v5_network_shapes_and_bounds():
    net = V5ValueNetwork()
    b = torch.zeros(4, 32, 15, 15)
    s = torch.zeros(4, 64)
    st = torch.zeros(4, 1)
    delta, wp_logit = net(b, s, st)
    assert delta.shape == (4, 1)
    assert wp_logit.shape == (4, 1)
    assert torch.all(delta >= -1.0) and torch.all(delta <= 1.0)


def test_v5_training_end_to_end_and_gate_metrics(tmp_path: Path):
    ds_dir = tmp_path / "ds"
    ckpt_dir = tmp_path / "ckpt"
    generate_pimc_distillation_dataset(
        num_games=4,
        output_dir=str(ds_dir),
        max_candidates=6,
        sim_iterations=5,
        workers=2,
        start_seed=920000,
        sample_every_n_turns=4,
    )
    res = train_v5_network(
        train_path=str(ds_dir / "train_pimc.npz"),
        val_path=str(ds_dir / "val_pimc.npz"),
        test_path=str(ds_dir / "test_pimc.npz"),
        checkpoint_dir=str(ckpt_dir),
        epochs=2,
        batch_size=16,
        device_str="cpu",
    )
    assert (ckpt_dir / "v5_value_net_best.pt").exists()
    assert (ckpt_dir / "v5_value_net_compiled.pt").exists()
    assert "residual_corr" in res
    assert "wp_brier" in res
    assert "top8_pimc_recall_lift" in res


def test_train_v5_rejects_game_id_leakage(tmp_path: Path):
    n = 8
    payload = {
        "board_tensors": np.zeros((n, 32, 15, 15), dtype=np.float32),
        "state_vectors": np.zeros((n, 64), dtype=np.float32),
        "static_equities": np.zeros((n,), dtype=np.float32),
        "delta_targets": np.zeros((n,), dtype=np.float32),
        "win_prob_targets": np.full((n,), 0.5, dtype=np.float32),
        "game_ids": np.array([1, 1, 1, 1, 2, 2, 2, 2], dtype=np.int64),
        "turn_ids": np.array([1, 1, 2, 2, 1, 1, 2, 2], dtype=np.int64),
    }
    train_npz = tmp_path / "train.npz"
    val_npz = tmp_path / "val.npz"
    np.savez(train_npz, **payload)
    # Overlap on game_id=2
    val_payload = dict(payload)
    val_payload["game_ids"] = np.array([2, 2, 2, 2, 3, 3, 3, 3], dtype=np.int64)
    np.savez(val_npz, **val_payload)

    with pytest.raises(ValueError, match="game_id"):
        train_v5_network(
            train_path=str(train_npz),
            val_path=str(val_npz),
            checkpoint_dir=str(tmp_path / "ckpt"),
            epochs=1,
            batch_size=4,
            device_str="cpu",
        )
