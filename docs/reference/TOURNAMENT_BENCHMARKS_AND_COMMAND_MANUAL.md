# Alphable: Tournament Benchmarks & Command Manual

**Location**: `docs/reference/TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md`  
**Last Updated**: 2026-12-06  
**Status**: Active Reference

---

## 1. What Was Evaluated (The Two 10,000-Game Benchmarks)

Our evaluation covers two 10,000-game paired duplicate tournaments (CSW24 lexicon) plus an intermediate parameter ceiling audit that connects them:

1. **Benchmark 1: Standalone 2-Ply BAMS (`latest`) vs. 1-Ply Static MAGPIE (`magpie`)**
   - **Command:**
     ```bash
     python cli.py tournament --model latest --opponent magpie --games 10000 --duplicate
     ```
   - **Run ID / Telemetry:** `run_20261016_155029` ([`data/tournaments/run_20261016_155029_V4-Champion_vs_Base-MAGPIE_10000g_dup.json`](file:///home/targed/Documents/Git/Alphable/data/tournaments/run_20261016_155029_V4-Champion_vs_Base-MAGPIE_10000g_dup.json))
   - **Result:** 5,000 duplicate pairs (10,000 games), $2,746\text{W} - 2,183\text{L} - 71\text{D}$, **55.63% match win rate**, **+7.06 pts/game** ($\sigma_{\mathrm{game}} = 57.08$, $\sigma_{\mathrm{pair}} = 114.17$, $t = 8.7489$, $p = 2.900 \times 10^{-18}$).
   - **Takeaway:** 2-ply BAMS outperforms 1-ply static KLV heuristics across all five 1,000-pair blocks. The full 5,000-pair phase-instrumented sweep (`phase-10k`, `run_20261208_101343`, `START_SEED=400000`) scored $+5.95 \pm 1.59$ pts/game ($55.20\%$ pair WR, $p = 2.60 \times 10^{-13}$), proving that $+4.45 \pm 0.89$ pts/game ($75\%$ of the gain) came from exact alpha-beta endgame solving ($p = 2.31 \times 10^{-22}$) rather than midgame ($+1.33$, $p = 0.0537$) or pre-endgame heuristics ($-0.33$, $p = 0.518$).

2. **Parameter Ceiling Audit (`latest` vs. `magpie-tuned`)**
   - When MAGPIE's native C PIMC rollouts (`6` cands $\times$ `30` iters, ~98k nps), `-pat CSW24`, and exact alpha-beta endgame solver are turned on (`magpie-tuned`), `magpie-tuned` beats `magpie` by $+63.02$ pts (20 pairs, $t = 4.54$) and beats standalone 2-ply BAMS (`latest`) by **46.48 pts/game** (20 pairs, 20% win rate, $t = -3.72$, 95% CI $[-72.65, -20.30]$).
   - Enabling `-pat CSW24` inside BAMS (`--model v4-pat`) adds $+2.05$ pts over `latest` (10 pairs, $p = 0.93$), and Python 2-ply search cannot match native C rollout depth.

3. **Benchmark 2: Hybrid PIMC (`hybrid-pimc`, 8x35 + re-ranking) vs. Simulation-Enabled MAGPIE (`magpie-tuned`, 6x30)**
   - **Command (run on Missouri S&T "The Mill" cluster via [`slurm/submit_tournament.slurm`](file:///home/targed/Documents/Git/Alphable/slurm/submit_tournament.slurm)):**
     ```bash
     python -u cli.py tournament \
         --model hybrid-pimc \
         --opponent magpie-tuned \
         --games 10000 \
         --duplicate \
         --parallel \
         --workers 24 \
         --resume \
         --tag 10k-hpc \
         --lexicon CSW24
     ```
   - **Run ID / Telemetry:** `run_20261115_203000` ([`data/tournaments/run_20261115_203000_Hybrid-PIMC_vs_MAGPIE-Tuned_10000g_dup.json`](file:///home/targed/Documents/Git/Alphable/data/tournaments/run_20261115_203000_Hybrid-PIMC_vs_MAGPIE-Tuned_10000g_dup.json))
   - **Result:** 4,999 duplicate pairs (9,998 games; pair 4875 missing from SLURM recovery), $2,652\text{W} - 2,322\text{L} - 25\text{D}$ (**53.30% pair match win rate**), $4,997\text{W} - 4,961\text{L} - 40\text{D}$ (**50.18% game-level win rate**), **+4.15 pts/game** ($+41,474$ total net points, $\sigma_{\mathrm{game}} = 52.83$, $\sigma_{\mathrm{pair}} = 105.66$, $\mathrm{SE}_{\mathrm{game}} = 0.747$, $t = 5.5517$, $p = 2.83 \times 10^{-8}$).
   - **Takeaway & Scope:** Game A ($+20.48$ pts) and Game B ($-12.18$ pts) decompose additively into $+4.15$ pts/game average margin $\pm 16.33$ pts/game first-mover seat bias. Because this run used the `start_seed=1000, seed_stride=31` stream (overlapping Nov 12–14 dev runs on pairs 1–500 and 1–778) and paired `8x35` + re-ranking against `6x30` `magpie-tuned`, five disjoint 5,000-pair cluster jobs (`START_SEED` `200000`–`400000`) were executed via [`slurm/submit_ablation_suite.sh`](file:///home/targed/Documents/Git/Alphable/slurm/submit_ablation_suite.sh):
     - `heldout-matched` (`hybrid-pimc` vs `magpie-matched` $8\times 35$): **51.19%** pair WR ($49.63\%$ game WR), **+1.63 ± 1.38 pts/game** ($t=2.32, p=0.0204$).
     - `ablation-neural` (`hybrid-pimc` vs `value_weight=0.0`): **50.16%** pair WR ($50.30\%$ game WR), **+0.36 ± 1.38 pts/game** ($t=0.50, p=0.6146$; null).
     - `ablation-wp-vol` (`hybrid-pimc` no WP/vol vs `magpie-matched`): **49.61%** pair WR ($48.44\%$ game WR), **-0.30 ± 1.37 pts/game** ($t=-0.44, p=0.6630$; null).
     - `ablation-belief` (`latest` vs `use_belief_tracker=false`): **50.48%** pair WR ($50.13\%$ game WR), **+0.04 ± 1.60 pts/game** ($t=0.05, p=0.9602$; null).

---

## 2. Master Command Catalog

All commands run from the repository root:

### A. Model Catalog & Inspection
```bash
# View registered checkpoints, presets, search parameters, and benchmark records:
python cli.py models
```

### B. Head-to-Head Tournament Series vs Baselines
```bash
# 1. Hybrid PIMC vs Simulation-Enabled MAGPIE (40 games, duplicate):
python cli.py tournament --model hybrid-pimc --opponent magpie-tuned --games 40 --duplicate

# 2. 1,000-game duplicate tournament vs 1-Ply Base MAGPIE (KLV static baseline):
python cli.py tournament --model latest --opponent magpie --games 1000 --duplicate

# 3. 1,000 games with the 5-Frontiers preset:
python cli.py tournament --model 5-frontiers --opponent magpie --games 1000 --duplicate

# 4. 2-Ply BAMS with -pat CSW24 enabled vs Tuned MAGPIE:
python cli.py tournament --model v4-pat --opponent magpie-tuned --games 40 --duplicate

# 5. RL self-play fine-tuned model vs Base MAGPIE:
python cli.py tournament --model rl-gen1 --opponent magpie --games 100 --duplicate

# 6. vs Alphable V3 Macondo ResNet (63 dims):
python cli.py tournament --model latest --opponent v3-resnet --games 100 --duplicate

# 7. vs Alphable V3 SmolLM2-135M Transformer candidate ranker:
python cli.py tournament --model latest --opponent v3-transformer --games 10

# 8. vs Score-Greedy baseline:
python cli.py tournament --model latest --opponent greedy --games 20
```

### C. Direct Model-vs-Model Comparisons
```bash
# Latest (BAMS, no -pat) vs v4-pat (BAMS + -pat):
python cli.py tournament --model latest --opponent v4-pat --games 40 --duplicate

# Latest Champion vs 5-Frontiers:
python cli.py tournament --model latest --opponent 5-frontiers --games 50

# Latest Champion vs V4 1-Ply Baseline:
python cli.py tournament --model latest --opponent v4-baseline --games 50

# RL Gen-1 Policy vs 5-Frontiers:
python cli.py tournament --model rl-gen1 --opponent 5-frontiers --games 50
```

### D. Parallel & Resumable Duplicate Tournaments
```bash
# Parallel duplicate run across 16 CPU workers with checkpoint resumption:
python cli.py tournament --model hybrid-pimc --opponent magpie-tuned --games 1000 --duplicate --parallel --workers 16 --resume --tag "local-1k"
```

### E. Neural Network Value Ablation
Measures score contribution of the ResNet-18 + Cross-Attention Value Network (Neural ON vs Neural OFF on identical seeds):
```bash
python cli.py ablation --model latest --games 20
```

### F. Interactive Play & Positional Analysis
```bash
# Play interactively against Alphable in your terminal:
python cli.py play --model latest

# Analyze opening rack on an empty board:
python cli.py analyze --model latest --rack "AQRTUYZ"

# Analyze a mid-game rack with an existing board word hook:
python cli.py analyze --model latest --rack "TRAINER" --board-word "QUIZ" --board-coord "8D"

# Compare position analysis under different presets:
python cli.py analyze --model hybrid-pimc --rack "RETINAS"
python cli.py analyze --model rl-gen1 --rack "RETINAS"
```

### G. Test Suite Verification
```bash
# Run full unit, integration, and visualizer test suite:
./venv/bin/pytest tests/ visualizer/tests/ -q
```

### H. Tournament History & Delta Comparison
```bash
# View saved tournament runs:
python cli.py history

# Inspect a specific benchmark run (scores, error bars, t-test, duration):
python cli.py history --show run_20261115_203000

# Compare two tournament benchmarks side by side:
python cli.py history --compare run_20261016_155029 run_20261115_203000

# Tag a tournament run for identification:
python cli.py tournament --opponent magpie --games 100 --tag "depth-scaling"
```

---

## 3. Tournament Results History

| **Series Description** | Total Games | Record | Win Rate | Alphable Mean | Opp Mean | Net Spread |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`phase-10k` (`latest` vs `magpie`, fresh seeds)** | 10,000 (5,000 pairs) | 2,708W - 2,188L - 104D | **55.20%** (52.67% game) | 463.0 pts | 457.1 pts | **+5.95 pts** |
| **`heldout-matched` (`hybrid-pimc` vs `magpie-matched` 8x35)** | 10,000 (5,000 pairs) | 2,531W - 2,412L - 57D | **51.19%** (49.63% game) | 413.3 pts | 411.7 pts | **+1.63 pts** |
| **`ablation-neural` (`hybrid-pimc` vs `value_weight=0`)** | 10,000 (5,000 pairs) | 2,441W - 2,425L - 134D | 50.16% (50.30% game) | 412.1 pts | 411.8 pts | +0.36 pts ($p=0.615$) |
| **`ablation-wp-vol` (no WP/vol vs `magpie-matched`)** | 10,000 (5,000 pairs) | 2,459W - 2,498L - 43D | 49.61% (48.44% game) | 412.5 pts | 412.8 pts | -0.30 pts ($p=0.663$) |
| **`ablation-belief` (`latest` vs `use_belief_tracker=false`)** | 10,000 (5,000 pairs) | 2,427W - 2,379L - 194D | 50.48% (50.13% game) | 457.8 pts | 457.8 pts | +0.04 pts ($p=0.960$) |
| **Hybrid PIMC vs Tuned MAGPIE (`6x30`, The Mill HPC)** | 9,998 (4,999 pairs) | 2,652W - 2,322L - 25D | **53.30%** (50.18% game) | 417.38 pts | 413.23 pts | **+4.15 pts** |
| **Latest (2-Ply BAMS) vs Base MAGPIE (Duplicate)** | 10,000 (5,000 pairs) | 2,746W - 2,183L - 71D | **55.63%** | 460.9 pts | 453.8 pts | **+7.06 pts** |
| **Latest (Scaled 2-Ply + Volatility) vs Base MAGPIE** | 3,000 (1,500 pairs) | 806W - 664L - 30D | 54.7% | 460.5 pts | 453.5 pts | +7.1 pts |
| **5-Frontiers vs Base MAGPIE** | 1,000 | 540W - 456L - 4D | 54.2% | 458.1 pts | 448.3 pts | +9.8 pts |
| **Calibrated V4 vs Base MAGPIE** | 1,000 | 520W - 475L - 5D | 52.2% | 454.4 pts | 450.1 pts | +4.3 pts |
| **Baseline V4 vs Base MAGPIE** | 1,000 | 518W - 476L - 6D | 52.1% | 453.9 pts | 453.7 pts | +0.2 pts |
| **BAMS vs Alphable V3 (Macondo ResNet)** | 100 | 65W - 34L - 1D | 65.5% | 457.4 pts | 442.4 pts | +15.0 pts |
| **BAMS vs Alphable V3 (SmolLM2 Trans)** | 5 | 5W - 0L - 0D | 100.0% | 529.3 pts | 229.3 pts | +300.0 pts |
| **BAMS vs Score-Greedy** | 10 | 10W - 0L - 0D | 100.0% | 492.6 pts | 312.4 pts | +180.2 pts |

---

## 4. Core BAMS Search Architecture

```mermaid
graph TD
    subgraph Inputs
        GS["GameState (Board, Rack, Unseen, Scores)"]
    end

    subgraph Dynamic Candidate Generation
        DYN["get_dynamic_search_params()"]
        MAG_GEN["MAGPIE Fast Move Generator"]
        GS --> DYN & MAG_GEN
        DYN & MAG_GEN --> BEAM["Candidate Beam K=15..25 (Deficit 3.5..7.5)"]
    end

    subgraph Decision Branch
        CHK{"Unseen <= 7 & Bag == 0?"}
        BEAM --> CHK
        
        CHK -- YES --> SOLVER["MAGPIE Native Alpha-Beta Solver<br>(Depth 6-10 Exact Minimax)"]
        CHK -- NO --> MC["BAMS Bayesian Rollout<br>(N=24 CRN Samples, Optional 2-Ply)"]
    end

    subgraph BAMS Evaluation
        MC --> REL_THREAT["Zero-Centered Relative Threat<br>(mean_opp - baseline_opp)"]
        MC --> REL_VAL["Relative Positional Value<br>(mean_val - baseline_val)"]
        REL_THREAT & REL_VAL --> SCORING["Calibrated BAMS Score Formula"]
    end

    SOLVER --> BEST_MOVE["Selected Optimal Move"]
    SCORING --> BEST_MOVE
```

### Zero-Centered Relative Threat & Net Spread
- **Implementation**: [`alphable/search/bams.py`](file:///home/targed/Documents/Git/Alphable/alphable/search/bams.py)
- Subtracting raw opponent scores penalized high-scoring plays on open boards too heavily. Centering against a baseline opponent reply isolates moves that create extra counterplay risk:
  $$\text{relative\_threat} = \mathbb{E}[\text{OppReply}(c)] - \text{baseline\_opp\_score}$$
  $$\text{relative\_value} = \mathbb{E}[V_{\text{ResNet}}(S')] - \text{baseline\_value}$$
  $$\text{BAMS\_Score}(c) = (w_{\text{eq}} \cdot c.\text{equity}) - (w_{\text{opp}} \cdot \text{relative\_threat}) + (w_{\text{val}} \cdot \text{relative\_value})$$

### Dynamic Game-State Adaptive Deficit & Beam
- Trailing by $\ge 25$ pts: Expands beam to $K=20..25$ and deficit to $7.5$ pts to search for comeback plays.
- Leading by $\ge 35$ pts: Tightens beam to $K=8..10$ and deficit to $3.0$ pts to keep volatility low.
- Early game ($\ge 50$ bag tiles): Beam $K=16$, deficit $6.0$ pts.

### Native Alpha-Beta Exact Endgame Solver
- Calls MAGPIE's native C endgame solver when the bag is empty and unseen tiles are small, resolving depth 6–10 game trees in under 35 ms.
