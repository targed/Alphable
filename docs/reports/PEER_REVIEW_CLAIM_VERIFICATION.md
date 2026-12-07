# Primary-Source Verification of Adversarial Peer Review Claims

**Date:** 2026-12-07  
**Target Document:** [`Alphable Adversarial Peer Review.md`](../../Alphable%20Adversarial%20Peer%20Review.md)  
**Purpose:** Independent primary-source verification of every factual, statistical, algorithmic, and bibliographic claim in the adversarial peer review against repository source code, telemetry files, compiled checkpoints, SLURM logs, MAGPIE C sources, `docs/papers/2511.07312v2.pdf`, and scholarly records.

---

## Summary Ledger

| Claim Group | Verdict | Nuance / Exception Found |
| :--- | :--- | :--- |
| **What Holds Up (Benchmarks 1 & 2 stats)** | **VALID** | Table 5 milestones match **unsorted** checkpoint completion order, whereas `BENCHMARK_10K_HYBRID_PIMC_VS_TUNED_MAGPIE.md` (via `analyze_10k_tournament.py`) sorts by pair index (`5.84`/`3.74` vs `6.10`/`3.68`). |
| **1. Hybrid doesn't use belief tracker** | **VALID** | Additionally, `GameSimulator.play_game()` in [`alphable/platform/eval.py`](../../alphable/platform/eval.py) never calls `record_opponent_move()` either, so belief tracking was inactive during standalone BAMS (`latest`) tournament runs as well. |
| **2. No neural ablation; not compute-matched** | **VALID (Partial on silent endgame fallback)** | Hybrid runs 8 cands @ 35 iters + win-prob + neural + volatility + top-4 re-rank vs Tuned MAGPIE 6 cands @ 30 iters. However, testing `magpie_tuned_policy` on a sample endgame CGP returned `magpie_endgame_solve` cleanly without falling through (runtime fallback rate across full games is unlogged). |
| **3. Confirmatory test not held out** | **VALID (Partial on git squash)** | All Nov 12–14 dev runs share `start_seed=1000, stride=31` with the 5,000-pair run, and the "5.5-sigma discovery" framing is overstated. **Correction:** git history was *not* squashed (`77ecc5f` -> `dce0d24` -> `7a70998` -> `bec0382` preserve the exact tuning trail). |
| **4. §8.2 contradicts itself** | **VALID** | Matchup 2 CI excludes zero (`[-72.65, -20.30]` exact $t$-CI, `[-69.64, -23.32]` via §8.2 formula). Table 3 (`+17.67` late-game) comes from 80-game probe `run_20261109_171805` (`mean=+13.7`, CI `[-4.7, +32.0]`, $p=0.1522$). |
| **5. Strategy-fusion framing unsupported** | **VALID** | `2511.07312v2.pdf` has 0 mentions of strategy fusion/PIMC/determinization. `vendor/magpie/src/impl/random_variable.c:561` plays `get_top_equity_move` per player's own rack (not clairvoyant). Eq. 4 & "guarantees non-anticipative" are misstated. |
| **6. §7.3.1 opening/defense misreading** | **VALID** | $+20.48$ and $-12.18$ equal $4.15 \pm 16.33$ (pure additive skill + seat). Contradicts "prevents defensive concessions"; pair SD is $105.66$. |
| **7. Headline metrics incomplete** | **VALID** | 4,999 pairs / 9,998 games (pair 4875 missing); game-level WR is 50.18% (`4997-4961-40`); Table 1 reports average $\sigma=57.0845$ while Table 4 reports pair sum $\sigma=105.66$; Table 5 $t$ is non-monotonic; SLURM logs exist locally in gitignored `slurm/logs/` rather than committed. |
| **8. Reproducibility** | **VALID (License compatible)** | `/vendor/` is gitignored; `install.sh` skips missing vendor silently; both Alphable and MAGPIE use GPLv3 (license-compatible once pinned). Same seed (`1000`, `1031`, `1062`) produced different scores between `Nov 12 1k` and `HPC ckpt`. |
| **Paper vs. Code Table (Rows 1–9)** | **VALID (All 9 rows)** | One detail: code uses `HuberLoss(delta=0.1)` (`train_value.py:135`), whereas paper states $\delta=1.0$ (`04_neural_architecture.tex:71`); both behave near MSE on squashed targets `[-0.64, 1.0]`. |
| **Smaller Items (Appendix, Fig 2, Tone, Names, Data, Refs, Kassis/AI)** | **VALID** | With one nuance on `WoadWage`: upstream `jvc56/MAGPIE` added `movegen_woadwage.c` for the unrelated Woadwage variant (seen in newer cluster builds), not regular Scrabble move generation (`move_gen.c` / `KWG` / `WMP`). |

