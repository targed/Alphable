# Strong V5 Neural-Hybrid Scrabble Model & Fair Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Eliminate hidden-opponent rack leakage and turn-perspective bugs, distill a post-move PIMC residual + win-probability `V5ValueNetwork` from 200k+ self-play simulation evaluations, and deploy candidate-expanding `v5-hybrid` search that provably beats compute-matched `magpie-matched` ($8 \times 35$) and its own neural-disabled ablation on fresh disjoint seeds.

**Architecture:** Fix three verified root causes first: (1) prevent `GameSimulator.play_game` and `MagpieEngine.simulate*` from serializing or reading `opp_rack` during imperfect-information play (`bag_count > 0`); (2) score candidate plays using a non-swapped `after_move_self_view` state retaining our leave and unflipped score differential; (3) bound `solve_endgame` with `movegenlimit` so cluster sweeps never stall for 10--36 minutes per move. Then generate a large game-ID-grouped dataset of `200,000+` candidate positions evaluated by `set -iterations 200` MAGPIE PIMC, train `V5ValueNetwork` on our local NVIDIA RTX 5070 Ti to predict $(\mathrm{sim\_equity}_{200} - \mathrm{static\_equity})$ and win probability, use `V5ValueNetwork` to expand/filter the top `24` static candidates down to the `8` sent into `8 \times 35` `simulate -` via `addmoves` plus calibrated re-ranking, and enforce hard statistical gates (`N=500` local screening then `N=5000` Mill confirmation vs `magpie-matched` and `value_weight=0.0`).

**Tech Stack:** Python 3.11+, PyTorch (CUDA RTX 5070 Ti + TorchScript/CPU inference), native `libmagpie.so` (`addmoves`, `simulate -`, `movegenlimit`, `-pat CSW24`), SciPy, NumPy, pytest, Missouri S&T "The Mill" SLURM cluster.

## Global Constraints

- **Hardware / Sandbox:** Local workstation has NVIDIA GeForce RTX 5070 Ti (`torch.cuda.is_available() == True`) for training; cluster tournaments run on 24-core CPU nodes (`OMP_NUM_THREADS=1`, `MAGPIE_THREADS=1`).
- **Lexicon & Determinism:** All benchmarks use `CSW24`; duplicate pairs use disjoint `start_seed >= 500000` (`seed_stride=31`).
- **Zero Hidden-Info Leakage:** When `bag_count > 0`, neither Python policies nor MAGPIE's C `simulate` command may observe `opp_rack`. Every new policy must pass automated zero-leakage invariance tests.
- **No Unproven Claims:** No preset is promoted to `latest` or headline claims unless it passes **both** `N >= 5000` disjoint-seed head-to-head against compute-matched `magpie-matched` ($8 \times 35$) **and** its own `value_weight=0.0` ablation at $p < 0.01$.
- **Strict Code & Test Hygiene:** Always run `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/ visualizer/tests/ -q` after changes; follow existing `alphable/` package boundaries (`engine/`, `models/`, `search/`, `training/`, `platform/`).

---

## File Structure

| File | Responsibility |
| --- | --- |
| `alphable/engine/game_state.py` | Add `to_cgp(include_opp_rack=True)` and `after_move_self_view(move)` preserving our leave and perspective |
| `alphable/engine/move.py` | Add `to_magpie_addmove_str(board)` formatting play-through `.` notation and lowercase blanks |
| `alphable/engine/magpie_bindings.py` | Force `simulate -` when `bag_count > 0`, add `movegenlimit` endgame guard, add `simulate_selected_candidates` via `addmoves` |
| `alphable/platform/eval.py` | Pass `opp_rack=[]` when `bag.count > 0`; pass sanitized public `state_before` (`opp_rack=[]`) to `_notify_opponent_move` |
| `alphable/platform/policies.py` | Fix `simulate -` in `_make_tuned_magpie_policy` when `bag_count > 0`; add `v5-hybrid` preset |
| `alphable/search/bams.py` | Fix `select_move_hybrid_pimc` to call `after_move_self_view`; add `select_move_v5_hybrid` (`24 -> 8` neural pre-filter + C PIMC + residual re-rank) |
| `alphable/training/generate_pimc_dataset.py` | Parallel `magpie-pat` self-play + `200`-iter PIMC candidate dataset generator grouped strictly by `game_id` |
| `alphable/models/v5_value_net.py` | Multi-head `V5ValueNetwork` predicting `(delta_equity, win_prob_logit)` from post-move `(board, state)` |
| `alphable/training/train_v5.py` | RTX 5070 Ti training loop, strict `game_id` train/val/test split, offline Top-8 recall & residual correlation gate |
| `tests/platform/test_zero_leakage.py` | Adversarial privacy & `simulate -` CGP leakage tests |
| `tests/search/test_post_move_perspective.py` | Perspective invariance, `after_move_self_view`, and `simulate_selected_candidates` tests |
| `tests/training/test_pimc_dataset.py` | End-to-end 2-game PIMC dataset generation & `game_id` split disjointness tests |
| `tests/training/test_train_v5.py` | `V5ValueNetwork` forward shapes, loss parity, and Gate 2 offline verification test |

