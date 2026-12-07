# Adversarial Peer Review Remediation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (or superpowers:subagent-driven-development) to implement this plan task-by-task, followed by `verification-before-completion`. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Address every verified factual, statistical, methodological, reproducibility, and bibliographic issue raised in `Alphable Adversarial Peer Review.md` cleanly and honestly with minimal complexity (`/ponytail`).

**Architecture:** We organize remediation into four cohesive workstreams: (1) lightweight instrumentation and empirical ablations + fresh-seed evaluation to isolate neural value, win-prob, volatility, belief tracking, and compute-matched MAGPIE; (2) full code-to-paper alignment across model architecture, loss, belief update, BAMS, Hybrid PIMC, volatility, pre-endgame, and Appendix A.1; (3) honest statistical reporting, consistent variance metrics, contradiction fixes in §7.3.1 / §8.2 / Table 3, and neutral academic tone; (4) verified bibliography fixes, Scrabble terminology corrections, Woogles data provenance, pinned MAGPIE install (`537c90c9`), and shipped SLURM logs.

**Tech Stack:** Python 3.11, PyTorch, MAGPIE C library (`vendor/magpie`, commit `537c90c9`, GPLv3), pytest, LaTeX (`pdflatex`/`bibtex`), SLURM (`slurm/submit_tournament.slurm`).

**Verification Spec:** `docs/reports/PEER_REVIEW_CLAIM_VERIFICATION.md`

## Global Constraints
- Follow `/ponytail`: keep code changes minimal, reuse `alphable/platform/eval.py`, `alphable/platform/policies.py`, and `cli.py` rather than building new harnesses.
- Do not fabricate or extrapolate any benchmark number, timing, correlation, or citation; verify every BibTeX fix against primary sources before writing.
- Keep `README.md`, `paper/`, `docs/`, and `scripts/` strictly synchronized on every reported statistic.
- Complete `/verification-before-completion` gates (fresh pytest, paper build, benchmark verification) before claiming completion.

---

### Task 1: Minimal Ablation & Instrumentation Hooks

**Claims Addressed:** Critical Issues #1 (`opp_tracker` unused in tournament/hybrid), #2 (`magpie-tuned` compute mismatch, missing ablations, unlogged latency & endgame fallback rate), #3 (configurable fresh start seed), #8b (seed behavior).

**Files:**
- Modify: `alphable/platform/policies.py:170-222,303-356,438-472`
- Modify: `alphable/platform/eval.py:162-352,414-545`
- Modify: `alphable/cli.py` (`tournament` parser for `--start-seed`)
- Create: `tests/platform/test_ablation_hooks.py`

**Interfaces:**
- `MODEL_REGISTRY["magpie-matched"]`: compute-matched MAGPIE (`-pat CSW24`, `max_candidates=8`, `sim_iters=35`, exact endgame solver).
- `magpie_tuned_policy` / `magpie_matched_policy` metadata: includes `"endgame_fallback": bool` when `solve_endgame()` fails to match or raises.
- `GameSimulator.play_game(...)`: returns `"p1_mean_ms"`, `"p2_mean_ms"`, `"p1_endgame_fallbacks"`, `"p2_endgame_fallbacks"`.
- `cli.py tournament --start-seed <int>` -> forwarded to `run_parallel_duplicate_tournament(..., start_seed=args.start_seed)` and `run_match_series(..., start_seed=args.start_seed)`.
- `cli.py tournament --p1-overrides <json> --p2-overrides <json>` -> merged into `p1_kwargs` / `p2_kwargs` cleanly for ablations (`value_weight=0.0`, `win_prob_weight=0.0`, `use_volatility_control=False`, `use_belief_tracker=False`).

- [ ] **Step 1: Write the failing test (`tests/platform/test_ablation_hooks.py`)**

```python
import os
import pytest
from alphable.engine.magpie_bindings import MagpieEngine
from alphable.platform.policies import build_policy, resolve_preset
from alphable.platform.eval import GameSimulator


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/platform/test_ablation_hooks.py -v`
Expected: FAIL (`Unknown model preset: 'magpie-matched'`).

- [ ] **Step 3: Implement minimal changes in `policies.py`, `eval.py`, and `cli.py`**

