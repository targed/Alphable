# Alphable: Adversarial Peer Review

*Independent review of "Alphable: Belief-Augmented Monte Carlo Search and Cross-Attention Valuation in Imperfect-Information Scrabble" (v4 PDF) and the repo at github.com/targed/Alphable. Prepared December 7, 2026.*

## Bottom line

The numbers are real, but the paper's explanation of why Alphable wins isn't supported. I recomputed both benchmarks from the per-pair data in the repo. The headline statistics reproduce exactly. The method description, the mechanism claims and the "confirmatory" framing do not match the code or the experiments. As a reviewer I'd land in major revision. Most of it is fixable without new science, but some of it needs new experiments.

**Scope:** I ran the three review frameworks (academic-paper-reviewer, peer-review, scientific-writing) as one reviewer, not as separate agent panels. I read the PDF and cloned the repo. I couldn't run the engine: `vendor/magpie` isn't in the repo and torch wasn't installed in my environment. Anything marked "from memory" needs verifying.

## What holds up

- **Benchmark 1 (Bams vs default Magpie):** the raw file gives 5,000 pairs, +7.063/game, t = 8.749, record 2746-2183-71, and all five block results in Table 2.
- **Benchmark 2 (Hybrid vs Tuned):** the checkpoint gives +41,474 net points, t = 5.5517, p = 2.83e-8, and 2652-2322-25. Most Table 5 milestones also match.
- Duplicate pairing is the right design, and CIs are reported. §8.5's tone on the small effect size is honest.

## Critical issues

### 1. The Hybrid doesn't use the belief tracker

- `select_move_hybrid_pimc` never calls `opp_tracker` or `sample_opponent_racks`. It takes Magpie's native sim, adds win-prob, neural and volatility terms, and picks the max.
- That contradicts Figure 1, §5.4, the abstract and contribution #2 for the headline system.
- There is also no belief on/off ablation anywhere, so "eliminated ghost threats" (§8.3) has no evidence behind it.

### 2. No ablation isolates the neural net, and the baseline isn't compute-matched

- The Hybrid simulates 8 candidates at 35 iterations. "Maximally Tuned" Magpie uses 6 candidates at 30 iterations.
- The Hybrid also gets a win-prob term, a volatility term and a top-4 re-rank. Any of these could explain +4 points. The claim that neural evaluation provides value "raw simulation throughput alone cannot achieve" is untested.
- "\~98,000 rollouts/s" is irrelevant to a 30-iteration budget. No per-move time or compute budget is reported, and the Magpie sim runs single-threaded.
- "Maximally Tuned" is not defensible with those settings. Rename it or tune it.
- The tuned-Magpie policy wraps its endgame solver in `try/except: pass` and falls through silently. Report how often that fallback fired. If it fired often, the baseline was handicapped.

### 3. The "confirmatory" test isn't held out

- Every Hybrid development run (Nov 12–14) used seeds starting at 1000 with stride 31, the same stream as the final 5,000 pairs. The 500-pair dev run overlaps the final test's first 500 pairs.
- The 40-game probes ranged from −23.8 (t = −2.34) to +27.4, and the config changed between runs. The git history is squashed, so the tuning trail is invisible.
- Call it "evaluation after iterative development", or rerun on fresh seeds. The "5.5-sigma discovery" language ignores researcher degrees of freedom and I'd cut it.

### 4. §8.2 contradicts itself

- Matchup 2 (−46.48, t = −3.72, 20 pairs) is called noise. By the paper's own formula the CI is about \[−69.6, −23.3\], which excludes zero.
- It also fits Table 6: Tuned is about +63 over default Magpie, and Bams is about 0 against it. So the lesson is "imprecise but real deficit", not "deceptive swing".
- Table 3 and the "+17.67 late-game" story come entirely from an 80-game probe. Its overall result was +13.7 with CI \[−4.7, +32.0\], which includes zero. The overall figure isn't the +7.06 of Benchmark 1, so the phases don't sum to it. That is the sample size §8.2 tells readers not to trust.

### 5. The strategy-fusion framing is unsupported

- The copy of Sokota et al. in the repo contains zero mentions of "strategy fusion", "determinization" or PIMC. Both citations (§1.1, §2.3) attribute an analysis to it that I can't find. From memory, the concept comes from the PIMC literature (Frank & Basin; Long et al.).
- §3.2 says rollouts use clairvoyant follow-ups. As far as I know, Quackle, Macondo and Magpie sims play static-greedy policies from their own rack only, so no clairvoyance occurs. Demonstrate it or drop it.
- Eq. 4 puts the expectation outside the min-max, which is the determinized form, not the non-clairvoyant one. "Jensen + minimax theorem" mislabels what is just E\[max\] ≥ max E.
- Bams (Eq. 11–13) is itself a sampled-determinization estimator. "Guarantees non-anticipative" is asserted, not shown.

### 6. The opening/defense mechanism in §7.3.1 is a misreading

- Hybrid is +20.48 moving first and −12.18 moving second. That is exactly +4.15 skill ± 16.33 seat (seat SE ≈ 1.0), which is Theorem 3's additive model, with no evidence of an "opening specialty".
- "Prevents unnecessary defensive concessions" is contradicted by the −12.18.
- Theorem 3's "proof" assumes the decomposition with zero-mean interactions, so the cancellation is true by construction. It then can't also support a skill × seat story.
- "Algebraically purges tile luck" is overstated, since the pair standard deviation is still about 105.