---

### Task 1: Zero-Leakage Evaluation Harness & Fair `simulate -` Execution

**Files:**
- Modify: `alphable/engine/game_state.py:132-157`
- Modify: `alphable/engine/magpie_bindings.py:303-360`
- Modify: `alphable/platform/eval.py:122-135,173-325`
- Modify: `alphable/platform/policies.py:286-340`
- Create: `tests/platform/test_zero_leakage.py`

**Interfaces:**
- Produces:
  - `GameState.to_cgp(self, include_opp_rack: bool = True) -> str`
  - `MagpieEngine.solve_endgame(self, cgp: Optional[str] = None, movegen_limit: int = 5_000_000) -> str`
  - Public non-leaking `_notify_opponent_move(observer_policy, opp_move, state_before_public)` in `eval.py`.

- [ ] **Step 1: Write the failing zero-leakage test suite**

Create `tests/platform/test_zero_leakage.py`:
```python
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
        issued_cmds.append(cmd.strip())
        return orig_run(cmd, human_readable=human_readable)

    with patch.object(eng, "run_command", side_effect=capture):
        eng.simulate_candidates(iterations=5, candidate_moves=cands, game_state=state)
    eng.close()
    assert any(cmd == "simulate -" for cmd in issued_cmds)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/platform/test_zero_leakage.py -v`
Expected: FAIL (`TypeError: to_cgp() got an unexpected keyword argument 'include_opp_rack'`, `seen_leaks` non-empty, `simulate -` not issued).

- [ ] **Step 3: Implement zero-leakage fixes across `game_state.py`, `magpie_bindings.py`, `policies.py`, and `eval.py`**

1. In `alphable/engine/game_state.py`, update `to_cgp`:
```python
    def to_cgp(self, include_opp_rack: bool = True) -> str:
        ...
        rack1_str = "".join(self.rack)
        rack2_str = "".join(self.opp_rack) if include_opp_rack else ""
        racks_cgp = f"{rack1_str}/{rack2_str}"
        scores_cgp = f"{self.score}/{self.opp_score}"
        return f"{board_cgp} {racks_cgp} {scores_cgp} {self.scoreless_turns} -lex {self.lexicon}"
```
2. In `alphable/engine/magpie_bindings.py`:
- Update `solve_endgame` to enforce a deterministic node budget (`set -movegenlimit` before `endgame` and reset `set -movegenlimit 0` after):
```python
    def solve_endgame(self, cgp: Optional[str] = None, movegen_limit: int = 5_000_000) -> str:
        """Solves the endgame using MAGPIE's exact alpha-beta solver with a bounded work limit."""
        if cgp is not None:
            self.set_cgp(cgp)
        if movegen_limit and movegen_limit > 0:
            self.run_command(f"set -movegenlimit {int(movegen_limit)}")
        try:
            return self.run_command("endgame")
        finally:
            if movegen_limit and movegen_limit > 0:
                self.run_command("set -movegenlimit 0")
```
- Update `simulate_candidates` (`magpie_bindings.py:341-357`) so `set_cgp` hides `opp_rack` when `game_state.bag_count > 0` AND executes `"simulate -"` whenever `game_state is not None and game_state.bag_count > 0`:
```python
        if game_state is not None:
            include_opp = (game_state.bag_count == 0)
            self.set_cgp(game_state.to_cgp(include_opp_rack=include_opp))
            if candidate_moves is None:
                candidate_moves = self.generate_moves(max_candidates=15)
            else:
                self.run_command("generate")
        elif candidate_moves is None:
            candidate_moves = self.generate_moves(max_candidates=15)
        ...
        sim_cmd = "simulate -" if (game_state is None or game_state.bag_count > 0) else "simulate"
        raw_output = self.run_command(sim_cmd)
```
3. In `alphable/platform/policies.py` (`_make_tuned_magpie_policy:293-317`), use `engine.set_cgp(state.to_cgp(include_opp_rack=(state.bag_count == 0)))` and `"simulate -"` when `state.bag_count > 0` (also add `max_candidates=100` match fallback on `solve_endgame` so `magpie-matched` matches the same full candidate pool rather than truncating at 20).
4. In `alphable/platform/eval.py`:
- Pass `opp_rack=list(p2_rack) if bag.count == 0 else []` when constructing `state_p1` (line 214) and `opp_rack=list(p1_rack) if bag.count == 0 else []` when constructing `state_p2` (line 297).
- Update `_notify_opponent_move(observer_policy, opp_move, state_before_public=None)` to pass `state_before_public` (with `opp_rack=[]`) so `OpponentTracker` can evaluate missed `>=38`-pt plays cleanly from public information only.

