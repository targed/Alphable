from unittest.mock import patch
import torch

from alphable.engine.game_state import GameState
from alphable.engine.move import Move
from alphable.engine.magpie_bindings import MagpieEngine
from alphable.models.value_net import V4ValueNetwork
from alphable.search.bams import BAMSSearch, BAMSConfig


def _empty_board():
    return [[None for _ in range(15)] for _ in range(15)]


def test_after_move_self_view_preserves_leave_and_score_sign():
    board = _empty_board()
    state_with_opp = GameState(
        board=board,
        rack=list("TRAINER"),
        opp_rack=list("ZZZZZZZ"),
        score=100,
        opp_score=110,
        bag_count=70,
        lexicon="CSW24",
    )
    state_empty_opp = GameState(
        board=board,
        rack=list("TRAINER"),
        opp_rack=[],
        score=100,
        opp_score=110,
        bag_count=70,
        lexicon="CSW24",
    )
    move = Move(row=7, col=4, direction="Across", word="TRAIN", score=24, leave="ER")
    post_with_opp = state_with_opp.after_move_self_view(move)
    post_empty_opp = state_empty_opp.after_move_self_view(move)

    assert post_with_opp.score == 124
    assert post_with_opp.opp_score == 110
    assert "".join(post_with_opp.rack) == "ER"
    assert post_with_opp.opp_rack == []

    vec = post_with_opp.to_state_vector()
    # Normalized score diff dim 27 must match (124 - 110) / 500.0 > 0
    assert float(vec[27]) > 0.0
    assert abs(float(vec[27]) - (124 - 110) / 500.0) < 1e-6

    # Completely invariant to game_state.opp_rack
    assert torch.equal(post_with_opp.to_state_vector(), post_empty_opp.to_state_vector())
    assert torch.equal(post_with_opp.to_board_tensor(), post_empty_opp.to_board_tensor())


def test_to_magpie_addmove_str_formats_playthrough_and_blanks():
    board = _empty_board()
    board[7][7] = "A"
    # Across play through existing 'A' at (7, 7), with lowercase blank 's' at (7, 9)
    move_across = Move(row=7, col=5, direction="Across", word="TRAsH", score=18, leave="ER")
    assert move_across.to_magpie_addmove_str(board) == "8F TR.sH"

    # Down play through existing 'A' at (7, 7)
    move_down = Move(row=6, col=7, direction="Down", word="CAT", score=12, leave="ER")
    assert move_down.to_magpie_addmove_str(board) == "H7 C.T"

    # Pass & exchange
    assert Move.make_pass().to_magpie_addmove_str(board) == "pass"
    assert Move.make_exchange("AEI").to_magpie_addmove_str(board) == "ex AEI"


def test_to_magpie_addmove_str_and_simulate_selected():
    eng = MagpieEngine(lexicon="CSW24")
    eng.set_pat("CSW24")
    board = _empty_board()
    board[7][7] = "A"
    state = GameState(board=board, rack=list("AEIRST?"), opp_rack=[], bag_count=85, lexicon="CSW24")
    cands = eng.generate_moves(cgp=state.to_cgp(include_opp_rack=False), max_candidates=12)
    subset = [cands[0], cands[3], cands[7]]
    for m in subset:
        s = m.to_magpie_addmove_str(board)
        assert isinstance(s, str) and len(s) > 0

    issued_cmds = []
    orig_run = eng.run_command

    def capture(cmd: str, human_readable: bool = False) -> str:
        issued_cmds.append(cmd.strip())
        return orig_run(cmd, human_readable=human_readable)

    with patch.object(eng, "run_command", side_effect=capture):
        sim_res = eng.simulate_selected_candidates(state, subset, iterations=10)
    eng.close()

    # Verify addmoves was called for non-top1 candidates without duplicating top1
    addmove_cmds = [c for c in issued_cmds if c.startswith("addmoves ")]
    assert len(addmove_cmds) == 2
    top1_str = cands[0].to_magpie_addmove_str(board)
    assert all(top1_str not in cmd for cmd in addmove_cmds)

    assert len(sim_res) >= 2
    returned_coords = {(r["move"].coord_str, r["move"].word) for r in sim_res}
    assert (subset[1].coord_str, subset[1].word) in returned_coords or len(returned_coords) >= 2


def test_select_move_hybrid_pimc_neural_val_invariant_to_opp_rack():
    torch.manual_seed(42)
    eng = MagpieEngine(lexicon="CSW24")
    eng.set_pat("CSW24")
    value_net = V4ValueNetwork()
    bams = BAMSSearch(
        engine=eng,
        value_net=value_net,
        config=BAMSConfig(device="cpu", sim_iterations=5),
    )

    board = _empty_board()
    board[7][7] = "A"
    state_empty_opp = GameState(
        board=board,
        rack=list("AEIRST?"),
        opp_rack=[],
        score=50,
        opp_score=40,
        bag_count=85,
        lexicon="CSW24",
    )
    state_with_opp = GameState(
        board=board,
        rack=list("AEIRST?"),
        opp_rack=list("DEIILNR"),
        score=50,
        opp_score=40,
        bag_count=85,
        lexicon="CSW24",
    )

    cands = eng.generate_moves(cgp=state_empty_opp.to_cgp(include_opp_rack=False), max_candidates=6)
    fake_sim = [
        {
            "rank": i + 1,
            "move": m,
            "score": m.score,
            "sim_equity": float(m.equity),
            "win_prob": 0.55 - 0.02 * i,
            "spread": float(m.equity),
        }
        for i, m in enumerate(cands[:4])
    ]

    with patch.object(eng, "simulate_candidates", return_value=fake_sim):
        _, meta_empty = bams.select_move_hybrid_pimc(state_empty_opp, candidates=cands)
        _, meta_opp = bams.select_move_hybrid_pimc(state_with_opp, candidates=cands)

    eng.close()

    nns_empty = [sc["neural_val"] for sc in meta_empty["scored_candidates"]]
    nns_opp = [sc["neural_val"] for sc in meta_opp["scored_candidates"]]
    assert len(nns_empty) == 4
    for v1, v2 in zip(nns_empty, nns_opp):
        assert abs(v1 - v2) < 1e-6
