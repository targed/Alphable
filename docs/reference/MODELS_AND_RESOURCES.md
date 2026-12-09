# Alphable: Models, Checkpoints & Resource Catalog

This reference documents the trained model checkpoints, search presets, MAGPIE baselines, lexicons, and CLI commands in Alphable (defined in [`alphable/platform/policies.py`](file:///home/targed/Documents/Git/Alphable/alphable/platform/policies.py)).

---

## 1. Key Differences Between Presets (`latest` vs. `v4-pat` vs. `hybrid-pimc`)

Alphable separates neural weights from search policies. Several presets share the same `v4_value_net_best.pt` checkpoint while changing candidate generation or search depth:

- **`latest` vs. `v4-pat`**: Both use the exact same 2-ply BAMS configuration (`candidate_beam=15`, `num_samples=24`, `candidate_beam_2ply=8`, `samples_2ply=14`, `volatility_weight=0.4`, pre-endgame parity, and exact endgame solver). The only difference is candidate generation:
  - `latest` sets `engine.set_pat(None)` (pure KLV static candidate generation).
  - `v4-pat` sets `engine.set_pat(lexicon)` (enables MAGPIE's Positional Adjustment Term, `-pat CSW24`, during candidate generation, adding +2.05 pts in head-to-head play).
- **`hybrid-pimc`**: Instead of Python 2-ply BAMS lookahead, `hybrid-pimc` runs MAGPIE's native C PIMC rollouts (`sim_iterations=35`, `-pat CSW24`, ~98k rollouts/sec) and exact endgame solver, then re-ranks the top simulated candidates using the Cross-Attention Value Network and volatility control (`pimc_weight=1.0`, `win_prob_weight=8.0`, `value_weight=3.0`, `volatility_weight=0.4`).
- **`magpie` vs. `magpie-pat` vs. `magpie-tuned`**:
  - `magpie` (`static-magpie`): 1-ply static KLV leave equity top move (`-pat` off, no simulation, no endgame solver).
  - `magpie-pat`: 1-ply static KLV + `-pat CSW24` positional adjustment.
  - `magpie-tuned`: Simulation-Enabled MAGPIE combining `-pat CSW24`, native C PIMC rollouts (`sim_iterations=30`, `max_candidates=6`), and exact alpha-beta endgame solving.
  - `magpie-matched`: Compute-matched Simulation-Enabled MAGPIE (`sim_iterations=35`, `max_candidates=8`, `-pat CSW24`, exact endgame).

---

## 2. Neural Network Checkpoints (`alphable/models/checkpoints/`)

Weights are stored as PyTorch state dictionaries in `.pt` format.

```
alphable/models/checkpoints/
├── v4_value_net_best.pt               # Production value network (52.6 MB, ResNet-18 + Cross-Attention)
├── v4_value_net_rl_gen1.pt            # Reinforcement learning Gen-1 policy (52.9 MB, self-play fine-tuned)
├── v4_belief_net_best.pt              # Bayesian opponent belief model (366 KB, Dirichlet tile posterior)
└── v4_value_net_best_full_training.pt # Complete local training checkpoint with optimizer state (157.8 MB)
```

### Checkpoint Specifications

| Checkpoint File | Size | Architecture | State Vector | Training Setup | Status |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`v4_value_net_best.pt`](file:///home/targed/Documents/Git/Alphable/alphable/models/checkpoints/v4_value_net_best.pt) | 52.6 MB | ResNet-18 + Cross-Attention (32 channels, 512-dim embedding, 8 heads) | 64 dims | Supervised distillation (Huber loss $\delta = 0.1$) on 25,409 Macondo-annotated Woogles.io positions. Full optimizer state archived in `v4_value_net_best_full_training.pt`. | Production default for `latest`, `v4-pat`, `hybrid-pimc`, `5-frontiers`, and `scaled`. |
| [`v4_value_net_rl_gen1.pt`](file:///home/targed/Documents/Git/Alphable/alphable/models/checkpoints/v4_value_net_rl_gen1.pt) | 52.9 MB | ResNet-18 + Cross-Attention | 64 dims | Policy-gradient fine-tuning against anchored teacher weights ($D_{\text{KL}}$ penalty) to prevent policy collapse. | Selectable via `--model rl-gen1`. |
| [`v4_belief_net_best.pt`](file:///home/targed/Documents/Git/Alphable/alphable/models/checkpoints/v4_belief_net_best.pt) | 366 KB | Bayesian Dirichlet-Multinomial Estimator | 27 dims | Unseen tile pool tracking combined with negative-evidence updates from opponent plays. | Active belief tracker used in standalone BAMS searches (not active in `hybrid-pimc`). |

---

## 3. Search Presets Catalog

Checkpoints can be paired with any search preset using `--model <preset>` and `--model-path <path>`.

| Preset Key (Aliases) | Canonical Name | `-pat` | Search Method | Volatility ($w$) | Notes |
| :--- | :--- | :---: | :--- | :---: | :--- |
| **`latest`** (`champion`, `calibrated`, `oracle`) | Scaled 2-Ply + Volatility (Champion) | Off | 2-Ply BAMS ($K=15, N=24$; 2-ply $K=8, N=14$) | $w=0.4$ | Default BAMS preset; won Benchmark 1 vs `magpie` (+7.06 pts/game over 5,000 pairs / 10,000 games). |
| **`v4-pat`** (`champion-pat`, `latest-pat`) | Scaled 2-Ply + PAT Generator | On | 2-Ply BAMS ($K=15, N=24$; 2-ply $K=8, N=14$) | $w=0.4$ | Identical to `latest` except `-pat CSW24` is active during candidate generation. |
| **`hybrid-pimc`** (`pimc`, `hybrid`, `v4-hybrid`, `sota`) | Hybrid PIMC (Native Sim + Neural Re-Rank) | On | C PIMC (8 cands $\times$ 35 iters) + Win-Prob/Value Net Re-Ranking + Exact Endgame | $w=0.4$ | Primary hybrid preset; evaluated in Benchmark 2 vs `magpie-tuned` (+4.15 pts/game over 4,999 pairs / 9,998 games). |
| **`5-frontiers`** (`frontiers`, `frontier`) | 5-Frontiers Champion | Off | 2-Ply BAMS ($K=15, N=24$; 2-ply $K=6, N=12$) | Off | Earlier 1,000-game benchmark preset (54.2% WR, +9.8 pts vs `magpie`). |
| **`rl-gen1`** (`rl`, `self-play`) | RL Gen-1 Policy | Off | 2-Ply BAMS ($K=15, N=24$; 2-ply $K=8, N=14$) | $w=0.4$ | Uses `v4_value_net_rl_gen1.pt`. |
| **`scaled`** (`deep-scaled`, `deep`) | Deep Scaled 2-Ply | Off | 2-Ply BAMS ($K=20, N=32$; 2-ply $K=12, N=20$) | $w=0.4$ | Higher-depth analytical search profile. |
| **`v4-baseline`** (`baseline`) | 1-Ply Search Baseline | Off | 1-Ply BAMS ($K=10, N=16$) | Off | Reference 1-ply BAMS baseline (no 2-ply nesting or pre-endgame parity). |
| **`static-magpie`** (`magpie`) | Base MAGPIE (KLV Static) | Off | 1-Ply Static KLV | Off | Classical C baseline used in Benchmark 1. |
| **`magpie-pat`** (`pat-magpie`) | Base MAGPIE + PAT | On | 1-Ply Static KLV + `-pat` | Off | Positional-adjusted 1-ply C baseline. |
| **`magpie-tuned`** (`tuned-magpie`, `magpie-max`, `magpie-sim`) | Simulation-Enabled MAGPIE (6x30) | On | Native C PIMC (6 cands $\times$ 30 iters) + Exact Endgame | Off | Classical simulation baseline used in Benchmark 2. |
| **`magpie-matched`** | Compute-Matched Simulation-Enabled MAGPIE (8x35) | On | Native C PIMC (8 cands $\times$ 35 iters) + Exact Endgame | Off | Compute-matched baseline evaluated in `heldout-matched` (`+1.63` pts vs `hybrid-pimc`). |

---

## 4. Command Line Interface (`cli.py`)

All commands run from the repository root:

```bash
python cli.py --help
```

### View Registered Models (`python cli.py models`)
```bash
python cli.py models
```

### Run Head-to-Head Tournaments (`python cli.py tournament`)
```bash
# Benchmark 1 matchup (10,000-game duplicate vs 1-ply Base MAGPIE):
python cli.py tournament --model latest --opponent magpie --games 10000 --duplicate

# Benchmark 2 matchup (Hybrid PIMC vs Simulation-Enabled MAGPIE):
python cli.py tournament --model hybrid-pimc --opponent magpie-tuned --games 10000 --duplicate --parallel --workers 24

# Quick model-vs-model comparison:
python cli.py tournament --model latest --opponent v4-pat --games 40 --duplicate

# Against legacy Alphable V3 engines:
python cli.py tournament --opponent v3-resnet --games 100
python cli.py tournament --opponent v3-transformer --games 10

# Load custom weights:
python cli.py tournament --model-path alphable/models/checkpoints/my_custom_weights.pt --opponent magpie --games 20
```

### Positional Analysis (`python cli.py analyze`)
```bash
python cli.py analyze --model latest --rack "AQRTUYZ"
python cli.py analyze --model latest --rack "RETINAS" --board-word "QUIZ" --board-coord "8D"
python cli.py analyze --model hybrid-pimc --rack "RETINAS"
```

### Interactive Terminal Play (`python cli.py play`)
```bash
python cli.py play
python cli.py play --model hybrid-pimc
```
Type `hint` during your turn for move recommendations, or enter plays using standard Scrabble notation (for example, `8H CATS`).

---

## 5. Lexicons & Engine Binaries

- **CSW24 Lexicon**: [`resources/CSW24.txt`](file:///home/targed/Documents/Git/Alphable/resources/CSW24.txt) (Collins Scrabble Words 2024, international tournament standard).
- **NWL23 Lexicon**: [`resources/NWL23.txt`](file:///home/targed/Documents/Git/Alphable/resources/NWL23.txt) (NASPA Word List 2023, North American tournament standard).
- **MAGPIE C Shared Library**: [`vendor/magpie/bin/libmagpie.so`](file:///home/targed/Documents/Git/Alphable/vendor/magpie/bin/libmagpie.so) (compiled move generation, PIMC simulation, and endgame solver). Source code lives in [`vendor/magpie/`](file:///home/targed/Documents/Git/Alphable/vendor/magpie/).

---

## 6. Historical Benchmark Records

| Series Description | Total Games | Win Rate | Alphable Mean | Opp Mean | Net Spread |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Benchmark 1: `latest` (2-Ply BAMS) vs `magpie` (1-Ply Static)** | 10,000 (5,000 pairs) | **55.63%** | 460.9 pts | 453.8 pts | **+7.06 pts** |
| **Benchmark 2: `hybrid-pimc` vs `magpie-tuned` (The Mill HPC)** | 9,998 (4,999 pairs) | **53.30%** | 417.38 pts | 413.23 pts | **+4.15 pts** |
| **`latest` (Scaled 2-Ply + Volatility) vs `magpie` (Duplicate)** | 3,000 (1,500 pairs) | 54.7% | 460.5 pts | 453.5 pts | +7.1 pts |
| **`5-frontiers` vs `magpie` (Standard)** | 1,000 | 54.2% | 458.1 pts | 448.3 pts | +9.8 pts |
| **`v4-baseline` (1-Ply BAMS) vs `magpie` (Standard)** | 1,000 | 52.2% | 454.4 pts | 450.1 pts | +4.3 pts |
| **BAMS vs Alphable V3 (Macondo ResNet)** | 100 | 65.5% | 457.4 pts | 442.4 pts | +15.0 pts |
| **BAMS vs Alphable V3 (SmolLM2 Transformer)** | 5 | 100.0% | 529.3 pts | 229.3 pts | +300.0 pts |
| **BAMS vs Score-Greedy** | 10 | 100.0% | 492.6 pts | 312.4 pts | +180.2 pts |
