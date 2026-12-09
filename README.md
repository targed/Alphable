# Alphable: Belief-Augmented Scrabble AI

[![CI Tests](https://img.shields.io/badge/tests-218%20passed-brightgreen.svg)](tests/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python: 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Paper PDF](https://img.shields.io/badge/paper-PDF%20Preprint-b31b1b.svg)](paper/alphable_v4.pdf)
[![Reproduce Benchmarks](https://img.shields.io/badge/benchmarks-telemetry%20verified-purple.svg)](scripts/reproduce_benchmarks.sh)

**Alphable** is an open-source Scrabble AI that combines C GADDAG move generation ([MAGPIE](https://github.com/jvc56/MAGPIE)) with a ResNet-18 cross-attention value network, Bayesian negative-evidence opponent rack tracking, and **Belief-Augmented Monte Carlo Search (BAMS)**.

We evaluated Alphable across seven large-scale paired duplicate tournaments (69,998 CSW24 games total):
1. **Standalone 2-Ply BAMS (`latest`) vs. 1-Ply Static KLV Base MAGPIE (`magpie`)**: **55.63% pair match win rate** ($2,746\text{W} - 2,183\text{L} - 71\text{D}$, $5,000$ pairs / $10,000$ games), **+7.06 ± 1.58 pts/game** ($t = 8.749$, $p = 2.90 \times 10^{-18}$). On a disjoint 5,000-pair phase-instrumented run (`phase-10k`), `latest` won **55.20%** (**+5.95 ± 1.59 pts/game**, $p = 2.60 \times 10^{-13}$), with **+4.45 pts/game (75%)** coming from zero-bag exact alpha-beta endgame solving rather than midgame search (+1.33, $p = 0.0537$) or pre-endgame heuristics (-0.33, $p = 0.518$).
2. **Hybrid PIMC (`hybrid-pimc`, $8\times 35$ + re-ranking) vs. Simulation-Enabled MAGPIE**: Against $6 \times 30$ `magpie-tuned` along the `start_seed=1000, seed_stride=31` stream ($4,999$ pairs / $9,998$ games), Hybrid PIMC scored **53.30% pair win rate** ($50.18\%$ game win rate) and **+4.15 ± 1.46 pts/game** ($p = 2.83 \times 10^{-8}$). When rollout budgets are equalized to $8 \times 35$ (`magpie-matched`) on $5,000$ disjoint held-out pairs (`heldout-matched`), the spread shrinks by $61\%$ to **+1.63 ± 1.38 pts/game** (**51.19%** pair win rate, **49.63%** game win rate, $p = 0.0204$).
3. **Component Ablations (5,000 pairs / 10,000 games each on disjoint seeds)**: Disabling the ResNet-18 value network inside Hybrid PIMC (`ablation-neural`, `value_weight=0.0`) gave **+0.36 ± 1.38 pts/game** ($50.16\%$ pair win rate, $p = 0.615$). Disabling Bayesian rack tracking in 2-ply BAMS (`ablation-belief`) gave **+0.04 ± 1.60 pts/game** ($50.48\%$ pair win rate, $p = 0.960$). Disabling win-probability and volatility re-ranking while keeping neural value active dropped Hybrid PIMC to **-0.30 ± 1.37 pts/game** vs `magpie-matched` ($p = 0.663$). See Section 8 of the paper for the code-level root-cause diagnosis (`apply_move` perspective swap and before-move distillation targets).

> **Research Paper**: [Alphable: Belief-Augmented Monte Carlo Search and Cross-Attention Valuation in Imperfect-Information Scrabble](paper/alphable_v4.pdf) (28 pages, PDF)

---

## Where to Start

- **New to the repo?** Run `./install.sh` and follow [docs/tutorials/GETTING_STARTED.md](docs/tutorials/GETTING_STARTED.md).
- **Want to play or analyze positions?** Use `python cli.py play` or `python cli.py analyze`, or launch `./start_visualizer.sh`. See [docs/how_to/USER_GUIDE.md](docs/how_to/USER_GUIDE.md).
- **Confused by model names (`latest` vs `v4-pat` vs `hybrid-pimc`)?** See the [Model Presets](#model-presets-at-a-glance) table below or [docs/reference/MODELS_AND_RESOURCES.md](docs/reference/MODELS_AND_RESOURCES.md).
- **Want to see what was evaluated and reproduce the benchmarks?** See [Evaluations & Benchmark Story](#evaluations--benchmark-story) and [docs/reference/TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md](docs/reference/TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md).
- **Full documentation index (Diátaxis):** [docs/README.md](docs/README.md).

---

## Model Presets at a Glance

| Preset (`--model`) | What It Does | `-pat CSW24` | Search Engine | Primary Use |
| :--- | :--- | :---: | :--- | :--- |
| `latest` | Calibrated 2-ply BAMS + volatility control ($w=0.4$) | Off | Python 2-ply BAMS + Value Net | Default BAMS agent; beat `magpie` in Benchmark 1 |
| `v4-pat` | Same 2-ply BAMS config as `latest`, with MAGPIE's Positional Adjustment Term enabled | On | Python 2-ply BAMS + Value Net | Testing `-pat` transfer into BAMS candidate generation (+2.05 pts over `latest`) |
| `hybrid-pimc` | Native C PIMC rollouts (`8` cands $\times$ `35` iters, ~98k nps) + win-prob (`w=8.0`), Cross-Attention Value Net (`w=3.0`), and volatility (`w=0.4`) re-ranking | On | C PIMC + Re-Ranking + Exact Endgame | Primary hybrid engine; evaluated in Benchmark 2 |
| `magpie` | Base MAGPIE 1-ply static KLV leave equity | Off | 1-ply static C lookup | Classical baseline in Benchmark 1 |
| `magpie-tuned` | Simulation-Enabled MAGPIE (`6` cands $\times$ `30` iters C PIMC + exact alpha-beta endgame) | On | Native C PIMC + Exact Endgame | Classical simulation baseline in Benchmark 2 |
| `magpie-matched` | Compute-Matched Simulation MAGPIE (`8` cands $\times$ `35` iters C PIMC + exact alpha-beta endgame) | On | Native C PIMC + Exact Endgame | Compute-matched baseline evaluated in `heldout-matched` (`+1.63` pts) and `ablation-wp-vol` (`-0.30` pts) |

For the full list of presets (`5-frontiers`, `rl-gen1`, `scaled`, `v4-baseline`, `magpie-pat`, `v3-resnet`, `greedy`), run `python cli.py models` or read [docs/reference/MODELS_AND_RESOURCES.md](docs/reference/MODELS_AND_RESOURCES.md).

---

## Evaluations & Benchmark Story

1. **Benchmark 1 & `phase-10k` (`latest` vs `magpie`, 10,000 games each)**:
   Standalone 2-ply BAMS (`latest`) beat 1-ply static MAGPIE by **+7.06 pts/game** ($p = 2.90 \times 10^{-18}$) on the original run and by **+5.95 pts/game** ($p = 2.60 \times 10^{-13}$) on the disjoint `phase-10k` sweep. Contrary to the underpowered 40-pair exploratory probe (`run_20261109_171805`, $p = 0.1522$), full phase instrumentation on 5,000 pairs shows `+0.50` in Opening, `+1.33` in Midgame, `-0.33` in Pre-Endgame, and **+4.45 pts/game (75% of the win)** in zero-bag Endgames via exact alpha-beta solving.
   - Commands: `python cli.py tournament --model latest --opponent magpie --games 10000 --duplicate [--start-seed 400000 --tag phase-10k]`
   - Telemetry: [`data/tournaments/run_20261016_155029_V4-Champion_vs_Base-MAGPIE_10000g_dup.json`](data/tournaments/run_20261016_155029_V4-Champion_vs_Base-MAGPIE_10000g_dup.json), [`data/tournaments/run_20261208_101343_V4-Champion_vs_Base-MAGPIE_10000g_dup_phase-10k.json`](data/tournaments/run_20261208_101343_V4-Champion_vs_Base-MAGPIE_10000g_dup_phase-10k.json)

2. **Parameter Ceiling Audit (`latest` vs `magpie-tuned`)**:
   When we enabled MAGPIE's native C PIMC rollouts (`6` cands $\times$ `30` iters), `-pat CSW24`, and exact endgame solver (`magpie-tuned`), `magpie-tuned` beat `magpie` by $+63.02$ pts ($t = 4.54$) and beat standalone 2-ply BAMS (`latest`) by **46.48 pts/game** (20% win rate across 20 duplicate pairs, $t = -3.72$, 95% CI $[-72.65, -20.30]$). Python 2-ply lookahead lagged native C rollout depth.

3. **Benchmark 2 (`hybrid-pimc` 8x35 vs `magpie-tuned` 6x30, 9,998 games) & Held-Out Ablations (50,000 games)**:
   `hybrid-pimc` pairs MAGPIE's native C PIMC rollouts (`8` cands $\times$ `35` iters) and exact endgame solver with win-probability (`w=8.0`), ResNet-18 Cross-Attention Value Net (`w=3.0`), and volatility (`w=0.4`) re-ranking. Against `magpie-tuned` (`6` cands $\times$ `30` iters) on the `start_seed=1000, seed_stride=31` stream (`4,999` pairs), `hybrid-pimc` scored **53.30% pair win rate** ($50.18\%$ game win rate) and **+4.15 pts/game** ($p = 2.83 \times 10^{-8}$). However, across the completed 50,000-game disjoint-seed cluster suite ([`slurm/submit_ablation_suite.sh`](slurm/submit_ablation_suite.sh)), compute-matching to `magpie-matched` (`8x35`, `heldout-matched`) drops the spread by $61\%$ to **+1.63 pts/game** ($51.19\%$ pair WR, $49.63\%$ game WR, $p = 0.0204$), and ablating neural value (`+0.36`, $p = 0.615$) or belief tracking (`+0.04`, $p = 0.960$) yields null results while removing win-prob and volatility drops `hybrid-pimc` to **-0.30 pts/game** ($p = 0.663$).
   - Command: `bash slurm/submit_ablation_suite.sh`
   - Telemetry: `data/tournaments/run_2026120*.json` (`phase-10k`, `heldout-matched`, `ablation-neural`, `ablation-wp-vol`, `ablation-belief`)

---

## Key Algorithmic Components

- **Cross-Attention Value Network**: A 32-channel spatial board tensor processed by a ResNet-18 backbone and 8-head cross-attention fusing the pooled 512-dimensional board embedding with a 64-dimensional rack and game-state encoder, distilled with Huber loss ($\delta = 0.1$) from 25,409 Macondo-annotated Woogles.io positions.
- **Belief-Augmented Monte Carlo Search (BAMS)**: Asymmetric 2-ply nested lookahead over belief-weighted opponent rack samples, avoiding the strategy fusion issue in standard PIMC.
- **Hybrid PIMC & Volatility Control**: Combines native C PIMC rollouts (~98,000 nodes/s) with neural value re-ranking and score-dependent volatility margin control.
- **Bayesian Negative-Evidence Tracking**: Updates posterior opponent tile beliefs from observed plays. If an opponent passes up an open 60-point bingo lane, the tracker lowers the posterior probability of power tiles ($?$, S).
- **Late-Game Solvers**: Pre-endgame bag parity tracking paired with a native alpha-beta minimax endgame solver (depth 6 to 10) once the bag is empty.

---

## Quickstart

### Prerequisites
- **OS**: Linux (x86_64, aarch64) or macOS (Apple Silicon or Intel)
- **Python**: 3.10, 3.11, or 3.12
- **Build Tools**: GCC or Clang, `make`, `git`
- **TeX Live** (Optional): `pdflatex` and `bibtex` to compile the research paper

### 1. Automated Installation
```bash
./install.sh
```
This sets up `venv`, installs Python dependencies (`torch`, `scipy`, `pandas`, `pyarrow`, `tqdm`, `pytest`), clones [MAGPIE](https://github.com/jvc56/MAGPIE) at pinned commit `537c90c9` into gitignored `vendor/magpie` if absent, applies cluster compatibility patches, compiles `vendor/magpie/bin/libmagpie.so` (or `.dylib`, failing loudly if the build fails), checks `alphable/models/checkpoints/v4_value_net_best.pt`, and runs a smoke test.

### 2. Verify Test Suite
```bash
./venv/bin/pytest tests/ visualizer/tests/ -q
```
Expected: `218 passed, 3 skipped` (if running in a CPU-only or sandboxed environment without Triton cache access, prefix with `CUDA_VISIBLE_DEVICES=""`). See [docs/how_to/TESTING_AND_VERIFICATION_GUIDE.md](docs/how_to/TESTING_AND_VERIFICATION_GUIDE.md) for details.

### 3. Verify Published Research Benchmarks
Recompute the paper tables from the saved tournament telemetry:
```bash
./scripts/reproduce_benchmarks.sh --verify
```

### 4. Build Research Paper
```bash
./scripts/build_paper.sh
# Outputs: paper/alphable_v4.pdf
```

---

## Interactive Studio & CLI Tools

### Visualizer Studio
```bash
./start_visualizer.sh
# Serves interactive studio at http://localhost:5000
```

### Command-Line Interface (`cli.py`)
```bash
# Play interactively against Alphable in the terminal
python cli.py play --model latest

# Analyze candidate plays on an opening rack
python cli.py analyze --model latest --rack "AQRTUYZ"

# Analyze a midgame rack with an existing board word
python cli.py analyze --model latest --rack "TRAINER" --board-word "QUIZ" --board-coord "8D"

# Run a 100-game duplicate tournament against 1-ply Base MAGPIE
python cli.py tournament --model latest --opponent magpie --games 100 --duplicate

# Run a duplicate tournament against Simulation-Enabled MAGPIE
python cli.py tournament --model hybrid-pimc --opponent magpie-tuned --games 40 --duplicate

# Inspect saved tournament runs
python cli.py history
```

---

## System Architecture

```mermaid
graph TD
    A["Board State & Player Rack"] --> B["MAGPIE Engine (Native C GADDAG)"]
    B -->|"0.7ms Move Gen"| C["Candidate Move Beam (Top K=15)"]
    A --> D["Bayesian Opponent Rack Tracker"]
    D -->|"Negative-Evidence Posterior"| E["Opponent Rack Belief Distribution"]
    C & E --> F["2-Ply Nested Counterplay Lookahead"]
    F -->|"Simulated Board After-States"| G["32-Channel Spatial Board Tensor"]
    A --> H["64-Dim Rack & State Feature Vector"]
    G & H --> I["ResNet-18 Cross-Attention Value Net"]
    I --> J["Context-Aware Positional Equity"]
    J --> K["Volatility Margin Controller"]
    K --> L["BAMS Strategic Move Selection"]
```

---

## Empirical Benchmarks

### Benchmark 1: 10,000-Game Duplicate (`latest` vs. `magpie`)

| Metric | Empirical Value | Statistical Confidence |
| :--- | :---: | :---: |
| Total Games | 10,000 | 5,000 paired duplicate matches |
| Pair Record | 2,746 W – 2,183 L – 71 D | 55.63% match win rate |
| Two-Proportion Z-Test | $Z = 7.9620$ | $p = 1.693 \times 10^{-15}$ |
| Wilson 95% Score CI | $[54.25\%, 57.00\%]$ | Exceeds $50.0\%$ null boundary |
| Net Point Spread | **+7.0630 pts/game** | $\sigma_{\mathrm{game}} = 57.08\text{ pts}$, $\sigma_{\mathrm{pair}} = 114.17\text{ pts}$, $\mathrm{SE}_{\mathrm{game}} = 0.8073\text{ pts}$ |
| Paired Student's $t$-Test | $t = 8.7489$ | **$p = 2.900 \times 10^{-18}$** |
| Spread 95% CI | $[+5.480, +8.646]\text{ pts}$ | Positive margin |

### Benchmark 2: Cluster Duplicate (`hybrid-pimc` 8x35 vs. `magpie-tuned` 6x30)

| Metric | Empirical Value | Statistical Confidence |
| :--- | :---: | :---: |
| Total Games | 9,998 (pair 4875 missing) | 4,999 paired duplicate matches on The Mill (`start_seed=1000, stride=31`) |
| Pair Record | 2,652 W – 2,322 L – 25 D | 53.30% pair match win rate |
| Game-Level Record | 4,997 W – 4,961 L – 40 D | 50.18% game-level win rate (near 50%) |
| Net Point Spread | **+4.15 pts/game** | $+41,474$ total net points ($\pm 16.33$ pts/game seat bias) |
| Paired Student's $t$-Test | $t = 5.5517$ | **$p = 2.83 \times 10^{-8}$** |
| Spread 95% CI | $[+2.68, +5.61]\text{ pts}$ | $\sigma_{\mathrm{game}} = 52.83\text{ pts}$, $\sigma_{\mathrm{pair}} = 105.66\text{ pts}$, $\mathrm{SE}_{\mathrm{game}} = 0.747\text{ pts}$ |

> **Reproducibility, Salvage & Seed Determinism Notes (Benchmark 2):**
> - **Shipped SLURM Logs & Salvage:** All three primary 24-core Benchmark 2 SLURM output logs (`slurm/logs/Mill-2747300.out`, `slurm/logs/Mill-2748707.out`, `slurm/logs/Mill-2750570.out`) are tracked in-repo (distinct from the early failed 32-core bootstrap `slurm/Mill-2744270.out` that failed missing `requirements.txt`). When job `2747300` was interrupted, `scripts/salvage_mill_run.py` reconstructed checkpoint records from `Mill-2747300.out`, which leaves `phase_spreads: {}` on those salvaged rows.
> - **Partial Seed Determinism:** Passing `--start-seed` / `--seed` (`ScrabbleBag(seed)`) fixes the Python tile bag permutation identically across runs, whereas MAGPIE's internal C `simulate` PRNG is unseeded across independent invocations—so exact PIMC/Hybrid move choices and scores vary for identical bag seeds.

### Game-Phase Decomposition ($N = 5,000$ Pairs / $10,000$ Games, `phase-10k`, `run_20261208_101343`)

| Game Phase | Criteria | Net Spread / Game | Paired $t$ / $p$ | Observed Mechanism |
| :--- | :--- | :---: | :---: | :--- |
| Opening | Turns 1–5 | $+0.50\text{ pts}$ ($\pm 0.43$) | $t=+2.31,\ p=0.0211$ | Small opening lead |
| Midgame | Turn $>5$, Bag $>14$ | $+1.33\text{ pts}$ ($\pm 1.35$) | $t=+1.93,\ p=0.0537$ | Borderline lookahead difference |
| Pre-Endgame | Bag $1 \le \|b\| \le 14$ | $-0.33\text{ pts}$ ($\pm 1.01$) | $t=-0.65,\ p=0.518$ | Null pre-endgame heuristic effect |
| Endgame | Bag $\|b\| = 0$ | **+4.45 pts** ($\pm 0.89$) | $t=+9.77,\ p=2.31\times 10^{-22}$ | Exact alpha-beta solver vs.\ 1-ply static (75% of edge) |
| **Total All Phases** | All turns | **+5.95 pts** ($\pm 1.59$) | $t=+7.33,\ p=2.60\times 10^{-13}$ | Replaces inconclusive 40-pair exploratory probe |

### Disjoint-Seed Held-Out & Component Ablation Suite ($N = 5,000$ Pairs Each on The Mill)

| Run Tag | Matchup | Pair WR | Game WR | Net Spread / Game | Paired $t$ ($p$) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `phase-10k` | `latest` vs. `magpie` | 55.20% | 52.67% | **+5.95 ± 1.59** | $+7.33$ ($2.60\times 10^{-13}$) |
| `heldout-matched` | `hybrid-pimc` vs. `magpie-matched` ($8\times 35$) | 51.19% | 49.63% | **+1.63 ± 1.38** | $+2.32$ ($0.0204$) |
| `ablation-neural` | `hybrid-pimc` vs. self (`value_weight=0`) | 50.16% | 50.30% | **+0.36 ± 1.38** | $+0.50$ ($0.6146$) |
| `ablation-wp-vol` | `hybrid-pimc` (no WP/vol) vs. `magpie-matched` | 49.61% | 48.44% | **-0.30 ± 1.37** | $-0.44$ ($0.6630$) |
| `ablation-belief` | `latest` vs. self (`use_belief_tracker=false`) | 50.48% | 50.13% | **+0.04 ± 1.60** | $+0.05$ ($0.9602$) |

---

## Repository Structure

```
.
├── CITATION.cff                # Academic citation metadata file (YAML)
├── CONTRIBUTING.md             # Developer guidelines, testing, and PR process
├── LICENSE                     # GNU General Public License v3.0 (GPLv3)
├── README.md                   # Public repository documentation
├── cli.py                      # Root command-line interface entry point
├── install.sh                  # Automated environment setup and compilation script
├── pyproject.toml              # Build config and pytest specifications
├── requirements.txt            # Python dependencies
│
├── alphable/                   # Core Python package
│   ├── cli.py                  # CLI command implementation
│   ├── engine/                 # MAGPIE C bindings, board state, move representations
│   ├── models/                 # Neural value net, Bayesian belief net, checkpoints (.pt)
│   ├── platform/               # Tournament simulation loops, policy registry, Woogles.io bot
│   ├── search/                 # BAMS 2-ply search, volatility control, exact endgame solver
│   └── training/               # Distillation, dataset extraction, and RL pipelines
│
├── data/                       # Datasets, primary telemetry, and audit records
│   ├── audit/                  # Audit JSON logs (m2_statistical_rigor, m3_magpie_ceiling, etc.)
│   └── tournaments/            # Full 10,000-game duplicate run telemetry and history ledger
│
├── docs/                       # Documentation suite (Diátaxis)
│   ├── README.md               # Documentation index
│   ├── tutorials/              # Setup walkthrough (GETTING_STARTED.md)
│   ├── how_to/                 # Runbooks (USER_GUIDE.md, TESTING_AND_VERIFICATION_GUIDE.md)
│   ├── reference/              # Technical specs (ARCHITECTURE.md, MODELS_AND_RESOURCES.md, TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md)
│   ├── explanation/            # Background theory and statistical guides
│   └── reports/                # Milestone reports and audit archives
│
├── paper/                      # Research paper (LaTeX)
│   ├── alphable_v4.pdf         # Compiled research paper (28 pages, PDF)
│   ├── main.tex                # Master LaTeX driver
│   ├── references.bib          # BibTeX references
│   ├── sections/               # Modular paper sections
│   └── appendix/               # Mathematical proofs (CRN, duplicate cancellation)
│
├── scripts/                    # Reproduction and build automation
│   ├── build_paper.sh          # LaTeX PDF compiler
│   ├── reproduce_benchmarks.sh # Benchmark verification script
│   └── verify_historical_telemetry.py # Statistical verification engine
│
├── slurm/                      # HPC cluster scripts (Missouri S&T "The Mill")
│   ├── README.md               # Cluster submission guide
│   └── submit_tournament.slurm # SLURM parallel tournament job script
│
├── vendor/
│   └── magpie/                 # Native C MAGPIE engine (GADDAG, KLV2, KWG)
│
└── visualizer/                 # Alphable Visualizer Studio (React + Flask)
```

---

## Citation

If you use Alphable in your research or reference our benchmarks, please cite our paper:

```bibtex
@article{alphable2026,
  title   = {Alphable: Belief-Augmented Monte Carlo Search and Cross-Attention Valuation in Imperfect-Information Scrabble},
  author  = {{Luke Kaiser}},
  journal = {arXiv preprint},
  year    = {2026},
  url     = {https://github.com/targed/Alphable}
}
```

---

## License

Alphable is open-source software licensed under the **GNU General Public License v3.0 (GPLv3)**. See [LICENSE](LICENSE) for the full license text. The vendored C engine [MAGPIE](https://github.com/jvc56/MAGPIE) (cloned at pinned commit `537c90c9` into gitignored `/vendor/magpie` by `install.sh`) is likewise licensed under GPLv3 (`vendor/magpie/LICENSE.md`), ensuring license compatibility.
