#!/usr/bin/env bash
# Submit (or print with --dry-run) the 5 queued 5,000-pair (10,000-game)
# held-out and ablation evaluations on disjoint seeds for Missouri S&T The Mill.

set -euo pipefail

DRY_RUN=0
if [ "${1:-}" = "--dry-run" ]; then
    DRY_RUN=1
elif [ "$#" -gt 0 ]; then
    echo "Usage: $0 [--dry-run]" >&2
    exit 1
fi

SLURM_SCRIPT="${SLURM_SCRIPT:-slurm/submit_tournament.slurm}"
GAMES="${GAMES:-10000}"

submit_job() {
    local tag="$1"
    local model="$2"
    local opponent="$3"
    local start_seed="$4"
    local p1_ovr="$5"
    local p2_ovr="$6"

    if [ "$DRY_RUN" -eq 1 ]; then
        printf 'MODEL=%q OPPONENT=%q GAMES=%q START_SEED=%q TAG=%q ' \
            "$model" "$opponent" "$GAMES" "$start_seed" "$tag"
        if [ -n "$p1_ovr" ]; then printf 'P1_OVERRIDES=%q ' "$p1_ovr"; fi
        if [ -n "$p2_ovr" ]; then printf 'P2_OVERRIDES=%q ' "$p2_ovr"; fi
        printf 'sbatch --export=ALL --job-name=%q %q\n' "alphable-${tag}" "$SLURM_SCRIPT"
    else
        echo "Submitting alphable-${tag} (${model} vs ${opponent}, start_seed=${start_seed}, games=${GAMES})..."
        MODEL="$model" \
        OPPONENT="$opponent" \
        GAMES="$GAMES" \
        START_SEED="$start_seed" \
        TAG="$tag" \
        P1_OVERRIDES="$p1_ovr" \
        P2_OVERRIDES="$p2_ovr" \
        sbatch --export=ALL --job-name="alphable-${tag}" "$SLURM_SCRIPT"
    fi
}

# 1. Held-out compute-matched benchmark (8 cands x 35 iters)
submit_job "heldout-matched" "hybrid-pimc" "magpie-matched" "200000" "" ""

# 2. Neural value ablation (value_weight=0.0 on P2)
submit_job "ablation-neural" "hybrid-pimc" "hybrid-pimc" "250000" "" '{"value_weight": 0.0}'

# 3. Win-prob + volatility ablation
submit_job "ablation-wp-vol" "hybrid-pimc" "magpie-matched" "300000" '{"win_prob_weight": 0.0, "use_volatility_control": false}' ""

# 4. Belief tracker ablation (use_belief_tracker=false on P2)
submit_job "ablation-belief" "latest" "latest" "350000" "" '{"use_belief_tracker": false}'

# 5. Phase-instrumented 10k run replacing underpowered 80-game Table 3
submit_job "phase-10k" "latest" "magpie" "400000" "" ""
