from unittest.mock import patch

from alphable.engine.game_state import GameState
from alphable.engine.magpie_bindings import MagpieEngine
from alphable.models.v5_value_net import V5ValueNetwork
from alphable.platform.policies import build_policy, resolve_preset
from alphable.search.bams import BAMSConfig, BAMSSearch


def _sample_midgame_state(opp_rack=None) -> GameState:
    board = [[None for _ in range(15)] for _ in range(15)]
    board[7][7] = "A"
    return GameState(
        board=board,
        rack=list("AEIRST?"),
        opp_rack=list(opp_rack) if opp_rack is not None else [],
        bag_count=85,
        lexicon="CSW24",
    )


def test_v5_hybrid_preset_and_ablation_override():
    key, info = resolve_preset("v5-hybrid")
    assert key == "v5-hybrid"
    assert info["checkpoint_file"] == "v5_value_net_best.pt"

    eng = MagpieEngine(lexicon="CSW24")
    try:
        state = _sample_midgame_state()
        pol_off, _, _ = build_policy(
            eng,
            spec="v5-hybrid",
            overrides={
                "value_weight": 0.0,
                "prefilter_weight": 0.0,
                "sim_iterations": 5,
            },
            device="cpu",
        )
        move_off, meta_off = pol_off(state)
    finally:
        eng.close()

    assert move_off is not None
    assert meta_off["method"] in ("v5_hybrid", "forced_move", "exact_alphabeta_endgame")


def test_v5_hybrid_search_prefilter_and_opp_rack_invariance():
    eng = MagpieEngine(lexicon="CSW24")
    try:
        net = V5ValueNetwork()
        net.eval()
        cfg = BAMSConfig(
            v5_hybrid=True,
            prefilter_candidates=12,
            prefilter_keep=4,
            sim_iterations=5,
            device="cpu",
        )
        search = BAMSSearch(eng, value_net=net, config=cfg)

        state_a = _sample_midgame_state(opp_rack=[])
        state_b = _sample_midgame_state(opp_rack=list("QZXKJVV"))

        observed_selected = []
        orig_sim = eng.simulate_selected_candidates
        cached_sim = None

        def spy_sim(game_state, selected_moves, iterations=35):
            nonlocal cached_sim
            observed_selected.append([(m.coord_str, m.word) for m in selected_moves])
            if cached_sim is None:
                cached_sim = orig_sim(game_state, selected_moves, iterations=iterations)
            return cached_sim

        with patch.object(eng, "simulate_selected_candidates", side_effect=spy_sim):
            move_a, meta_a = search.select_move(state_a)
            move_b, meta_b = search.select_move(state_b)
    finally:
        eng.close()

    assert len(observed_selected) == 2
    assert all(1 <= len(sel) <= 4 for sel in observed_selected)
    assert observed_selected[0] == observed_selected[1]
    assert meta_a["method"] == "v5_hybrid"
    assert meta_b["method"] == "v5_hybrid"
    assert "pred_delta" in meta_a
    assert "pred_delta" in meta_b
    assert abs(meta_a["pred_delta"] - meta_b["pred_delta"]) < 1e-6
    assert move_a is not None and move_b is not None
    assert (move_a.coord_str, move_a.word) == (move_b.coord_str, move_b.word)


def test_v5_direct_skips_rollouts_and_returns_direct_method():
    key, _ = resolve_preset("v5-direct")
    assert key == "v5-direct"
    eng = MagpieEngine(lexicon="CSW24")
    try:
        net = V5ValueNetwork()
        net.eval()
        cfg = BAMSConfig(
            v5_hybrid=True,
            sim_iterations=0,
            prefilter_candidates=12,
            prefilter_weight=25.0,
            use_exact_endgame=False,
            device="cpu",
        )
        search = BAMSSearch(eng, value_net=net, config=cfg)
        state = _sample_midgame_state()
        with patch.object(eng, "simulate_selected_candidates", side_effect=AssertionError("should not simulate")):
            move, meta = search.select_move(state)
    finally:
        eng.close()

    assert move is not None
    assert meta["method"] == "v5_direct"
    assert "pred_delta" in meta