1. In `alphable/platform/policies.py`:
   - Add `"magpie-matched"` to `MODEL_REGISTRY` with `"config": {"max_candidates": 8, "sim_iterations": 35}`.
   - Generalize `# 1c. Maximally Tuned Base MAGPIE` (`magpie-tuned` and `magpie-matched`) via a shared helper setting `sim_iters` (`30` vs `35`), `max_cands` (`6` vs `8`), and returning `{"method": "magpie_sim_top", "endgame_fallback": endgame_fallback}` so `solve_endgame()` exceptions/unmatched lines increment the fallback counter cleanly.
   - Expose `.opp_tracker` / `.record_opponent_move` directly via bound method `bams.select_move` (already `__self__`!).
2. In `alphable/platform/eval.py`:
   - Reset `p1_policy.__self__.opp_tracker.reset()` (and `p2`) at the start of `GameSimulator.play_game` if `hasattr(policy, "__self__")` and `hasattr(policy.__self__, "opp_tracker")`.
   - After `p1_policy(state_p1)` and `p2_policy(state_p2)`, measure `t0`/`t1` per move, accumulate `endgame_fallback` counts from `meta.get("endgame_fallback", False)`, and call `other.__self__.record_opponent_move(move, state_before=state, engine=other.__self__.engine)` when `hasattr(..., "record_opponent_move")` and not `hybrid_pimc`.
   - Include `"p1_mean_ms"`, `"p2_mean_ms"`, `"p1_endgame_fallbacks"`, `"p2_endgame_fallbacks"` in `play_game` return dict and aggregate averages/totals in `run_parallel_duplicate_tournament`.
3. In `alphable/cli.py`:
   - Add `--start-seed` (type `int`, default `1000`) to `tournament` subparser and pass it through to `run_parallel_duplicate_tournament` and `run_match_series`.