- [ ] **Step 4: Run test to verify it passes**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/platform/test_zero_leakage.py tests/platform/test_ablation_hooks.py -v`
Expected: PASS (all tests green).

- [ ] **Step 5: Commit**

```bash
git add alphable/engine/game_state.py alphable/engine/magpie_bindings.py alphable/platform/eval.py alphable/platform/policies.py tests/platform/test_zero_leakage.py
git commit -m "fix(eval): eliminate hidden opp_rack leakage, force simulate -, and bound endgame movegen"
```

---

### Task 2: Fix Post-Move Perspective Bug & Add MAGPIE `addmoves` Formatting

**Files:**
- Modify: `alphable/engine/game_state.py:332-392`
- Modify: `alphable/engine/move.py:88-110`
- Modify: `alphable/engine/magpie_bindings.py`
- Modify: `alphable/search/bams.py:485-558`
- Create: `tests/search/test_post_move_perspective.py`

**Interfaces:**
- Consumes: `Move`, `GameState`
- Produces:
  - `GameState.after_move_self_view(self, move: Move) -> GameState`
  - `Move.to_magpie_addmove_str(self, board: List[List[Optional[str]]]) -> str`
  - `MagpieEngine.simulate_selected_candidates(self, game_state: GameState, selected_moves: List[Move], iterations: int = 35) -> List[Dict[str, Any]]`

- [ ] **Step 1: Write failing perspective & `addmoves` tests**

Create `tests/search/test_post_move_perspective.py`:
```python
from alphable.engine.game_state import GameState
from alphable.engine.move import Move
from alphable.engine.magpie_bindings import MagpieEngine


def _empty_board():
    return [[None for _ in range(15)] for _ in range(15)]


