#!/usr/bin/env python3
"""Measure verified V4ValueNetwork latency and empirical CRN variance reduction."""

from __future__ import annotations
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np
import torch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from alphable.engine.game_state import GameState
from alphable.engine.magpie_bindings import MagpieEngine
from alphable.models.belief_net import BayesianRackInference
from alphable.models.value_net import V4ValueNetwork
from alphable.platform.eval import GameSimulator
from alphable.platform.policies import build_policy
from alphable.search.bams import BAMSConfig

CKPT_PATH = REPO_ROOT / "alphable/models/checkpoints/v4_value_net_best.pt"
OUT_PATH = REPO_ROOT / "data/audit/m5_verified_telemetry.json"


def load_model(device: str) -> V4ValueNetwork:
    model = V4ValueNetwork(board_channels=32, state_dim=64, feature_dim=512, num_heads=8)
    ckpt = torch.load(CKPT_PATH, map_location=device, weights_only=False)
    model.load_state_dict(ckpt.get("model_state_dict", ckpt))
    return model.to(device).eval()


def bench_latency(device: str, batches=(1, 15, 100), warmup: int = 10, iters: int = 50) -> Dict[str, Any]:
    model = load_model(device)
    is_cuda = device.startswith("cuda")
    out: Dict[str, Any] = {}
    with torch.no_grad():
        for b in batches:
            boards = torch.randn(b, 32, 15, 15, device=device)
            states = torch.randn(b, 64, device=device)
            for _ in range(warmup):
                model.evaluate_batch(boards, states)
            if is_cuda:
                torch.cuda.synchronize()
            times_ms: List[float] = []
            for _ in range(iters):
                t0 = time.perf_counter()
                model.evaluate_batch(boards, states)
                if is_cuda:
                    torch.cuda.synchronize()
                times_ms.append((time.perf_counter() - t0) * 1000.0)
            arr = np.asarray(times_ms)
            out[f"batch_{b}"] = {
                "batch_size": b,
                "mean_ms": round(float(arr.mean()), 4),
                "median_ms": round(float(np.median(arr)), 4),
                "std_ms": round(float(arr.std(ddof=1)), 4),
                "p95_ms": round(float(np.percentile(arr, 95)), 4),
            }
    return out


def sample_midgame_positions(engine: MagpieEngine, target_positions: int = 35) -> List[tuple]:
    sim = GameSimulator(engine, lexicon="CSW24")
    p1_base, _, _ = build_policy(engine, spec="static-magpie", device="cpu")
    p2_base, _, _ = build_policy(engine, spec="static-magpie", device="cpu")
    positions: List[tuple] = []
    seed = 70000
    while len(positions) < target_positions:
        turns = [0]

        def hook(state: GameState):
            turns[0] += 1
            if turns[0] in (4, 7) and 18 <= state.bag_count <= 70 and sum(state.unseen_counts.values()) > 7:
                cands = engine.generate_moves(game_state=state, max_candidates=10)
                if len(cands) >= 4 and len(positions) < target_positions:
                    hidden = GameState(
                        board=state.board, rack=state.rack, opp_rack=[],
                        score=state.score, opp_score=state.opp_score,
                        scoreless_turns=state.scoreless_turns, bag_count=state.bag_count, lexicon=state.lexicon,
                    )
                    positions.append((hidden, cands[:4]))
            return p1_base(state)

        sim.play_game(hook, p2_base, seed=seed)
        seed += 1
    return positions


def eval_candidates(
    engine: MagpieEngine,
    model: V4ValueNetwork,
    state: GameState,
    cands: List[Any],
    racks: List[str],
    cfg: BAMSConfig,
) -> np.ndarray:
    scores = np.zeros((len(cands), len(racks)), dtype=np.float64)
    eval_states, mapping = [], []
    for c_idx, cand in enumerate(cands):
        after = state.apply_move(cand)
        for s_idx, opp_r in enumerate(racks):
            reply = engine.best_reply(after, opp_r)
            opp_score = reply.score if (reply is not None and reply.is_placement) else 0
            res_state = after.apply_move(reply) if (reply is not None and reply.is_placement) else after
            scores[c_idx, s_idx] = float(
                cfg.static_equity_weight * cand.equity - cfg.opp_penalty_weight * opp_score
            )
            eval_states.append(res_state)
            mapping.append((c_idx, s_idx))
    boards = torch.stack([s.to_board_tensor() for s in eval_states])
    vecs = torch.stack([s.to_state_vector() for s in eval_states])
    with torch.no_grad():
        vals = model.evaluate_batch(boards, vecs).squeeze(1).cpu().numpy()
    for idx, (c_idx, s_idx) in enumerate(mapping):
        scores[c_idx, s_idx] += cfg.value_weight * float(vals[idx])
    return scores


