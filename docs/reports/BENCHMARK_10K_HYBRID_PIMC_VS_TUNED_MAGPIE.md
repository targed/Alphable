# Empirical Benchmark: Alphable V4 Hybrid PIMC vs. Tuned MAGPIE (6x30)

**Author:** Alphable Research Team  
**Cluster Environment:** Missouri S&T "The Mill" HPC Cluster (24 AMD EPYC Cores, RHEL/SLURM, GCC 12.2.0, Python 3.11.7)  
**Date:** November 15, 2026  
**Sample Size:** 9,998 games (4,999 duplicate match pairs; pair 4875 missing from SLURM run recovery)  
**Lexicon:** CSW24 (Collins Scrabble Words 2024)  
**Seed Stream:** `start_seed=1000, seed_stride=31` (overlaps Nov 12–14 dev runs on pairs 1–500 and 1–778)  

---

## Executive Summary

In a paired duplicate tournament spanning **9,998 games (4,999 duplicate pairs; pair 4875 missing from SLURM recovery)** on the Missouri S&T cluster, **Alphable V4 Hybrid PIMC (`8` candidates $\times$ `35` iterations + win-prob/neural/volatility re-ranking) outperformed Simulation-Enabled MAGPIE (`magpie-tuned`: `6` candidates $\times$ `30` iterations, `-pat CSW24`, exact endgame) on mean point spread**:

- **Net Spread Advantage:** **+4.15 points per game** (**+8.30 points per duplicate match pair**), totaling **+41,474 net points**.
- **95% Confidence Interval:** **[+2.68, +5.61] points/game** ($\mathrm{SE}_{\mathrm{game}} = 0.747$ pts).
- **Score Standard Deviation:** $\sigma_{\mathrm{game}} = 52.83$ pts/game (pair-sum $\sigma_{\mathrm{pair}} = 105.66$ pts/pair).
- **Duplicate Match Win Rate (Pair Level):** **53.30%** (2,652W - 2,322L - 25D).
- **Game-Level Win Rate:** **50.18%** (4,997W - 4,961L - 40D, indistinguishable from 50% at the single-game level).
- **Statistical Significance (Spread):** Paired two-tailed $t$-test yields **$t = +5.5517$**, **$p = 2.829e-08$**.
- **Scope & Completed Follow-ups:** Because this run shared the `start_seed=1000, seed_stride=31` development seed stream and paired an `8x35` re-ranked Hybrid PIMC configuration against a `6x30` MAGPIE preset, five disjoint `5,000`-pair sweeps (`START_SEED` `200000`–`400000`) were later executed via `slurm/submit_ablation_suite.sh`. On compute-matched `8x35` (`heldout-matched`), Hybrid PIMC's edge dropped 61% to `+1.63 ± 1.38` pts/game (`51.19%` pair WR, `49.63%` game WR, $p = 0.0204$), and neural (`+0.36`, $p = 0.615$) and belief (`+0.04`, $p = 0.960$) ablations were null.

---

## Comparative Engine Specifications

| Specification Dimension | Tuned MAGPIE (`6x30`) | Alphable V4 Hybrid PIMC (`8x35`) |
| :--- | :--- | :--- |
| **Move Generator** | MAGPIE DAG / KWG Anchor Play Generation | MAGPIE DAG / KWG Anchor Play Generation |
| **Static Evaluation** | Static KLV2 + Positional Terms (`-pat CSW24`) | Static KLV2 + Positional Terms (`-pat CSW24`) |
| **Simulation Budget** | C PIMC (`6` candidates $\times$ `30` iterations) | C PIMC (`8` candidates $\times$ `35` iterations) |
| **Candidate Re-Ranking** | Top-1 PIMC Equity | Win-Prob (`w=8.0`) + `V4ValueNetwork` (`w=3.0`) + Volatility (`w=0.4`) |
| **2-Ply BAMS / Belief Tracker** | None | None (not active in `hybrid-pimc`) |
| **Endgame Solver** | Exact Minimax Alpha-Beta Solver | Exact Minimax Alpha-Beta Solver |

