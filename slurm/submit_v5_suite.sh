#!/usr/bin/env bash
# Submit (or print with --dry-run) the confirmatory 5,000-pair (10,000-game)
# V5 hybrid evaluations on disjoint seeds for Missouri S&T The Mill.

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

# 1. Confirmatory compute-matched benchmark (v5-hybrid vs magpie-matched)
submit_job "v5-matched" "v5-hybrid" "magpie-matched" "600000" "" ""

# 2. Confirmatory neural prefilter + value ablation (value_weight=0.0, prefilter_weight=0.0 on P2)
submit_job "v5-ablation" "v5-hybrid" "v5-hybrid" "650000" "" '{"value_weight": 0.0, "prefilter_weight": 0.0}'