---

## Detailed Verification Findings

### 0. Baseline Telemetry Verification
- **Benchmark 1 (`data/tournaments/run_20261016_155029_V4-Champion_vs_Base-MAGPIE_10000g_dup.json`):** Recomputing directly from the 5,000 `details` records yields `2,746W - 2,183L - 71D`, per-game mean `+7.0630`, sample SD `57.0845`, paired $t = 8.7489$.
- **Benchmark 2 (`data/tournaments/checkpoints/hybrid-pimc_vs_magpie-tuned_10k-hpc.checkpoint.jsonl` and `run_20261115_203000_Hybrid-PIMC_vs_MAGPIE-Tuned_10000g_dup.json`):** Recomputing directly yields **4,999 pairs** (pair `4875` is missing from `1..5000`), total net `+41,474`, pair SD `105.66`, paired $t = 5.5517$, $p = 2.829 \times 10^{-8}$, match record `2,652W - 2,322L - 25D` (`53.30%`), game record `4,997W - 4,961L - 40D` (`50.18%`).
- **Table 5 milestone order nuance:** Sorting pairs by pair index gives `N=1000: +5.84 (t=3.40)` and `N=2500: +3.74 (t=3.53)` (matching `docs/reports/BENCHMARK_10K_HYBRID_PIMC_VS_TUNED_MAGPIE.md`), whereas unsorted SLURM checkpoint completion order gives `N=1000: +6.10 (t=3.55)` and `N=2500: +3.68 (t=3.47)` (matching Table 5 in `paper/sections/07_experiments.tex`).

### 1. Critical Issue 1: Belief Tracker Unused in Hybrid (and Tournament Eval)
- **`alphable/search/bams.py:440-558` (`select_move_hybrid_pimc`):** Never references `self.opp_tracker`, `self.belief_net`, or `sample_opponent_racks`. It generates top 8 moves, calls `self.engine.simulate_candidates(iterations=35, ...)`, and re-ranks the top 4 using `sim_equity`, relative `win_prob`, `value_net`, and `compute_board_volatility`.
- **`alphable/platform/eval.py:162-328` (`GameSimulator.play_game`):** Policies are plain `bams.select_move` callables (`policies.py:472`). `record_opponent_move()` is **never called** anywhere in `eval.py` or `cli.py` (its only call site in the repo is `tests/e2e/test_e2e_tier3_combinations.py:36`). Thus `OpponentTracker.tile_weights` stayed at uniform `1.0` during simulated tournaments too.
- **Contradicted claims in paper:** Abstract (`00_abstract.tex:2`), Contribution #2 (`01_introduction.tex:33`), Figure 1 (`04_neural_architecture.tex:22,29,35`), §5.2 (`05_bams_search.tex:28-102`), and §8.3 (`08_critical_audit.tex:58`).
- **Missing ablation:** `git grep` shows no belief on/off tournament or audit anywhere in `data/` or `scripts/`.

### 2. Critical Issue 2: Unisolated Neural Value & Non-Compute-Matched Baseline
- **`alphable/platform/policies.py:211-220` & `bams.py:453,469,479`:** `hybrid-pimc` calls `generate_moves(..., max_candidates=8)`, simulates `sim_iterations=35` on 8 candidates, takes top 4, and blends `sim_equity*1.0 + rel_wp*8.0 + rel_nn*3.0 + vol_adj` (`volatility_weight=0.4`).
- **`alphable/platform/policies.py:304-355`:** `magpie-tuned` calls `generate_moves(..., max_candidates=6)`, simulates `sim_iters=30` (`engine.simulate(iterations=30)`), and takes the simulated top move without `win_prob_weight`, neural re-ranking, or volatility control.
- **Throughput & threading (`alphable/engine/magpie_bindings.py:177` & `eval.py:404`):** `MAGPIE_THREADS=1` inside tournament workers; no per-move latency telemetry was saved in `hybrid-pimc_vs_magpie-tuned_10k-hpc.checkpoint.jsonl` or `run_20261115_203000`.
- **Endgame fallback (`policies.py:310-326`):** `magpie_tuned_policy` wraps `engine.solve_endgame()` in `try/except Exception: pass`. Running a smoke check on the test endgame CGP returned `magpie_endgame_solve` (`14A RATCHED 87`), so it works when CGP/depth succeed, but silent fallback occurrences during the 10k tournament were not logged.