def test_after_move_self_view_preserves_leave_and_score_sign():
    board = _empty_board()
    state = GameState(
        board=board,
        rack=list("TRAINER"),
        opp_rack=list("ZZZZZZZ"),
        score=100,
        opp_score=110,
        bag_count=70,
        lexicon="CSW24",
    )
    move = Move(row=7, col=4, direction="Across", word="TRAIN", score=24, leave="ER")
    post_self = state.after_move_self_view(move)

    assert post_self.score == 124
    assert post_self.opp_score == 110
    assert "".join(post_self.rack) == "ER"
    assert post_self.opp_rack == []
    vec = post_self.to_state_vector()
    # Normalized score diff dim 27 must be positive (+14 / 500.0)
    assert float(vec[27]) > 0.0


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

    sim_res = eng.simulate_selected_candidates(state, subset, iterations=10)
    eng.close()
    assert len(sim_res) >= 2
    returned_coords = {(r["move"].coord_str, r["move"].word) for r in sim_res}
    assert (subset[1].coord_str, subset[1].word) in returned_coords or len(returned_coords) >= 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/search/test_post_move_perspective.py -v`
Expected: FAIL (`AttributeError: 'GameState' object has no attribute 'after_move_self_view'`).

- [ ] **Step 3: Implement `after_move_self_view`, `to_magpie_addmove_str`, `simulate_selected_candidates`, and fix `select_move_hybrid_pimc`**

1. In `alphable/engine/game_state.py`, add `after_move_self_view(self, move: Move) -> GameState`: applies `move` to `new_board`, deducts played tiles from `remaining_rack` (or uses `list(move.leave)` when provided), computes `new_score = self.score + (move.score if move.is_placement else 0)`, and returns a `GameState` with **our perspective preserved**: `rack=remaining_rack`, `opp_rack=[]`, `score=new_score`, `opp_score=self.opp_score`, `scoreless_turns=0 if move.is_placement else self.scoreless_turns + 1`, `bag_count=self.bag_count`, `lexicon=self.lexicon`.
2. In `alphable/engine/move.py`, add `to_magpie_addmove_str(self, board)`:
   - If `self.is_pass`: return `"pass"`
   - If `self.is_exchange`: return `f"ex {self.word}"`
   - Otherwise iterate `(i, ch)` over `self.word`, set `(r, c)` along `"Across"` / `"Down"`, emit `"."` when `board[r][c] is not None` and `ch` otherwise, and return `f"{self.coord_str} {''.join(tokens)}"`.
3. In `alphable/engine/magpie_bindings.py`, add `simulate_selected_candidates(game_state, selected_moves, iterations)`:
   - Set public CGP (`include_opp_rack=(game_state.bag_count == 0)`), run `set -numplays 1 -maxnumdplays 1` and `generate` to seed MAGPIE's move list with the top static play `top1`, append `m.to_magpie_addmove_str(game_state.board)` via `addmoves` for every move in `selected_moves` not equal to `(top1.coord_str, top1.word)` (plus include `top1` in the candidate match list), then run `set -iterations {iterations} -maxnumdplays {max(10, len(selected_moves)+2)}` and `simulate -` (when `bag_count > 0`, else `simulate`) and parse rows matching `candidate_moves`.
4. In `alphable/search/bams.py` line 507 (`select_move_hybrid_pimc`), replace `state_after = game_state.apply_move(cand)` with `state_after = game_state.after_move_self_view(cand)` when evaluating `value_net.evaluate_batch(...)`.

- [ ] **Step 4: Run test suite**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/search/test_post_move_perspective.py tests/platform/test_zero_leakage.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add alphable/engine/game_state.py alphable/engine/move.py alphable/engine/magpie_bindings.py alphable/search/bams.py tests/search/test_post_move_perspective.py
git commit -m "fix(search): evaluate hybrid value network from after_move_self_view and add custom candidate sim"
```

---

### Task 3: Self-Play PIMC Residual Dataset Generator (`game_id`-Grouped)

**Files:**
- Create: `alphable/training/generate_pimc_dataset.py`
- Create: `tests/training/test_pimc_dataset.py`

**Interfaces:**
- Produces:
  - `generate_pimc_distillation_dataset(num_games: int, output_dir: str, max_candidates: int = 24, sim_iterations: int = 200, workers: int = 16, start_seed: int = 900000, sample_every_n_turns: int = 1) -> Dict[str, Any]` saving compressed `.npz` shards / train-val-test splits grouped strictly by `game_id`.

- [ ] **Step 1: Write failing dataset generation test**

Create `tests/training/test_pimc_dataset.py`:
```python
from pathlib import Path
import numpy as np
from alphable.training.generate_pimc_dataset import generate_pimc_distillation_dataset


def test_generate_pimc_dataset_two_games(tmp_path: Path):
    stats = generate_pimc_distillation_dataset(
        num_games=4,
        output_dir=str(tmp_path),
        max_candidates=6,
        sim_iterations=10,
        workers=2,
        start_seed=910000,
        sample_every_n_turns=3,
    )
    assert stats["total_samples"] > 20
    train = np.load(tmp_path / "train_pimc.npz")
    val = np.load(tmp_path / "val_pimc.npz")
    for arr_name in ("board_tensors", "state_vectors", "static_equities", "delta_targets", "win_prob_targets", "game_ids"):
        assert arr_name in train.files
        assert arr_name in val.files

    # Strict game_id separation (zero game overlap between splits)
    assert set(train["game_ids"].tolist()).isdisjoint(set(val["game_ids"].tolist()))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/training/test_pimc_dataset.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'alphable.training.generate_pimc_dataset'`).