### 7. Headline metrics need fuller reporting

- **Counts:** the data have 4,999 pairs and 9,998 games (pair 4875 is missing). The paper says 5,000 and 10,000 everywhere. 2652 + 2322 + 25 = 4,999.
- **Game-level win rate:** it is 50.18% (4997 vs 4961, 40 draws), indistinguishable from 50%. Only the pair-level rate (53.3%) and spread are significant. Say so.
- **"Per pair":** this means a sum in Table 4 (σ = 105.7) but an average in Table 1 (σ = 57.1). Pick one.
- **"t grew monotonically" (§7.3.2):** Table 5's own t values go 3.29 → 2.78 → 2.87 → 3.55 → 3.19 → 3.48 → 3.87 → 3.73 → 3.77 → 3.47. A CI lower bound doesn't show robustness to "seed sequence".
- **Provenance:** the only SLURM log in the repo is a failed job (32 cores, `requirements.txt` missing), not 24 cores. `salvage_mill_run.py` shows the checkpoint was reconstructed from a log (`Mill-2747300.out`) that isn't shipped. That is legitimate, but disclose it and ship the three job logs.

### 8. Reproducibility

- `vendor/` is gitignored and `install.sh` assumes it exists, so a clean clone can't build. Pin Magpie by commit or submodule and check license compatibility with GPLv3.
- The same seed gives different scores across runs, so seeds fix the bag but not the sims. State that.

## Paper vs. code

| Paper | Code |
| --- | --- |
| 500,000 training positions, targets from MC rollouts + KLV2 | 22,869 train + 2,540 val; Macondo-analysis distillation; targets normalized to about \[−0.6, 1\] |
| 28 channels, 7×7 conv, "4 blocks", d=64, 4 heads | 32 channels, 3×3 conv, 8-block ResNet-18, 512-d, 8 heads |
| Huber δ=1 "protects against 150-pt blowouts" | Targets are squashed, so Huber(δ=1) ≈ MSE |
| Rack posterior b(r₂), exp(−Δ/T), T=12.5 "calibrated" | Per-tile weights with hard-coded multipliers (0.40, 0.35, floors); no T anywhere |
| Hybrid: K\_sim=12, "hundreds of rollouts", α=0.35 | 8 candidates, 35 iterations, top-4 re-rank, value\_weight 3.0, extra win-prob term |
| λ(Δ)=clamp(0.15+Δ/100), Var\[Score(ô)\] | λ=−0.15·clamp(Δ/40), board-topology heuristic |
| Eq. 13 Bams estimator | Hand-weighted linear blend (opp\_penalty 0.12, 2-ply 0.18, value 4.5…) |
| Pre-endgame: bag 1–14, leave odd count | Bag 1–5, bag-emptying parity |
| CRN ρ ∈ \[0.65, 0.85\]; latency 4.2/14.8 ms | No code or data found |

The README repeats the paper's numbers. Unless the shipped checkpoint was built by different code than I read, the paper describes a model that isn't in the repo.

## Smaller items

- **Appendix A.1:** the algebra is fine, but FKG gives ≥ 0, not "strictly > 0". It needs a product measure, which draws without replacement don't provide. "g\_i is monotone in S\*(r₂)" is asserted without proof across different boards. The 3.0× figure should be 2.9×.
- **Figure 2:** TRAINEES isn't a bingo, since it needs 2 tiles, and the drawn row doesn't spell it. e^(−50/12.5) ≈ 0.018 is a likelihood ratio, not a probability.
- **Tone:** "insurmountable", "Decisive 5.5-Sigma Superiority" and "Grandmaster/SOTA" go beyond a +1% effect.
- **Names to verify (from memory):** "Komodo Leave Values" (I believe KLV/KWG are Kurnia-derived), "B-1 search", and "WoadWage DAG".
- **Data sourcing:** nothing says where the training games come from. The repo has Woogles collection scripts, so state the source, terms and licensing.
- **References, from memory, so verify:**
  - DeepStack's author list is wrong ("Dustin Dustin", "Ondřej Cesari"). I'm confident of this.
  - Silver 2017 has "Kumaran Dharshan" reversed.
  - I believe Gordon 1994 is 24(2):219–232, not 24(3):255–265.
  - I couldn't place an AAAI 2006 Quackle paper.
- **Kassis et al. \[2026\]:** it's cited as a "reproducible research methodology", but it is an agent-skills library. The repo also has AI-agent planning docs (`docs/superpowers/…`). Most venues require disclosing AI assistance, so check the target venue's policy and disclose.

## Highest-leverage fixes

1. Run the ablations: Hybrid with the neural term off, a compute-matched Magpie (8 candidates, 35 iterations), belief on/off, and volatility on/off.
2. Rerun the final test on fresh, pre-registered seeds, with per-move compute reported.
3. Make the paper match the code, or the code match the paper, including the shipped checkpoint, data size and Eqs. 13, 16 and 19.
4. Fix the counts (4,999 / 9,998), report game-level win rate, and redo Table 3 on a large sample.
5. Rewrite §3.2/§5, §7.3.1 and §8.2, and drop the "discovery" language.
6. Pin and document the Magpie dependency, ship the job logs, fix the references, and add the AI disclosure.