### 3. Critical Issue 3: Non-Held-Out Confirmatory Test & Seed Overlap
- **`alphable/platform/eval.py:532-574`:** Default `start_seed=1000`, `seed_stride=31` generates `seed = 1000 + p * 31`.
- **Telemetry overlap:** Every Nov 12–14 Hybrid run (`103230`, `114725`, `121014`, `143839` [500 pairs], `213504` [778 pairs]) used the same seed sequence `[1000, 1031, 1062, ...]` as `run_20261115_203000` (4,999 pairs, starting at `[1000, 1031, 1062]`). Probe spreads varied widely (`-12.2`, `-23.8` [$t=-2.34$], `-16.8`, `+27.4`, `+7.6`).
- **Git history correction:** The commit trail is *not* squashed; commits `77ecc5f` -> `dce0d24` -> `7a70998` -> `bec0382` preserve the config edits (`max_candidates: 15 -> 8`, `sim_iterations: 25 -> 35`, `win_prob_weight: 15.0 -> 8.0`, `value_weight: 4.5 -> 3.0`, relative re-ranking) and PIMC column parser fix. Calling the Nov 15 run an independent "confirmatory" test and "5.5-sigma discovery" remains invalid due to seed reuse and iterative tuning.

### 4. Critical Issue 4: §8.2 Self-Contradictions & 80-Game Table 3
- **`data/audit/m3_magpie_ceiling.json` & `paper/sections/08_critical_audit.tex:25,35-48`:** Matchup 2 (`-46.48`, $t=-3.716$, $p=0.00147$, $N=20$ pairs) has 95% CI `[-72.65, -20.30]` (exact $t$) and `[-69.64, -23.32]` (§8.2's `±23.16` formula), which strictly excludes zero and matches Table 6 Row 1 (`+63.02`) minus Row 3 (`+0.38`).
- **`data/tournaments/run_20261109_171805_V4-Champion_vs_Base-MAGPIE_80g_dup_m2_phase_sensitivity.json` vs `07_experiments.tex:72-98` (Table 3):** Table 3's values (`-1.89`, `-2.11`, `+7.60`, `+10.07`, late-game `+17.67`) come verbatim from this 40-pair (80-game) probe whose net spread is `+13.7` with 95% CI `[-4.7, +32.0]` ($t=1.46$, $p=0.1522$), not from Benchmark 1 (`+7.06`).

### 5. Critical Issue 5: Strategy-Fusion Framing
- **`docs/papers/2511.07312v2.pdf` (Sokota et al., 2026):** Full-text search shows **0 occurrences** of `"strategy fusion"`, `"PIMC"`, `"perfect information monte carlo"`, `"determiniz"`, or `"clairvoy"`. Citations in `01_introduction.tex:17`, `02_related_work.tex:20`, and `03_game_formulation.tex:33` misattribute strategy fusion to Sokota et al.
- **`vendor/magpie/src/impl/random_variable.c:553-572`:** During `sim_rollout`, each ply selects `get_top_equity_move(game, move_list)` using only `player_on_turn`'s own rack; rollouts are not clairvoyantly solved over opponent hands.
- **`03_game_formulation.tex:24-43`:** Eq. 4 places $\E_\omega$ outside $\min_{o_1}\max_{a_2}$ (determinized form), Theorem 1 simply states $\E[\max] \ge \max \E$ (trivial Jensen's inequality for $\max$, not minimax theorem), and `05_bams_search.tex:24-26` describes a sampled-determinization estimator (`N=24` samples) whose "guarantees non-anticipative" property is asserted without proof.

### 6. Critical Issue 6: §7.3.1 Opening/Defense Mechanism & Theorem 3
- **`07_experiments.tex:147-189` & `run_20261115_203000`:** `hybrid_as_first_spread_mean = +20.48`, `hybrid_as_second_spread_mean = -12.18`, giving $(+20.48 + (-12.18))/2 = +4.15$ skill and $(+20.48 - (-12.18))/2 = +16.33$ seat bias. This fits Theorem 3's additive `Skill + Seat` model directly and provides no evidence of an opening/defense asymmetry; `-12.18` contradicts "prevents unnecessary defensive concessions" (`07_experiments.tex:153`).
- **`appendix/proof_duplicate.tex:18-65`:** Theorem 3 assumes $S_{i,j}(\sigma) = \mu_i + \mathrm{Seat}_j + \mathcal{L}_j(\sigma) + \epsilon_{i,j}(\sigma)$ with zero-mean interactions, making seat/luck cancellation circular by assumption, and leaving pair SD $\approx 105.66$ points.

### 7. Critical Issue 7: Headline Reporting & Provenance
- **Counts:** `4,999` pairs (`9,998` games), pair `4875` missing.
- **Game-level win rate:** `4,997W - 4,961L - 40D` = `50.18%` (`(4997+20)/9998`), not reported in `07_experiments.tex`.
- **Inconsistent pair SD:** Table 1 (`07_experiments.tex:36`) prints `s = 57.0845` (SD of per-game pair average `net_spread / 2`), whereas Table 4 (`07_experiments.tex:132`) prints `s = 105.66` (SD of pair sum `net_spread`) alongside per-game `SE = 0.747` (`105.66 / 2 / sqrt(4999)`).
- **Non-monotonic `t`:** Table 5's `t`-values are `3.29, 2.78, 3.55, 3.48, 3.73, 3.47, 4.06, 4.34, 4.36, 5.07, 5.55` (note: in unsorted file order), not strictly monotonic as claimed in `07_experiments.tex:194`.
- **SLURM logs & salvage:** `.gitignore:240` ignores `slurm/logs/`, so `Mill-2747300.out`, `Mill-2748707.out`, `Mill-2750570.out` exist locally but are absent from GitHub clones; only failed 32-core `slurm/Mill-2744270.out` (missing `requirements.txt`) is tracked in `git ls-files slurm/`. `scripts/salvage_mill_run.py` reconstructs checkpoint entries from `Mill-2747300.out` without `phase_spreads`.

### 8. Critical Issue 8: Reproducibility & Licensing
- **`.gitignore:233` & `install.sh:83`:** `/vendor/` is gitignored, and `install.sh` skips Step 4 silently if `vendor/magpie` is missing (`if [ -d "$MAGPIE_DIR" ]; then ...`).
- **License compatibility:** `vendor/magpie/LICENSE.md` is GNU GPLv3, matching `LICENSE` (GPLv3). Compatible once documented/pinned.
- **Non-deterministic seeds:** Identical code and seed (`1000`, `1031`, `1062`, CSW24) yielded different scores in `run_20261112_143839` vs `hybrid-pimc_vs_magpie-tuned_10k-hpc.checkpoint.jsonl` because `ScrabbleBag(seed)` only fixes Python bag draws while MAGPIE C `simulate` uses its own internal RNG state.

### 9. Paper vs. Code Table (Verified Row by Row)
1. **Training data:** Paper (`04_neural_architecture.tex:69`) claims `500,000` positions from MC rollouts + KLV2. Code (`data/value/train_distilled.npz` & `val_distilled.npz`) has `22,869` train + `2,540` val samples (`macondo_distill.py:65-71`) normalized to `0.75*tanh(eq/50) + 0.25*tanh(margin/100)` (`[-0.641, +0.996]`), matching `v4_value_net_best.pt` (`val_loss=0.00930`, `corr_target=0.7388`).
2. **Model architecture:** Paper (`04_neural_architecture.tex:43-65`) claims `28` channels, `7x7` conv, `4` blocks, `64-d`, `4` heads. Code (`value_net.py:53-158`) implements `32` channels, `3x3` conv, 4 stages × 2 BasicBlocks = `8` residual blocks, `512-d`, `8` heads, state-vector cross-attention (not 7-tile rack token queries).
3. **Loss:** Paper (`04_neural_architecture.tex:71`) claims `Huber delta=1.0` for `>=150` pt blowouts; code (`train_value.py:135`) uses `nn.HuberLoss(delta=0.1)` on `tanh`-compressed targets `[-0.64, +1.0]`.
4. **Belief update:** Paper (`05_bams_search.tex:97-102`) writes `exp(-Delta_forf / T)` with `T=12.5`; code (`belief_net.py:63-86`) uses hard-coded multipliers (`0.15, 0.25, 0.10, 0.40, 0.35`) and floors (`0.05..0.10`), no temperature `T`.
5. **Hybrid scoring:** Paper (`05_bams_search.tex:124-131`) writes `K_sim=12`, "hundreds of rollouts", `Q_hybrid = Q_PIMC + 0.35*V_net - lambda*Var`; code (`bams.py:453-536`, `policies.py:212-218`) uses `8` candidates, `35` iterations, top-`4` re-rank, `sim_equity*1.0 + rel_wp*8.0 + rel_nn*3.0 + vol_adj` (`vol_weight=0.4`).
6. **Volatility:** Paper (`05_bams_search.tex:111-115`) writes `lambda = clamp(0.15 + Delta/100, -0.30, +0.60)` multiplying `Var[Score(o)]`; code (`bams.py:375-378, 716-744`) computes `lambda = -0.15 * clamp(Delta/40, -2.0, +2.0)` multiplying `compute_board_volatility()` (`1.5*tw_open + 0.5*dw_open + 0.2*open_vowels`).
7. **BAMS Eq. 13:** Paper (`05_bams_search.tex:10,24`) states top $N=24$ opponent replies and `Q_BAMS = score + mean(-opp + r + V)`; code (`bams.py:277,388-394`) draws `N=24` rack samples (`best_reply` top-1) and blends `cand.equity - 0.12*rel_threat + 0.18*rel_2ply + 4.5*rel_value + vol_adj`.
8. **Pre-endgame:** Paper (`06_late_game.tex:8`) states bag `1..14` and leaving an odd bag count; code (`bams.py:235,690-708`) triggers at bag `1..5` and rewards bag-emptying parity, `bag_rem == 1` sticking, and `len(leave) <= 2`.
9. **Unverified telemetry:** Paper's CRN $\rho \in [0.65, 0.85]$ ($\bar{\rho} \approx 0.74$, `proof_crn.tex:62`) and `4.2 ms GPU / 14.8 ms CPU` (`04_neural_architecture.tex:78`) have no generating script or saved raw measurement data in the repo.

### 10. Smaller Items
- **Appendix A.1 (`proof_crn.tex:54-68`):** FKG inequality guarantees $\Cov \ge 0$ (not strictly $>0$), requires a product measure (sampling without replacement from a finite pool is negatively associated, not i.i.d. product measure), monotonicity of $g_i(r_2)$ in a single scalar $S^*(r_2)$ across different boards $\board \oplus c_1$ vs $\board \oplus c_2$ is asserted without proof, and $1/(1-0.65) = 2.857 \approx 2.9\times$ (not `3.0x`).
- **Figure 2 (`05_bams_search.tex:56-84`):** Row 1 shows 6 tiles `T R A I N E` plus 1 TWS square `+S`, which only leaves room for `TRAINES` (`TRAINEES` requires 2 tiles `E` and `S`); `exp(-50/12.5) ≈ 0.018` is a likelihood ratio, not a posterior probability.
- **Tone:** Uncalibrated hype words (`"insurmountable"`, `"Decisive 5.5-Sigma Superiority"`, `"SOTA"`).
- **Terminology:**
  - `KLV` in `vendor/magpie/README.md:383` and `src/ent/klv.h:19` is **Kurnia Leave Values** (`wolges`), not "Komodo Leave Values", and did not appear in Maven (2002).
  - `"B-1 search"` (`02_related_work.tex:10`) is erroneous; Sheppard (2002) used Monte Carlo simulation midgame and $B^*$ search in the endgame (not Macondo midgame).
  - `"WoadWage DAG"` (`05_bams_search.tex:124`) misnames regular Scrabble's KWG/GADDAG/WMP generator after `movegen_woadwage.c` (added in newer upstream MAGPIE for the unrelated Woadwage variant).
- **Data provenance:** [`alphable/training/collect_woogles.py`](../../alphable/training/collect_woogles.py) shows training data derives from Woogles.io games ($\ge 1800$ rating, analyzed by Macondo), undocumented in the paper.
- **References (`paper/references.bib`):**
  - `moravcik2017deepstack` (`Science` 356(6337):508–513, 2017): missing Trevor Davis and Michael Johanson; `Dustin, Dustin` should be `Morrill, Dustin`; `Cesari, Ondřej` is hallucinated.
  - `silver2017mastering` (`arXiv:1712.01815`): `Dharshan, Kumaran` should be `Kumaran, Dharshan`.
  - `gordon1994faster` (*Software: Practice and Experience*): `24(3):255--265` should be `24(2):219--232`.
  - `olaughlin2006quackle`: no AAAI 2006 paper exists; cite Quackle (`github.com/quackle/quackle` / "How Quackle Plays Scrabble").
  - `kassis2026scientific` (`arXiv:2609.00065`): 4 of 5 co-authors' names are corrupted (`Vinayak Agarwal`, `Yuhuan He`, `Darshil Patel`, `Aubrey M. Brueckner`), and the paper is an LLM agent-skills library (`scientific-agent-skills`), alongside `docs/superpowers/` planning artifacts requiring an AI-use disclosure if required by the target venue.
