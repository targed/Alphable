# Alphable Documentation Index

Alphable's documentation is organized using the [Diátaxis framework](https://diataxis.fr/) into four sections: Tutorials, How-To Guides, Reference, and Explanation. Historical milestone reports and audit records live in `reports/`.

## Start Here by Goal

| What You Want to Do | Go To |
| :--- | :--- |
| Install the repo and run a first match | [tutorials/GETTING_STARTED.md](tutorials/GETTING_STARTED.md) |
| Play a game, analyze a rack, or launch the web UI | [how_to/USER_GUIDE.md](how_to/USER_GUIDE.md) |
| Understand the difference between `latest`, `v4-pat`, `hybrid-pimc`, and `magpie-tuned` | [reference/MODELS_AND_RESOURCES.md](reference/MODELS_AND_RESOURCES.md) |
| See exact commands and results for the two 10,000-game evaluations | [reference/TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md](reference/TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md) |
| Run the test suite or verify saved telemetry | [how_to/TESTING_AND_VERIFICATION_GUIDE.md](how_to/TESTING_AND_VERIFICATION_GUIDE.md) |
| Submit a parallel tournament on a SLURM HPC cluster | [../slurm/README.md](../slurm/README.md) |

---

## 1. Tutorials (Learning-Oriented)

Step-by-step lessons for getting a working setup from scratch.

- **[tutorials/GETTING_STARTED.md](tutorials/GETTING_STARTED.md)**: Configuring the virtual environment, compiling the C MAGPIE shared library, verifying model weights, and running a smoke match.

---

## 2. How-To Guides (Task-Oriented)

Direct recipes for running commands, testing, and analyzing positions.

- **[how_to/USER_GUIDE.md](how_to/USER_GUIDE.md)**: Running CLI commands, analyzing single rack positions, inspecting word hooks, and playing interactively in the terminal.
- **[how_to/TESTING_AND_VERIFICATION_GUIDE.md](how_to/TESTING_AND_VERIFICATION_GUIDE.md)**: Running the test suite, executing paired duplicate tournaments, and verifying telemetry JSON files.

---

## 3. Reference (Information-Oriented)

Technical specifications, model presets, hyperparameters, and command syntax.

- **[reference/ARCHITECTURE.md](reference/ARCHITECTURE.md)**: Subsystems overview: C MAGPIE bindings, Bayesian belief tracking, ResNet-18 spatial cross-attention value network, and BAMS nested 2-ply search.
- **[reference/MODELS_AND_RESOURCES.md](reference/MODELS_AND_RESOURCES.md)**: Neural checkpoints, search presets (`latest`, `v4-pat`, `hybrid-pimc`, `5-frontiers`, `rl-gen1`, `scaled`, `v4-baseline`, `magpie`, `magpie-pat`, `magpie-tuned`), and lexicon files (CSW24, NWL23).
- **[reference/TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md](reference/TOURNAMENT_BENCHMARKS_AND_COMMAND_MANUAL.md)**: Full command catalog, details on both 10,000-game duplicate evaluations, and tournament history ledger usage.

---

## 4. Explanation (Understanding-Oriented)

Background theory, statistical methodology, and design trade-offs.

- **[explanation/AI_VS_MAGPIE_EXPLAINED.md](explanation/AI_VS_MAGPIE_EXPLAINED.md)**: Why classical 1-ply KLV heuristics differ from belief-augmented search and neural valuation.
- **[explanation/STATISTICAL_SIGNIFICANCE_AND_BENCHMARKING_GUIDE.md](explanation/STATISTICAL_SIGNIFICANCE_AND_BENCHMARKING_GUIDE.md)**: Paired duplicate testing, Common Random Numbers (CRN) variance reduction, two-proportion z-tests, and Wilson score intervals.
- **[explanation/ROADMAP_TO_58_PERCENT.md](explanation/ROADMAP_TO_58_PERCENT.md)**: Scaling analysis and algorithmic trade-offs for higher duplicate win rates.

---

## Project Context & Historical Reports

- **[PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)**: High-level problem overview, feature inventory, milestone definitions, and interface contracts.
- **[reports/BENCHMARK_10K_HYBRID_PIMC_VS_TUNED_MAGPIE.md](reports/BENCHMARK_10K_HYBRID_PIMC_VS_TUNED_MAGPIE.md)**: Detailed report on the 10,000-game Hybrid PIMC vs. Tuned MAGPIE cluster tournament.
- **[reports/ALPHABLE_V4_SCIENTIFIC_DEFENSE_AND_AUDIT_REPORT.md](reports/ALPHABLE_V4_SCIENTIFIC_DEFENSE_AND_AUDIT_REPORT.md)**: Audit report (TR-2026-ALPHABLE-V4-DEFENSE) covering the 10k BAMS vs. Base MAGPIE statistics, parameter ceiling audit, and bug fixes.
- **[reports/DIAGNOSIS_AND_STRATEGIC_IMPROVEMENTS.md](reports/DIAGNOSIS_AND_STRATEGIC_IMPROVEMENTS.md)**: Diagnostic notes on bottlenecks and algorithmic refinements.
- **[reports/MASTER_FRONTIERS_IMPLEMENTATION_PLAN.md](reports/MASTER_FRONTIERS_IMPLEMENTATION_PLAN.md)**: Implementation plan for the five core search and modeling frontiers.
- **[reports/RESEARCH_AND_BRAINSTORMING_BREAKTHROUGH.md](reports/RESEARCH_AND_BRAINSTORMING_BREAKTHROUGH.md)**: Research notes recorded during development.
- **Phase Results**: [Phase 0](reports/PHASE0_RESULTS.md), [Phase 1](reports/PHASE1_RESULTS.md), [Phase 2](reports/PHASE2_RESULTS.md), [Phase 3](reports/PHASE3_RESULTS.md), and [Phase 4](reports/PHASE4_RESULTS.md).

---

## Machine-Readable Telemetry

Audit logs and raw tournament JSON records live in `data/`:
- `data/audit/m2_statistical_rigor.json`: Statistical hypothesis test results and phase sensitivity metrics.
- `data/audit/m3_magpie_ceiling.json`: Base MAGPIE parameter ceiling benchmarks and transfer evaluations.
- `data/audit/m4_sota_comparative.json`: SOTA landscape comparison, Macondo distillation loss metrics, and latency logs.
- `data/tournaments/tournament_history.jsonl`: Append-only ledger of all recorded tournament runs.
