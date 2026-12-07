# Alphable: Championship-Caliber Scrabble AI

[![CI Tests](https://img.shields.io/badge/tests-208%20passed-brightgreen.svg)](tests/)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python: 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Paper PDF](https://img.shields.io/badge/paper-PDF%20Preprint-b31b1b.svg)](paper/alphable_v4.pdf)
[![Reproduce Benchmarks](https://img.shields.io/badge/benchmarks-10k%20verified-purple.svg)](scripts/reproduce_benchmarks.sh)

**Alphable** is an open-source Scrabble AI that combines C GADDAG move generation ([MAGPIE](https://github.com/jvc56/MAGPIE)) with a ResNet-18 cross-attention value network, Bayesian negative-evidence opponent rack tracking, and **Belief-Augmented Monte Carlo Search (BAMS)**.

We evaluated Alphable across two 10,000-game paired duplicate tournaments (zero tile luck, CSW24 lexicon):
1. **Standalone 2-Ply BAMS (`latest`) vs. 1-Ply Static KLV Base MAGPIE (`magpie`)**: **55.63% match win rate** ($2,746\text{W} - 2,183\text{L} - 71\text{D}$), **+7.06 ± 0.81 pts/game** ($t = 8.749$, $p = 2.90 \times 10^{-18}$).
2. **Hybrid PIMC (`hybrid-pimc`) vs. Maximally Tuned MAGPIE (`magpie-tuned`)**: **53.30% match win rate** ($2,652\text{W} - 2,322\text{L} - 25\text{D}$ across 4,999 pairs / 9,998 games on Missouri S&T's "The Mill" cluster), **+4.15 pts/game** ($t = 5.5517$, $p = 2.83 \times 10^{-8}$, 5.55$\sigma$).

> **Research Paper**: [Alphable: Belief-Augmented Monte Carlo Search and Cross-Attention Valuation in Imperfect-Information Scrabble](paper/alphable_v4.pdf) (23 pages, PDF)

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
| `hybrid-pimc` | Native C PIMC rollouts (~98k nps) re-ranked by the Cross-Attention Value Net + volatility control | On | C PIMC + Neural Re-Ranking + Exact Endgame | Strongest overall agent; beat `magpie-tuned` in Benchmark 2 |
| `magpie` | Base MAGPIE 1-ply static KLV leave equity | Off | 1-ply static C lookup | Classical baseline in Benchmark 1 |
| `magpie-tuned` | Maximally Tuned Base MAGPIE (C PIMC rollouts + exact alpha-beta endgame) | On | Native C PIMC + Exact Endgame | Strongest classical baseline in Benchmark 2 |

For the full list of presets (`5-frontiers`, `rl-gen1`, `scaled`, `v4-baseline`, `magpie-pat`, `v3-resnet`, `greedy`), run `python cli.py models` or read [docs/reference/MODELS_AND_RESOURCES.md](docs/reference/MODELS_AND_RESOURCES.md).

---

## Evaluations & Benchmark Story

1. **Benchmark 1 (`latest` vs `magpie`, 10,000 games)**:
   Standalone 2-ply BAMS (`latest`) beat 1-ply static MAGPIE by **+7.06 pts/game** ($p = 2.90 \times 10^{-18}$). Phase telemetry showed it gave up $-4.00$ pts in opening/midgame play and won it back with **+17.67 pts** in pre-endgame bag parity and exact endgame play.
   - Command: `python cli.py tournament --model latest --opponent magpie --games 10000 --duplicate`
   - Telemetry: [`data/tournaments/run_20261016_155029_V4-Champion_vs_Base-MAGPIE_10000g_dup.json`](data/tournaments/run_20261016_155029_V4-Champion_vs_Base-MAGPIE_10000g_dup.json)

2. **Parameter Ceiling Audit (`latest` vs `magpie-tuned`)**:
   When we enabled MAGPIE's native C PIMC rollouts, `-pat CSW24`, and exact endgame solver (`magpie-tuned`), `magpie-tuned` beat `magpie` by $+63.02$ pts ($t = 4.54$) and beat standalone 2-ply BAMS (`latest`) by **46.48 pts/game** (20% win rate across 20 duplicate pairs). Python 2-ply lookahead could not match native C rollout depth.

3. **Benchmark 2 (`hybrid-pimc` vs `magpie-tuned`, 10,000-game HPC run)**:
   To close that gap, `hybrid-pimc` runs MAGPIE's native C PIMC rollouts and exact endgame solver, then re-ranks candidates with Alphable's ResNet-18 Cross-Attention Value Net and volatility margin control. Both engines shared the same C simulation and endgame solver, isolating the neural network's contribution. Across 4,999 duplicate pairs (9,998 games) on The Mill cluster, `hybrid-pimc` won **53.30%** of matches and **+4.15 pts/game** ($t = 5.5517$, $p = 2.83 \times 10^{-8}$), driven by opening initiative (+20.48 pts in Game A) and second-seat defense (holding `magpie-tuned` to +12.18 pts in Game B).
   - Command: `python -u cli.py tournament --model hybrid-pimc --opponent magpie-tuned --games 10000 --duplicate --parallel --workers 24 --resume --tag 10k-hpc --lexicon CSW24`
   - Telemetry: [`data/tournaments/run_20261115_203000_Hybrid-PIMC_vs_MAGPIE-Tuned_10000g_dup.json`](data/tournaments/run_20261115_203000_Hybrid-PIMC_vs_MAGPIE-Tuned_10000g_dup.json)

---

## Key Algorithmic Components

- **Cross-Attention Value Network**: A 32-channel spatial board tensor processed by a ResNet-18 backbone and 8-head cross-attention fusing the pooled 512-dimensional board embedding with a 64-dimensional rack and game-state encoder, distilled with Huber loss ($\delta = 0.1$) from 25,409 Macondo-annotated Woogles.io positions.
- **Belief-Augmented Monte Carlo Search (BAMS)**: Asymmetric 2-ply nested lookahead over belief-weighted opponent rack samples, avoiding the strategy fusion issue in standard PIMC.
- **Hybrid PIMC & Volatility Control**: Combines native C PIMC rollouts (~98,000 rollouts/sec) with neural value re-ranking and score-dependent volatility margin control.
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
This sets up `venv`, installs Python dependencies (`torch`, `scipy`, `pandas`, `pyarrow`, `tqdm`, `pytest`), compiles `vendor/magpie/bin/libmagpie.so`, checks `alphable/models/checkpoints/v4_value_net_best.pt`, and runs a smoke test.

### 2. Verify Test Suite
```bash
./venv/bin/pytest tests/ visualizer/tests/ -q
```
Expected: `208 passed, 3 skipped` (if running in a CPU-only or sandboxed environment without Triton cache access, prefix with `CUDA_VISIBLE_DEVICES=""`). See [docs/how_to/TESTING_AND_VERIFICATION_GUIDE.md](docs/how_to/TESTING_AND_VERIFICATION_GUIDE.md) for details.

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

# Run a duplicate tournament against Maximally Tuned Base MAGPIE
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
| Net Point Spread | **+7.0630 pts/game** | $\mathrm{SE} = 0.8073\text{ pts}$ |
| Paired Student's $t$-Test | $t = 8.7489$ | **$p = 2.900 \times 10^{-18}$** |
| Spread 95% CI | $[+5.480, +8.646]\text{ pts}$ | Positive margin |

### Benchmark 2: 10,000-Game Supercomputer Duplicate (`hybrid-pimc` vs. `magpie-tuned`)

| Metric | Empirical Value | Statistical Confidence |
| :--- | :---: | :---: |
| Total Games | 9,998 (10k target) | 4,999 paired duplicate matches on The Mill |
| Pair Record | 2,652 W – 2,322 L – 25 D | 53.30% match win rate |
| Net Point Spread | **+4.15 pts/game** | $+41,474$ total net points |
| Paired Student's $t$-Test | $t = 5.5517$ | **$p = 2.83 \times 10^{-8}$** (5.55$\sigma$) |
| Spread 95% CI | $[+2.68, +5.61]\text{ pts}$ | $\mathrm{SE} = 0.747\text{ pts}$ |

### Game-Phase Point Differential Sensitivity (Benchmark 1)

| Game Phase | Criteria | Win Rate | Net Spread | Key Dynamics |
| :--- | :--- | :---: | :---: | :--- |
| Opening | Turns 1–5 | 38.75% | $-1.89\text{ pts}$ | Defensive center play, avoiding premature lane openings |
| Midgame | Turn $>5$, Bag $>14$ | 52.50% | $-2.11\text{ pts}$ | Volatility control, balancing board geometry with lead |
| Pre-Endgame | Bag $1 \le \|b\| \le 14$ | 60.00% | **+7.60 pts** | Bag parity tracking, power-tile sticking ($Q, Z, X$) |
| Endgame | Bag $\|b\| = 0$ | 63.75% | **+10.07 pts** | Exact complete-information alpha-beta minimax solver |
| Compound Late Game | Bag $14 \to 0$ | 61.88% | **+17.67 pts** | Combined pre-endgame and endgame gain |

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
│   ├── alphable_v4.pdf         # Compiled research paper (23 pages, PDF)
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

Alphable is open-source software licensed under the **GNU General Public License v3.0 (GPLv3)**. See [LICENSE](LICENSE) for the full license text.