def measure_crn(num_positions: int = 50, num_samples: int = 24) -> Dict[str, Any]:
    cfg = BAMSConfig(device="cpu")
    engine = MagpieEngine(lexicon="CSW24")
    model = load_model("cpu")
    belief = BayesianRackInference()
    positions = sample_midgame_positions(engine, target_positions=num_positions)
    rhos, var_crn, var_irn, var_theory = [], [], [], []
    for p_idx, (state, cands) in enumerate(positions):
        racks_a = ["".join(r) for r in belief.sample_opponent_racks(state, num_samples=num_samples, seed=1000 + p_idx)]
        racks_b = ["".join(r) for r in belief.sample_opponent_racks(state, num_samples=num_samples, seed=50000 + p_idx)]
        va = eval_candidates(engine, model, state, cands, racks_a, cfg)
        vb = eval_candidates(engine, model, state, cands, racks_b, cfg)
        for i in range(len(cands)):
            for j in range(i + 1, len(cands)):
                x, y, y_ind = va[i], va[j], vb[j]
                var_crn.append(float(np.var(x - y, ddof=1)))
                var_irn.append(float(np.var(x - y_ind, ddof=1)))
                var_theory.append(float(np.var(x, ddof=1) + np.var(y, ddof=1)))
                if np.std(x) > 1e-9 and np.std(y) > 1e-9:
                    rhos.append(float(np.corrcoef(x, y)[0, 1]))
    engine.close()
    m_crn, m_irn, m_th = float(np.mean(var_crn)), float(np.mean(var_irn)), float(np.mean(var_theory))
    return {
        "num_positions": len(positions),
        "num_candidate_pairs": len(var_crn),
        "num_valid_corr_pairs": len(rhos),
        "samples_per_candidate": num_samples,
        "static_equity_weight": cfg.static_equity_weight,
        "opp_penalty_weight": cfg.opp_penalty_weight,
        "value_weight": cfg.value_weight,
        "pearson_rho_mean": round(float(np.mean(rhos)), 4),
        "pearson_rho_median": round(float(np.median(rhos)), 4),
        "pearson_rho_std": round(float(np.std(rhos, ddof=1)), 4),
        "mean_var_delta_crn": round(m_crn, 4),
        "mean_var_delta_irn_empirical": round(m_irn, 4),
        "mean_var_delta_irn_theoretical": round(m_th, 4),
        "var_ratio_crn_over_irn_empirical": round(m_crn / m_irn, 4),
        "var_ratio_crn_over_irn_theoretical": round(m_crn / m_th, 4),
        "variance_reduction_pct_empirical": round((1.0 - m_crn / m_irn) * 100.0, 2),
        "variance_reduction_pct_theoretical": round((1.0 - m_crn / m_th) * 100.0, 2),
    }


def main() -> None:
    cpu_lat = bench_latency("cpu")
    gpu_lat: Optional[Dict[str, Any]] = None
    gpu_note = "CUDA not available"
    if torch.cuda.is_available():
        try:
            gpu_lat = bench_latency("cuda")
            gpu_note = f"Measured on {torch.cuda.get_device_name(0)}"
        except Exception as exc:
            gpu_note = f"CUDA runtime unavailable ({type(exc).__name__}: {exc})"
    payload = {
        "meta": {
            "checkpoint": str(CKPT_PATH.relative_to(REPO_ROOT)),
            "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "warmup_iters": 10,
            "timed_iters": 50,
            "cpu_threads": torch.get_num_threads(),
        },
        "inference_latency": {"cpu": cpu_lat, "gpu": gpu_lat, "gpu_note": gpu_note},
        "crn_variance_reduction": measure_crn(),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