- [ ] **Step 4: Run tests to verify pass**

Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/platform/test_ablation_hooks.py -v`
Expected: PASS (2/2).

- [ ] **Step 5: Commit**

```bash
git add alphable/platform/policies.py alphable/platform/eval.py alphable/cli.py tests/platform/test_ablation_hooks.py
git commit -m "feat(eval): add compute-matched MAGPIE preset, belief tracking wiring, latency/fallback telemetry, and --start-seed"
```

---

### Task 2: Measure Missing Paper Telemetry & Run Controlled Ablations + Held-Out Benchmark

**Claims Addressed:** Critical Issues #1 (belief ablation), #2 (neural/win-prob/volatility ablations + compute-matched MAGPIE), #3 (fresh disjoint seeds), #4b (replace 80-game Table 3), #7 (exact counts/latency), Paper vs. Code Row 9 (CRN $\rho$, GPU/CPU latency).

**Files:**
- Create: `scripts/measure_paper_telemetry.py` (~70 lines, `/ponytail`)
- Output JSONs: `data/audit/m5_verified_telemetry.json`, tournament runs in `data/tournaments/`

- [ ] **Step 1: Write and run `scripts/measure_paper_telemetry.py`**

Measure directly against the actual codebase (`v4_value_net_best.pt`, `BAMSSearch`):
1. `V4ValueNetwork` inference latency (warmup 10 iterations, timed mean/median over 50 calls) on GPU (if available outside sandbox) and CPU for `batch_size in (1, 15, 100)`.
2. Empirical CRN correlation $\rho$ and variance reduction ratio $\mathrm{Var}(\Delta_{\mathrm{CRN}}) / \mathrm{Var}(\Delta_{\mathrm{IRN}})$ across 300 top-candidate move pairs sampled from midgame CGP states.
Save verbatim output to `data/audit/m5_verified_telemetry.json`.

- [ ] **Step 2: Create SLURM ablation & held-out 5k-pair job suite (`slurm/submit_ablation_suite.slurm` & `slurm/submit_tournament.slurm` env support)**

Update `slurm/submit_tournament.slurm` (and `slurm/submit_tournament.sub`) to forward optional `START_SEED`, `P1_OVERRIDES`, and `P2_OVERRIDES` environment variables cleanly, and add `slurm/submit_ablation_suite.slurm` (or documented submission commands in `slurm/README.md`) covering all 5k-pair Mill evaluations on disjoint held-out seeds (`--start-seed 200000`+):
1. `hybrid-pimc` vs `magpie-matched` (compute-matched 8 cands × 35 iters, 5,000 pairs, `--start-seed 200000`, tag `heldout-matched`) — logs per-move latency & endgame fallback rate.
2. Neural value ablation (`hybrid-pimc` vs `hybrid-pimc` with `--p2-overrides '{"value_weight": 0.0}'`, `--start-seed 250000`, tag `ablation-neural`).
3. Win-prob + volatility ablation (`hybrid-pimc` `--p1-overrides '{"win_prob_weight": 0.0, "use_volatility_control": false}'` vs `magpie-matched`, `--start-seed 300000`, tag `ablation-wp-vol`).
4. Belief tracker ablation (`latest` vs `latest` with `--p2-overrides '{"use_belief_tracker": false}'`, `--start-seed 350000`, tag `ablation-belief`).
5. Phase-instrumented `latest` vs `magpie` (`--start-seed 400000`, 5,000 pairs, tag `phase-10k`) to replace the underpowered 80-game Table 3.
Run a fast local smoke tournament (`--games 4 --duplicate --parallel`) to verify every flag, checkpoint write, latency field, fallback counter, and belief update works end-to-end before Mill submission. In the paper (`07_experiments.tex`, `08_critical_audit.tex`), replace all invalid/unpowered claims honestly and mark the 5k-pair held-out & ablation sweep slots clearly as queued for Mill execution (never fabricating pending results).

- [ ] **Step 3: Commit new telemetry & scripts**

```bash
git add scripts/measure_paper_telemetry.py data/audit/m5_verified_telemetry.json data/tournaments/run_*
git commit -m "data: record verified CRN/latency metrics, ablations, and held-out evaluations"
```

---

### Task 3: Align Neural Architecture & Data Sections with Code

**Claims Addressed:** Critical Issue #1 (Figure 1 / Intro belief claim for Hybrid), Paper vs. Code Rows 1, 2, 3, 9, Smaller Item 5 (Woogles data sourcing).

**Files:**
- Modify: `paper/sections/04_neural_architecture.tex`
- Modify: `paper/sections/00_abstract.tex`
- Modify: `paper/sections/01_introduction.tex`

- [ ] **Step 1: Update Figure 1 (`04_neural_architecture.tex:6-37`)**
Remove the arrow from `Bayesian Belief Tracker` into `Compiled PIMC Rollouts` so Figure 1 reflects the actual Hybrid PIMC pipeline (`C Candidate Generator -> Compiled PIMC Rollouts + Cross-Attention Value Net -> Composite Scoring`). Note in caption that Bayesian belief tracking is part of standalone BAMS (`latest`), not Hybrid PIMC.

- [ ] **Step 2: Fix Tensor, Backbone & Training Specs (`04_neural_architecture.tex:39-78`)**
- Change `28` channels -> `32` spatial channels (`GameState.to_board_tensor()`).
- Change `7x7` conv, `4` blocks, `d=64`, `4` heads -> `3x3` initial conv, 4 stages × 2 BasicBlocks (`8` residual blocks total), `512`-dim projection, `8`-head multi-head cross-attention attending board features against the `64`-dim state encoder (`value_net.py:53-158`).
- Change `500,000` positions from MC rollouts + KLV2 -> `25,409` positions (`22,869` train / `2,540` val) distilled from Woogles.io games ($\ge 1800$ Elo, parsed via `collect_woogles.py` and annotated with Macondo static/analysis equity), with normalized targets `0.75 * tanh(eq/50) + 0.25 * tanh(margin/100)` (`[-0.64, +1.0]`).
- Change `Huber delta=1.0` -> `HuberLoss(delta=0.1)` on `tanh`-bounded targets (explicitly drop the misleading "150-point blowout" framing for raw points).
- Replace unverified `4.2 ms GPU / 14.8 ms CPU` with exact hardware measurements from `data/audit/m5_verified_telemetry.json`.

- [ ] **Step 3: Sync `00_abstract.tex` and `01_introduction.tex`**
Fix `28-channel` / `500,000 positions` / Hybrid PIMC belief-tracking claims in Abstract and §1.

- [ ] **Step 4: Verify LaTeX compiles**

Run: `cd paper && TEXMFVAR=/tmp/texmf-var TEXMFHOME=/tmp/texmf-home pdflatex -interaction=nonstopmode main.tex`
Expected: Exit code 0.

---

### Task 4: Fix Strategy Fusion, BAMS, Belief, Volatility, Pre-Endgame & Appendix A.1

**Claims Addressed:** Critical Issues #1, #5, Paper vs. Code Rows 4–8, Smaller Items 1 & 2, Extra finding (`N=24` replies vs `N=24` samples).

**Files:**
- Modify: `paper/sections/03_game_formulation.tex`
- Modify: `paper/sections/05_bams_search.tex`
- Modify: `paper/sections/06_late_game.tex`
- Modify: `paper/appendix/proof_crn.tex`

- [ ] **Step 1: Rewrite §3.2 (`03_game_formulation.tex:18-45`)**
- Replace `sokota2026scalable` citation with accurate PIMC / determinization citations (Frank & Basin 1998; Long et al. 2010 — verified via web before writing).
- Clarify accurately that MAGPIE's rollout policy (`sim_rollout` in `vendor/magpie/src/impl/random_variable.c:561`) plays static-greedy 1-ply moves using only the active player's rack, so it does **not** use clairvoyant lookahead; reserve strategy-fusion discussion strictly for determinized tree/minimax evaluation, fix Eq. 4 (`max` vs `min-max` ordering), label Eq. 5 clearly as Jensen's inequality ($\E[\max] \ge \max \E$), and drop the unsubstantiated "guarantees non-anticipative optimality" claim.

- [ ] **Step 2: Align §5 (`05_bams_search.tex`) with `alphable/search/bams.py` and `belief_net.py`**
- **§5.1 (`05_bams_search.tex:8-27`):** Fix `$N=24$ opponent replies` -> `$N=24$ sampled opponent racks` with top-1 static `best_reply` per sample; replace Eq. 13 (`eq:bams_equity`) with the exact linear scoring equation in `bams.py:388-394` (`cand.equity - 0.12*rel_threat + 0.18*rel_2ply + 4.5*rel_value + vol_adj`).
- **§5.2 & Figure 2 (`05_bams_search.tex:28-103`):** Replace `exp(-Delta/T), T=12.5` with the actual rule-based Bayesian heuristic (`0.40` blank decay on plays `< 25` pts, `0.35` power-tile decay when a $\ge 38$-pt candidate exists, lower floors `0.05..0.10`, and bag-replenishment regression toward `1.0`). Fix Figure 2 row 1 to a valid 1-tile `+S` hook (`T R A I N E E` + `S` = `TRAINEES`) and label the multiplier accurately (`0.35` multiplicative decay rather than `e^{-50/12.5} \approx 0.018` probability). Explicitly state belief tracking is used in standalone BAMS (when wired in eval) and **not** in Hybrid PIMC.
- **§5.3 (`05_bams_search.tex:104-118`):** Replace `clamp(0.15 + Delta/100)` and `Var[Score]` with `lambda_vol = -0.15 * clamp(Delta/40, -2.0, +2.0)` multiplying centered `compute_board_volatility` (`1.5*tw_open + 0.5*dw_open + 0.2*open_vowels`).
- **§5.4 (`05_bams_search.tex:119-133`):** Replace `K_sim=12`, "hundreds of rollouts", `alpha=0.35`, `WoadWage DAG` with MAGPIE's KWG/WMP generator, `8` candidates, `35` iterations, top-`4` re-rank, and exact `policies.py` weights (`pimc_weight=1.0`, `win_prob_weight=8.0`, `value_weight=3.0`, `volatility_weight=0.4`).

- [ ] **Step 3: Fix §6.1 (`06_late_game.tex:8`) & Appendix A.1 (`appendix/proof_crn.tex`)**
- Update pre-endgame trigger from `1 <= |bag| <= 14` (odd count) to `1 <= |bag| <= 5` with bag-emptying tempo bonus, `bag_rem == 1` sticking hazard, and `len(leave) <= 2` (`bams.py:235,690-708`).
- Rewrite Appendix A.1 Step 3 & Step 4: drop the flawed FKG product-measure "strictly > 0" proof for finite hypergeometric sampling without replacement across differing after-boards; show the exact variance identity $\Var(\Delta_{\CRN}) = \Var(\Delta_{\IRN})(1 - \frac{2\rho\sigma_1\sigma_2}{\sigma_1^2+\sigma_2^2})$, state clearly that positive correlation $\rho > 0$ is an empirical domain property rather than a theorem under board-changing plays, insert measured $\rho$ from Task 2A, and fix `3.0x` to `2.9x` (`1 / (1 - 0.65) = 2.86`).

---

### Task 5: Fix Experimental Reporting, Mechanism Claims, Contradictions & Tone

**Claims Addressed:** Critical Issues #2, #3, #4, #6, #7, Smaller Item 3.

**Files:**
- Modify: `paper/sections/07_experiments.tex`
- Modify: `paper/sections/08_critical_audit.tex`
- Modify: `paper/sections/09_conclusion.tex`
- Modify: `paper/appendix/proof_duplicate.tex`
- Modify: `scripts/analyze_10k_tournament.py`
- Modify: `docs/reports/BENCHMARK_10K_HYBRID_PIMC_VS_TUNED_MAGPIE.md`
- Modify: `README.md`

- [ ] **Step 1: Unify milestone ordering in `scripts/analyze_10k_tournament.py` and Table 5**
Ensure both `analyze_10k_tournament.py` and `07_experiments.tex` Table 5 sort by `pair` index consistently, remove `"the paired t-statistic grew monotonically"` (`07_experiments.tex:194`), and report exact counts: `4,999` pairs / `9,998` games (`pair 4875` missing), game-level win rate `50.18%` (`4,997W - 4,961L - 40D`), and pair-level win rate `53.30%` (`2,652W - 2,322L - 25D`).

- [ ] **Step 2: Standardize SD reporting across Table 1 & Table 4**
Report both `sigma_game` (`57.08` in B1, `52.83` in B2) and `sigma_pair_sum` (`114.17` in B1, `105.66` in B2) clearly labeled in both Table 1 and Table 4.

- [ ] **Step 3: Fix §7.3.1 & Theorem 3 (`07_experiments.tex:147-189`, `appendix/proof_duplicate.tex`)**
- Replace the unsupported opening/defense mechanism narrative with the actual additive decomposition (`+20.48` when moving first and `-12.18` when moving second $\rightarrow +4.15$ average margin $\pm 16.33$ seat effect).
- Clarify in `appendix/proof_duplicate.tex` that seat/luck cancellation holds **under the assumed additive zero-interaction model** and reduces first-order seat/bag bias while leaving substantial game-trajectory noise ($\sigma_{\text{pair}} \approx 105.66$).

- [ ] **Step 4: Fix §8.2, Table 3 & Incorporate New Ablation / Held-Out Results (`07_experiments.tex`, `08_critical_audit.tex`, `09_conclusion.tex`, `README.md`)**
- Replace 80-game Table 3 with the larger $N \ge 500$-pair phase breakdown from Task 2B (or explicitly report its sample size and CI alongside Benchmark 1).
- Rewrite §8.2 so Matchup 2 (`-46.48` pts, $t = -3.72$, 95% CI `[-72.65, -20.30]`) is described accurately as an imprecise but statistically real deficit consistent with Table 6, rather than "noise".
- Replace "confirmatory" / "5.5-sigma discovery" / "insurmountable" / "SOTA" / "Grandmaster" hype language with measured scientific phrasing, explicitly disclosing the dev-seed overlap (`seed = 1000 + 31p`) on the Nov 15 run and presenting the new **held-out fresh-seed, compute-matched, ablation, per-move latency, and endgame fallback rate** results from Task 2B!

---

### Task 6: Fix Bibliography, Scrabble Terminology & AI Disclosure

**Claims Addressed:** Critical Issue #5 (Sokota), Smaller Items 4, 5, 6, 7.

**Files:**
- Modify: `paper/references.bib`
- Modify: `paper/sections/02_related_work.tex`
- Modify: `paper/sections/09_conclusion.tex` (or add AI Disclosure paragraph in §8 / §9)

- [ ] **Step 1: Verify and fix every BibTeX entry in `paper/references.bib`**
- `moravcik2017deepstack`: Fix to all 10 verified authors: `Morav{\v{c}}{\'\i}k, Matej and Schmid, Martin and Burch, Neil and Lis{\'y}, Viliam and Morrill, Dustin and Bard, Nolan and Davis, Trevor and Waugh, Kevin and Johanson, Michael and Bowling, Michael`.
- `silver2017mastering`: Fix `Dharshan, Kumaran` -> `Kumaran, Dharshan`.
- `gordon1994faster`: Fix `number = {3}, pages = {255--265}` -> `number = {2}, pages = {219--232}`.
- `olaughlin2006quackle`: Replace fabricated AAAI 2006 entry with verified `@misc` / technical doc citation for Quackle (`Katz-Brown, Jason and O'Laughlin, John`, 2006, *Quackle* / *"How Quackle Plays Scrabble"*).
- Add verified classic PIMC / strategy-fusion references (Frank & Basin 1998; Long et al. 2010 — exact BibTeX metadata verified via web lookup first).
- Remove `kassis2026scientific` (and if retained anywhere, fix all 4 co-authors; do not cite as Scrabble methodology in §2.3).

- [ ] **Step 2: Fix terminology across `paper/`, `docs/`, and `scripts/`**
- `"Komodo Leave Values"` -> **Kurnia Leave Values** (KLV/KLV2 from Andy Kurnia's `wolges` / MAGPIE, removing attribution to Maven 2002).
- `"B-1 search"` -> Sheppard's Monte Carlo midgame simulator and $B^*$ endgame search (`sheppard2002world`). Remove `"B* search"` attribution to Macondo unless verified in `domino14/macondo`.
- `"WoadWage DAG"` -> MAGPIE's KWG/GADDAG and WordMap (`wmp`) move generator (note `movegen_woadwage.c` in newer MAGPIE targets an unrelated variant).

- [ ] **Step 3: Add transparent AI-Assistance & Data Provenance Disclosure**
Add a concise statement in `paper/sections/08_critical_audit.tex` / `09_conclusion.tex` disclosing: (a) training data provenance (`Woogles.io` $\ge 1800$ Elo games analyzed via Macondo per `collect_woogles.py`) and (b) AI coding/editing agent assistance (`docs/superpowers/` planning/execution workflow), adhering to standard venue policies.

---

### Task 7: Reproducibility, Pinned MAGPIE, SLURM Logs & Salvage Disclosure

**Claims Addressed:** Critical Issues #7e, #8a, #8b.

**Files:**
- Modify: `install.sh:74-94`
- Modify: `.gitignore:232-240`
- Modify: `README.md`, `paper/sections/08_critical_audit.tex`
- Create: `tests/platform/test_install_repro.py` (or shell syntax + patch check)

- [ ] **Step 1: Pin MAGPIE in `install.sh` (`install.sh:74-94`)**
Replace silent skip when `vendor/magpie` does not exist:
```bash
MAGPIE_COMMIT="537c90c9"
if [ ! -d "$MAGPIE_DIR" ]; then
    echo "Cloning MAGPIE at pinned commit $MAGPIE_COMMIT..."
    mkdir -p "$SCRIPT_DIR/vendor"
    git clone https://github.com/jvc56/MAGPIE.git "$MAGPIE_DIR"
    git -C "$MAGPIE_DIR" checkout "$MAGPIE_COMMIT"
fi
```
Keep `/vendor/` gitignored so upstream source isn't duplicated, document GPLv3 compatibility (`vendor/magpie/LICENSE.md` is GPLv3, matching `LICENSE`), and fail with exit 1 if `libmagpie.so`/`libmagpie.dylib` is missing after build.

- [ ] **Step 2: Ship Benchmark 2 SLURM Logs & Disclose Salvage**
In `.gitignore`, un-ignore the three primary Benchmark 2 logs:
```gitignore
!slurm/logs/Mill-2747300.out
!slurm/logs/Mill-2748707.out
!slurm/logs/Mill-2750570.out
```
(Check sizes first — total ~716 KB.) Document `scripts/salvage_mill_run.py`, the 24-core allocation (vs failed 32-core job `Mill-2744270.out`), and `phase_spreads: {}` in §8.4 and `README.md`.

- [ ] **Step 3: Document Seed Non-Determinism in C Rollouts**
Explicitly state in `README.md`, `docs/how_to/TESTING_AND_VERIFICATION_GUIDE.md`, and §8.4 that `--seed` / `ScrabbleBag(seed)` fixes the Python tile bag permutation identically across runs, whereas MAGPIE's internal `simulate` PRNG is unseeded across independent invocations.

---

### Task 8: Final Paper Compilation, Test Verification & Commit

**Claims Addressed:** All claims end-to-end (`/verification-before-completion`).

- [ ] **Step 1: Rebuild paper cleanly**
Run: `./scripts/build_paper.sh`
Verify: Exit 0, `0` overfull hboxes in `paper/main.log`, `0` undefined references/citations.

- [ ] **Step 2: Verify full pytest suite**
Run: `CUDA_VISIBLE_DEVICES="" ./venv/bin/pytest tests/ visualizer/tests/ -q`
Verify: `0` failures.

- [ ] **Step 3: Run benchmark verification script**
Run: `./scripts/reproduce_benchmarks.sh --verify`
Verify: All reported numbers in `README.md`, `paper/`, and `docs/` match primary JSON/checkpoint telemetry cleanly.

- [ ] **Step 4: Commit and review final diff**
Stage and commit all paper, doc, test, and install reproducibility updates cleanly.
