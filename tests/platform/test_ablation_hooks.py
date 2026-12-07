import json
import os
from unittest.mock import patch

import pytest

from alphable.cli import build_parser, cmd_tournament
from alphable.engine.game_state import GameState
from alphable.engine.magpie_bindings import MagpieEngine
from alphable.platform.eval import GameSimulator, _run_duplicate_pair_worker
from alphable.platform.policies import build_policy, resolve_preset


def test_magpie_matched_preset_exists():
    canonical, info = resolve_preset("magpie-matched")
    assert canonical == "magpie-matched"
    assert info["config"]["max_candidates"] == 8
    assert info["config"]["sim_iterations"] == 35


def test_eval_tracks_latency_and_updates_belief_tracker():
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    eng1 = MagpieEngine(lexicon="CSW24")
    eng2 = MagpieEngine(lexicon="CSW24")
    p1, _, _ = build_policy(eng1, spec="latest", device="cpu")
    p2, _, _ = build_policy(eng2, spec="magpie", device="cpu")
    sim = GameSimulator(eng1, lexicon="CSW24")
    res = sim.play_game(p1, p2, seed=1000, max_turns=4)
    assert "p1_mean_ms" in res and res["p1_mean_ms"] > 0
    assert "p2_mean_ms" in res and res["p2_mean_ms"] >= 0
    assert "p1_endgame_fallbacks" in res
    assert "p2_endgame_fallbacks" in res
    assert len(p1.__self__.opp_tracker.history) >= 1
    eng1.close()
    eng2.close()


def test_magpie_matched_policy_and_endgame_fallback_flag():
    eng = MagpieEngine(lexicon="CSW24")
    pol, name, short = build_policy(eng, spec="magpie-matched", device="cpu")
    assert short == "MAGPIE-Matched"
    assert "Matched" in name

    # Force an endgame state (bag_count == 0, opp_rack non-empty) and mock solve_endgame failure
    state = GameState(
        board=[[None] * 15 for _ in range(15)],
        rack=list("RETINAS"),
        opp_rack=list("AEIOURS"),
        bag_count=0,
        lexicon="CSW24",
    )
    with patch.object(eng, "solve_endgame", side_effect=RuntimeError("mock failure")):
        move, meta = pol(state)
    assert move is not None
    assert meta.get("endgame_fallback") is True
    eng.close()


def test_cli_tournament_start_seed_and_overrides():
    parser = build_parser()
    args = parser.parse_args([
        "tournament",
        "--model", "latest",
        "--opponent", "magpie-matched",
        "--games", "2",
        "--duplicate",
        "--parallel",
        "--start-seed", "2500",
        "--p1-overrides", json.dumps({"value_weight": 0.0, "use_belief_tracker": False}),
        "--p2-overrides", json.dumps({"sim_iterations": 20}),
        "--no-save",
    ])
    assert args.start_seed == 2500

    with patch("alphable.cli.run_parallel_duplicate_tournament") as mock_parallel:
        mock_parallel.return_value = {
            "p1_name": "P1", "p1_short": "P1", "p2_name": "P2", "p2_short": "P2",
            "total_games": 2, "duplicate_pairs": 1, "duration_seconds": 0.1, "seconds_per_game": 0.05,
            "p1_pair_wins": 1, "p2_pair_wins": 0, "pair_draws": 0, "pair_win_pct": 100.0,
            "ci95_win_pct": 0.0, "p1_mean_score": 400.0, "p2_mean_score": 350.0,
            "p1_bingos_per_game": 1.0, "p2_bingos_per_game": 0.0,
            "net_spread_mean": 50.0, "net_spread_ci95": 0.0, "t_statistic": 1.0, "p_value": 0.5,
            "phase_means": {"opening": 0.0, "midgame": 0.0, "pre_endgame": 0.0, "endgame": 0.0},
            "pair_records": [],
        }
        cmd_tournament(args)
        mock_parallel.assert_called_once()
        kw = mock_parallel.call_args.kwargs
        assert kw["start_seed"] == 2500
        assert kw["p1_kwargs"]["value_weight"] == 0.0
        assert kw["p1_kwargs"]["use_belief_tracker"] is False
        assert kw["p2_kwargs"]["sim_iterations"] == 20


def test_hybrid_pimc_skips_belief_tracker_and_reset_clears_history():
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    eng1 = MagpieEngine(lexicon="CSW24")
    eng2 = MagpieEngine(lexicon="CSW24")
    p_hybrid, _, _ = build_policy(eng1, spec="hybrid-pimc", overrides={"sim_iterations": 2}, device="cpu")
    p_greedy, _, _ = build_policy(eng2, spec="greedy", device="cpu")
    sim = GameSimulator(eng1, lexicon="CSW24")

    # Pre-seed history to verify play_game resets opp_tracker at start
    p_hybrid.__self__.opp_tracker.history.append({"dummy": True})
    sim.play_game(p_hybrid, p_greedy, seed=1000, max_turns=2)
    assert len(p_hybrid.__self__.opp_tracker.history) == 0

    eng1.close()
    eng2.close()


def test_duplicate_pair_worker_surfaces_latency_and_fallbacks():
    rec = _run_duplicate_pair_worker({
        "pair_idx": 0,
        "seed": 1000,
        "p1_spec": "greedy",
        "p2_spec": "magpie",
        "lexicon": "CSW24",
        "device": "cpu",
    })
    assert "p1_mean_move_ms" in rec and rec["p1_mean_move_ms"] >= 0
    assert "p2_mean_move_ms" in rec and rec["p2_mean_move_ms"] >= 0
    assert rec["p1_endgame_fallbacks"] == 0
    assert rec["p2_endgame_fallbacks"] == 0


def test_cli_invalid_json_overrides_raises_value_error():
    parser = build_parser()
    args = parser.parse_args([
        "tournament",
        "--p1-overrides", "{not-json",
        "--no-save",
    ])
    with pytest.raises(ValueError, match="Invalid JSON"):
        cmd_tournament(args)