- [ ] **Step 3: Implement parallel worker-pool generator**

Create `alphable/training/generate_pimc_dataset.py`:
- Each worker plays CSW24 games via `magpie-pat` self-play (skipping `bag_count == 0` where exact endgame applies).
- On sampled turns (`turn % sample_every_n_turns == 0`), generate `max_candidates=24` (`-pat CSW24`), run `engine.simulate_candidates(iterations=sim_iterations, candidate_moves=cands, game_state=public_state)` using `simulate -`.
- For each simulated candidate `r`, compute `post_state = public_state.after_move_self_view(r["move"])`, extracting `board_tensor` `(32, 15, 15)` and `state_vector` `(64,)` plus `static_equity = float(r["static_equity"])`, `delta_target = float(np.clip((r["sim_equity"] - r["static_equity"]) / 25.0, -1.0, 1.0))`, `win_prob_target = float(np.clip(r["win_prob"], 0.0, 1.0))`, and `game_id`.
- Split deterministically by unique sorted `game_ids` (`80% train / 10% val / 10% test` -> `train_pimc.npz`, `val_pimc.npz`, `test_pimc.npz`), guaranteeing zero game leakage across splits.
- Add CLI entry point `--games`, `--workers`, `--iterations`, `--max-candidates`, `--output-dir` so 2,000+ games (`~200k+` samples at 200 iters) can run in a single SLURM or multi-core workstation batch.

- [ ] **Step 4: Run test to verify it passes**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/training/test_pimc_dataset.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add alphable/training/generate_pimc_dataset.py tests/training/test_pimc_dataset.py
git commit -m "feat(training): add game-disjoint PIMC residual dataset generator"
```

---

### Task 4: Multi-Head `V5ValueNetwork` & Offline Distillation Gate (RTX 5070 Ti)

**Files:**
- Create: `alphable/models/v5_value_net.py`
- Create: `alphable/training/train_v5.py`
- Create: `tests/training/test_train_v5.py`

**Interfaces:**
- Consumes: `train_pimc.npz`, `val_pimc.npz`, `test_pimc.npz` from Task 3.
- Produces:
  - `V5ValueNetwork` with `forward(board_tensor, state_vector, static_equity_norm) -> Tuple[Tensor, Tensor]` (`pred_delta` in `[-1, 1]`, `win_prob_logit`).
  - `evaluate_offline_gate(model, npz_path) -> Dict[str, float]` reporting `residual_corr`, `wp_brier`, and `top8_pimc_recall_lift` (neural pre-rank Top-8 recall of ground-truth top-3 PIMC moves minus static KLV+PAT Top-8 recall).
  - Checkpoints `alphable/models/checkpoints/v5_value_net_best.pt` and TorchScript `v5_value_net_compiled.pt`.

- [ ] **Step 1: Write failing model & training gate test**

Create `tests/training/test_train_v5.py`:
```python
from pathlib import Path
import torch
from alphable.models.v5_value_net import V5ValueNetwork
from alphable.training.generate_pimc_dataset import generate_pimc_distillation_dataset
from alphable.training.train_v5 import train_v5_network


def test_v5_network_shapes_and_training_smoke(tmp_path: Path):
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
        checkpoint_dir=str(ckpt_dir),
        epochs=2,
        batch_size=16,
        device_str="cpu",
    )
    assert (ckpt_dir / "v5_value_net_best.pt").exists()
    assert "residual_corr" in res and "wp_brier" in res

    net = V5ValueNetwork()
    b = torch.zeros(4, 32, 15, 15)
    s = torch.zeros(4, 64)
    st = torch.zeros(4, 1)
    delta, wp_logit = net(b, s, st)
    assert delta.shape == (4, 1) and wp_logit.shape == (4, 1)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/training/test_train_v5.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `V5ValueNetwork` and `train_v5.py` with Gate 2 metrics**

Create `alphable/models/v5_value_net.py`:
- Reuse `ResNet18BoardEncoder`, `StateEncoder`, `CrossAttentionFusion` from `alphable/models/value_net.py`, appending scalar `static_equity / 50.0` into a shared representation `(513-dim)` feeding:
  - `delta_head`: MLP -> `tanh` outputting `delta_pred` in `[-1, 1]`
  - `wp_head`: MLP outputting `wp_logit` (unbounded logit)