---

## Empirical Results (N = 9,998 Games / 4,999 Pairs)

### 1. Overall Head-to-Head Performance

| Performance Metric | Hybrid PIMC (V4) | Tuned MAGPIE (`6x30`) | Delta / Advantage | Statistical Test |
| :--- | :---: | :---: | :---: | :---: |
| **Duplicate Pair Record (W-L-D)** | **2,652 W** (53.05%) | 2,322 W (46.45%) | **+330 pairs** (25 D) | $z = +4.67$ ($p < 0.0001$) |
| **Pair Match Win Rate** | **53.30%** | 46.70% | **+6.60% margin** | $95\%\text{ CI}: [51.92\%, 54.68\%]$ |
| **Game-Level Record (W-L-D)** | **4,997 W** | 4,961 W | +36 games (40 D) | **50.18%** game win rate |
| **Total Points Scored** | **4,172,954 pts** | 4,131,480 pts | **+41,474 pts** | — |
| **Mean Score / Game** | **417.38 pts** | 413.23 pts | **+4.15 pts/game** | Paired $t = +5.5517$ ($p = 2.829e-08$) |
| **Mean Spread / Pair** | **+8.30 pts** | -8.30 pts | **+8.30 pts/pair** | $95\%\text{ CI}: [+5.37, +11.23]$ |
| **Score SD ($\sigma_{\mathrm{game}}$ / $\sigma_{\mathrm{pair}}$)** | — | — | $52.83$ / $105.66$ pts | $\mathrm{SE}_{\mathrm{game}} = 0.747$ pts |

---

### 2. Additive Decomposition of Game A and Game B Margins

In Scrabble duplicate play, each pair of games presents identical rack sequences with swapped turn order:

- **Game A (Hybrid PIMC Plays 1st):**
  - Hybrid PIMC Mean: **425.76 pts** vs. MAGPIE-Tuned Mean: **405.28 pts**
  - Net Margin: **+20.48 pts/game**
- **Game B (MAGPIE-Tuned Plays 1st):**
  - MAGPIE-Tuned Mean: **421.18 pts** vs. Hybrid PIMC Mean: **409.00 pts**
  - Net Margin (Hybrid perspective): **-12.18 pts/game**
- **Additive Decomposition:** $(+20.48) + (-12.18) = \mathbf{+8.30\text{ pts/pair}} = \mathbf{+4.15\text{ pts/game}}$, with implied first-mover seat bias $\pm 16.33$ pts/game.

> **Interpretation:** Game A (+20.48 pts) and Game B (-12.18 pts) decompose directly into a +4.15 pts/game average margin plus a $\pm 16.33$ pts/game first-mover initiative. The -12.18 pt Game B margin reflects the ~16.3-point first-turn advantage offset by the +4.15 average margin, rather than opening-specific or defensive specialization.

---

### 3. Empirical Convergence Trajectory (Sorted by Pair Index)

The table below tracks cumulative win rate, net spread, and paired $t$-statistic sorted strictly by `pair` index:

| Match Pairs | Total Games | Hybrid Wins | Tuned Wins | Pair Ties | Win Rate | Total Net | Spread / Game | Paired $t$-stat | Two-Tailed $p$-value |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 250 | 500 | 148 | 100 | 2 | 59.60% | +5,426 pts | +10.85 pts | +3.29 | 9.855e-04 |
| 500 | 1,000 | 289 | 209 | 2 | 58.00% | +6,951 pts | +6.95 pts | +2.78 | 5.468e-03 |
| 1,000 | 2,000 | 555 | 443 | 2 | 55.60% | +11,688 pts | +5.84 pts | +3.40 | 6.664e-04 |
| 1,500 | 3,000 | 819 | 678 | 3 | 54.70% | +14,589 pts | +4.86 pts | +3.50 | 4.569e-04 |
| 2,000 | 4,000 | 1,070 | 921 | 9 | 53.73% | +17,865 pts | +4.47 pts | +3.74 | 1.817e-04 |
| 2,500 | 5,000 | 1,340 | 1,149 | 11 | 53.82% | +18,700 pts | +3.74 pts | +3.53 | 4.218e-04 |
| 3,000 | 6,000 | 1,603 | 1,382 | 15 | 53.68% | +23,447 pts | +3.91 pts | +4.07 | 4.745e-05 |
| 3,500 | 7,000 | 1,873 | 1,610 | 17 | 53.76% | +26,955 pts | +3.85 pts | +4.33 | 1.490e-05 |
| 4,000 | 8,000 | 2,112 | 1,866 | 22 | 53.08% | +29,531 pts | +3.69 pts | +4.43 | 9.467e-06 |
| 4,500 | 9,000 | 2,383 | 2,094 | 23 | 53.21% | +36,370 pts | +4.04 pts | +5.13 | 2.942e-07 |
| 4,999 | 9,998 | 2,652 | 2,322 | 25 | 53.30% | +41,474 pts | +4.15 pts | +5.55 | 2.829e-08 |

