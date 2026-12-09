from unittest.mock import patch
from alphable.engine.game_state import GameState
from alphable.engine.magpie_bindings import MagpieEngine
from alphable.platform.eval import GameSimulator
from alphable.platform.policies import build_policy


def _empty_board():
    return [[None for _ in range(15)] for _ in range(15)]


def test_to_cgp_hides_opp_rack_when_requested():
    state = GameState(
        board=_empty_board(),
        rack=list("AEIRST?"),
        opp_rack=list("DEIILNR"),
        bag_count=86,
        lexicon="CSW24",
    )
    public_cgp = state.to_cgp(include_opp_rack=False)
    assert "DEIILNR" not in public_cgp
    assert "AEIRST?/" in public_cgp


def test_play_game_never_exposes_opp_rack_during_bag_nonempty():
    eng = MagpieEngine(lexicon="CSW24")
    sim = GameSimulator(eng, lexicon="CSW24")
    seen_leaks = []

    def spy_policy(state: GameState):
        if state.bag_count > 0 and len(state.opp_rack) > 0:
            seen_leaks.append((state.bag_count, "".join(state.opp_rack)))
        cands = eng.generate_moves(game_state=state, max_candidates=1)
        return (cands[0], {"method": "test"}) if cands else (None, {})

    p_mag, _, _ = build_policy(eng, spec="magpie", device="cpu")
    sim.play_game(spy_policy, p_mag, seed=1234, max_turns=6)
    eng.close()
    assert seen_leaks == []


def test_simulate_candidates_uses_random_opp_flag_when_bag_nonempty():
    eng = MagpieEngine(lexicon="CSW24")
    board = _empty_board()
    board[7][7] = "A"
    state = GameState(
        board=board,
        rack=list("AEIRST?"),
        opp_rack=list("DEIILNR"),
        bag_count=85,
        lexicon="CSW24",
    )
    cands = eng.generate_moves(cgp=state.to_cgp(include_opp_rack=False), max_candidates=3)
    issued_cmds = []
    orig_run = eng.run_command

    def capture(cmd: str, human_readable: bool = False) -> str:
        stripped = cmd.strip()
        issued_cmds.append(stripped)
        if stripped == "endgame":
            return ""
        return orig_run(cmd, human_readable=human_readable)

    with patch.object(eng, "run_command", side_effect=capture):
        eng.simulate_candidates(iterations=5, candidate_moves=cands, game_state=state)
    eng.close()
    assert any(cmd == "simulate -" for cmd in issued_cmds)


def test_solve_endgame_sets_and_resets_movegenlimit():
    eng = MagpieEngine(lexicon="CSW24")
    board = _empty_board()
    board[7][7] = "A"
    state = GameState(
        board=board,
        rack=list("AT"),
        opp_rack=list("IN"),
        bag_count=0,
        lexicon="CSW24",
    )
    cgp = state.to_cgp(include_opp_rack=True)
    issued_cmds = []
    orig_run = eng.run_command

    def capture(cmd: str, human_readable: bool = False) -> str:
        stripped = cmd.strip()
        issued_cmds.append(stripped)
        if stripped == "endgame":
            return ""
        return orig_run(cmd, human_readable=human_readable)

    with patch.object(eng, "run_command", side_effect=capture):
        eng.solve_endgame(cgp=cgp, movegen_limit=12345)
    eng.close()

    assert "set -movegenlimit 12345" in issued_cmds
    assert "set -movegenlimit 0" in issued_cmds
    assert issued_cmds.index("set -movegenlimit 12345") < issued_cmds.index("endgame") < issued_cmds.index("set -movegenlimit 0")