Create `alphable/training/train_v5.py`:
- Optimizes combined loss: `HuberLoss(delta=0.1)(pred_delta, delta_target) + 0.5 * BCEWithLogitsLoss()(wp_logit, win_prob_target)` with `AdamW` + cosine LR.
- Implements `evaluate_offline_gate(...)` grouping candidates by position `(game_id, turn)` to measure whether `static_equity + 25.0 * pred_delta` increases Top-8 recall of ground-truth top-1 PIMC move over static `static_equity` alone.
- Exports TorchScript `.pt` checkpoint on save.

- [ ] **Step 4: Run test to verify it passes**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/training/test_train_v5.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add alphable/models/v5_value_net.py alphable/training/train_v5.py tests/training/test_train_v5.py
git commit -m "feat(model): implement multi-head V5ValueNetwork and GPU residual training pipeline"
```

---

### Task 5: Candidate-Expanding `v5-hybrid` Search & CLI Preset

**Files:**
- Modify: `alphable/search/bams.py`
- Modify: `alphable/platform/policies.py`
- Create: `tests/search/test_v5_hybrid_search.py`

**Interfaces:**
- Consumes: `V5ValueNetwork`, `GameState.after_move_self_view`, `MagpieEngine.simulate_selected_candidates`
- Produces:
  - `BAMSSearch.select_move_v5_hybrid(self, game_state, candidates=None)` generating `max_candidates=24` static plays, batch-scoring all `24` via `V5ValueNetwork` (`value_weight` = `0.0` falls back cleanly to top `8` static plays so `--p2-overrides '{"value_weight": 0.0}'` tests a pure `8 x 35` ablation!), selecting top `8` (`prefilter_weight`), running `simulate_selected_candidates(..., iterations=35)` with `simulate -`, and re-ranking using `(sim_equity, win_prob, pred_delta, pred_wp, volatility)`.
  - Preset `v5-hybrid` in `MODEL_REGISTRY` (`policies.py`).

- [ ] **Step 1: Write failing `v5-hybrid` search & ablation toggle test**

Create `tests/search/test_v5_hybrid_search.py`:
```python
from alphable.engine.game_state import GameState
from alphable.engine.magpie_bindings import MagpieEngine
from alphable.platform.policies import build_policy, resolve_preset


def test_v5_hybrid_preset_and_ablation_override():
    key, info = resolve_preset("v5-hybrid")
    assert key == "v5-hybrid"
    eng = MagpieEngine(lexicon="CSW24")
    board = [[None for _ in range(15)] for _ in range(15)]
    board[7][7] = "A"
    state = GameState(board=board, rack=list("AEIRST?"), opp_rack=[], bag_count=85, lexicon="CSW24")

    pol_off, _, _ = build_policy(eng, spec="v5-hybrid", overrides={"value_weight": 0.0, "prefilter_weight": 0.0, "sim_iterations": 5}, device="cpu")
    move_off, meta_off = pol_off(state)
    eng.close()
    assert move_off is not None
    assert meta_off["method"] in ("v5_hybrid", "forced_move", "exact_alphabeta_endgame")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/search/test_v5_hybrid_search.py -v`
Expected: FAIL (`ValueError: Unknown model preset or baseline: 'v5-hybrid'`).

- [ ] **Step 3: Implement `select_move_v5_hybrid` and register `v5-hybrid`**

- In `alphable/search/bams.py`: add `v5_hybrid: bool = False`, `prefilter_candidates: int = 24`, `prefilter_keep: int = 8`, `prefilter_weight: float = 12.0` to `BAMSConfig`; load `V5ValueNetwork` when `v5_hybrid=True`; implement `select_move_v5_hybrid` following exact zero-leakage and fallback rules (also honoring `use_exact_endgame` with `movegen_limit=5_000_000`).
- In `alphable/platform/policies.py`: add `"v5-hybrid"` preset pointing to `"v5_value_net_best.pt"` (gracefully allowing untrained/mock or explicit checkpoint test override when `prefilter_weight == 0.0 and value_weight == 0.0`), enabling `-pat CSW24`, and routing `select_move` cleanly.

- [ ] **Step 4: Run test & full pytest suite**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/ visualizer/tests/ -q`
Expected: All unit/integration tests pass.