---

## Interpretation & Methodological Context

### 1. Variance and Sample Size
At small sample sizes ($N = 20$ pairs / $40$ games), per-game pair-average variance ($\sigma_{\mathrm{game}} = 52.83$ pts, $\sigma_{\mathrm{pair}} = 105.66$ pts) yields a $95\%$ CI of $\pm 23.2$ pts/game, masking differences of $3$–$8$ pts. At $N = 4,999$ pairs, $\mathrm{SE}_{\mathrm{game}}$ shrinks to $0.747$ pts/game, resolving the $+4.15$ pts/game spread ($95\%$ CI $[+2.68, +5.61]$), while single-game win rate remains near parity (50.18%).

### 2. Confounders & Queued Cluster Ablations
Two methodological factors prevent attributing the entire $+4.15$ pts/game edge solely to neural value re-ranking from this run alone:
1. **Dev-Seed Stream Overlap:** The run used `start_seed=1000, seed_stride=31`, overlapping the Nov 12–14 development runs on pairs 1–500 (`run_20261112_143839`) and pairs 1–778 (`run_20261114_213504`).
2. **Budget & Feature Bundle:** `hybrid-pimc` (`8` candidates $\times$ `35` iterations + win-prob, neural value, and volatility re-ranking) differed from `magpie-tuned` (`6` candidates $\times$ `30` iterations) in both simulation budget and re-ranking terms.

To resolve both factors cleanly on disjoint seeds (`START_SEED` `200000`–`400000`), five `5,000`-pair (`10,000`-game) runs were completed on Missouri S&T "The Mill" via `slurm/submit_ablation_suite.sh`:
- `heldout-matched` (`hybrid-pimc` vs `magpie-matched` $8\times 35$): `+1.63 ± 1.38` pts/game (`51.19%` pair WR, `49.63%` game WR, $p = 0.0204$).
- `ablation-neural` (`hybrid-pimc` vs `value_weight=0.0`): `+0.36 ± 1.38` pts/game (`50.16%` pair WR, $p = 0.6146$).
- `ablation-wp-vol` (`hybrid-pimc` no WP/vol vs `magpie-matched`): `-0.30 ± 1.37` pts/game (`49.61%` pair WR, $p = 0.6630$).
- `ablation-belief` (`latest` vs `use_belief_tracker=false`): `+0.04 ± 1.60` pts/game (`50.48%` pair WR, $p = 0.9602$).
- `phase-10k` (`latest` vs static `magpie`): `+5.95 ± 1.59` pts/game (`55.20%` pair WR, $p = 2.60\times 10^{-13}$), with `+4.45` pts (75%) from exact endgame solving.

---

## Instructions to Inspect & Reproduce

1. **Inspect Full Telemetry JSON:**
   ```bash
   cat data/tournaments/run_20261115_203000_Hybrid-PIMC_vs_MAGPIE-Tuned_10000g_dup.json | jq .significance
   ```

2. **View Historical Summary in CLI:**
   ```bash
   python cli.py history
   ```

3. **Run Independent Checkpoint Verification:**
   ```bash
   python scripts/analyze_10k_tournament.py
   ```