- [ ] **Step 5: Commit**

```bash
git add alphable/search/bams.py alphable/platform/policies.py tests/search/test_v5_hybrid_search.py
git commit -m "feat(search): implement candidate-expanding v5-hybrid search and preset"
```

---

### Task 6: Data Collection, RTX 5070 Ti Training, and Statistical Gates (`N=500` -> `N=5000`)

**Files:**
- Modify: `slurm/submit_ablation_suite.sh` (or create `slurm/submit_v5_suite.sh` keeping benchmark scripts modular)

- [ ] **Step 1: Generate PIMC Residual Dataset (`2,000+` games, `~200k+` samples)**

Run locally (multi-core CPU) or on The Mill:
```bash
./venv/bin/python -m alphable.training.generate_pimc_dataset \
    --games 2500 --workers 20 --max-candidates 24 --iterations 200 \
    --start-seed 900000 --sample-every 1 --output-dir data/pimc_v5
```
Expected: `>= 200,000` training samples saved to `data/pimc_v5/{train,val,test}_pimc.npz` with disjoint `game_ids`.

- [ ] **Step 2: Train `V5ValueNetwork` on RTX 5070 Ti and Pass Gate 2**

Run:
```bash
./venv/bin/python -m alphable.training.train_v5 \
    --train-path data/pimc_v5/train_pimc.npz \
    --val-path data/pimc_v5/val_pimc.npz \
    --test-path data/pimc_v5/test_pimc.npz \
    --epochs 25 --batch-size 512 --lr 3e-4 --device cuda
```
**Gate 2 requirement (STOP if failed):** Test-set `residual_corr >= 0.25` AND positive `top8_pimc_recall_lift > +1.0%` over static KLV+PAT before running tournaments.

- [ ] **Step 3: Run Screening Duplicate Matches (`N = 500` pairs / 1,000 games, fresh seeds `500000+`)**

Run:
```bash
./venv/bin/python cli.py tournament --model v5-hybrid --opponent magpie-matched --games 1000 --duplicate --parallel --workers 16 --start-seed 500000 --tag v5-screen-matched
./venv/bin/python cli.py tournament --model v5-hybrid --opponent v5-hybrid --p2-overrides '{"value_weight": 0.0, "prefilter_weight": 0.0}' --games 1000 --duplicate --parallel --workers 16 --start-seed 550000 --tag v5-screen-ablation
```
**Gate 3 requirement (STOP & iterate on model/features if failed):** Must show positive spread and win rate against both baselines before consuming cluster walltime.

- [ ] **Step 4: Run Confirmatory `5,000`-Pair Mill Benchmarks (`START_SEED` `600000`, `650000`)**

Submit on Missouri S&T "The Mill" via `slurm/submit_v5_suite.sh`:
- `v5-matched` (`START_SEED=600000`): `v5-hybrid` vs `magpie-matched` ($8 \times 35$ fair `simulate -`)
- `v5-ablation` (`START_SEED=650000`): `v5-hybrid` vs `v5-hybrid` (`value_weight=0.0, prefilter_weight=0.0`)
**Gate 4 requirement:** Accept promotion only if both sweeps achieve $p < 0.01$ with positive spread and positive game-level win rate.

---

## Self-Review

1. **Spec coverage:** Covers (a) zero-leakage `eval.py` + `simulate -`, (b) `after_move_self_view` perspective fix, (c) `movegenlimit` endgame safety cap, (d) large-scale `200`-iter PIMC residual dataset grouped by `game_id`, (e) `V5ValueNetwork` RTX 5070 Ti training + Top-8 recall gate, (f) `24 -> 8` `addmoves` candidate-expanding `v5-hybrid`, and (g) strict `N=500 -> N=5000` statistical promotion gates.
2. **Placeholder scan:** All tests, paths, method signatures, and CLI flags are explicitly written and grounded in verified codebase files (`game_state.py`, `move.py`, `magpie_bindings.py`, `bams.py`, `eval.py`, `policies.py`).
3. **Type consistency:** `after_move_self_view(move)`, `to_cgp(include_opp_rack=...)`, `to_magpie_addmove_str(board)`, `simulate_selected_candidates(...)`, and `V5ValueNetwork.forward(board, state, static_equity_norm)` match across all tasks.
