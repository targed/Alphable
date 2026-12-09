#!/bin/bash
# ==============================================================================
# Missouri S&T "The Mill" HPC Cluster - SLURM Batch Job Script
# Alphable V5: Streaming PIMC Residual Dataset Generation
# ==============================================================================
#
# Submit default (2,500 games on 32 cores, ~7 hours):
#   sbatch slurm/generate_v5_dataset.slurm
#
# Faster 1,500-game run (~700k samples, ~4.2 hours):
#   GAMES=1500 sbatch --time=08:00:00 slurm/generate_v5_dataset.slurm
# ==============================================================================

#SBATCH --job-name=alphable-v5-data
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --time=12:00:00
#SBATCH --mem=64G
#SBATCH --mail-type=begin,end,fail,requeue
#SBATCH --mail-user=ltkhg4@mst.edu
#SBATCH --export=all
#SBATCH --output=Mill-v5data-%j.out
#SBATCH --error=Mill-v5data-%j.err

set -e

echo "==========================================================================="
echo "   MISSOURI S&T 'THE MILL' - ALPHABLE V5 DATASET GENERATION"
echo "==========================================================================="
echo "SLURM Job ID        : $SLURM_JOB_ID"
echo "Execution Node      : $(hostname)"
echo "Assigned Cores      : $SLURM_CPUS_PER_TASK"
echo "Working Directory   : $(pwd)"
echo "Start Timestamp     : $(date)"
echo "==========================================================================="

# 1. Environment & Module Discovery
if command -v module >/dev/null 2>&1; then
    if module avail python 2>&1 | grep -q "python/3\.11"; then
        module load python/3.11.7 2>/dev/null || module load python/3.11 2>/dev/null || true
    elif module avail python 2>&1 | grep -q "python/3"; then
        PY_MOD=$(module avail python 2>&1 | grep -o 'python/3\.[0-9.]*' | head -n 1)
        module load "$PY_MOD" 2>/dev/null || true
    fi

    if module avail gcc 2>&1 | grep -q "gcc/12"; then
        module load gcc/12.2.0 2>/dev/null || module load gcc/12 2>/dev/null || true
    elif module avail gcc 2>&1 | grep -q "gcc/"; then
        GCC_MOD=$(module avail gcc 2>&1 | grep -o 'gcc/[0-9.]*' | sort -V | tail -n 1)
        if [ -n "$GCC_MOD" ]; then module load "$GCC_MOD" 2>/dev/null || true; fi
    fi
fi

if command -v gcc >/dev/null 2>&1; then
    export CC="$(command -v gcc)"
elif command -v cc >/dev/null 2>&1; then
    export CC="$(command -v cc)"
fi
PYTHON_BIN=$(command -v python3 || command -v python || true)

# 2. Virtual Environment
VENV_DIR="venv"
if [ ! -d "$VENV_DIR" ]; then
    "$PYTHON_BIN" -m venv "$VENV_DIR"
    "./$VENV_DIR/bin/pip" install --upgrade pip
    "./$VENV_DIR/bin/pip" install -r requirements.txt
fi
VENV_PYTHON="./$VENV_DIR/bin/python"

# 3. Native C Engine Verification
"$PYTHON_BIN" scripts/patch_magpie_cluster.py
LIBMAGPIE="vendor/magpie/bin/libmagpie.so"
if [ ! -f "$LIBMAGPIE" ]; then
    make -C vendor/magpie clean || true
    make -C vendor/magpie CC="$CC" libmagpie
fi

# 4. Run Streaming Dataset Generator (1 thread per worker)
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export MAGPIE_THREADS=1
export MAGPIE_MAX_MEMORY_MB=512

GAMES="${GAMES:-2500}"
WORKERS="${SLURM_CPUS_PER_TASK:-32}"
MAX_CANDIDATES="${MAX_CANDIDATES:-24}"
ITERATIONS="${ITERATIONS:-200}"
START_SEED="${START_SEED:-900000}"
SAMPLE_EVERY="${SAMPLE_EVERY:-1}"
SHARD_GAMES="${SHARD_GAMES:-25}"
OUTPUT_DIR="${OUTPUT_DIR:-data/pimc_v5}"

mkdir -p "$OUTPUT_DIR"

"$VENV_PYTHON" -u -m alphable.training.generate_pimc_dataset \
    --games "$GAMES" \
    --workers "$WORKERS" \
    --max-candidates "$MAX_CANDIDATES" \
    --iterations "$ITERATIONS" \
    --start-seed "$START_SEED" \
    --sample-every "$SAMPLE_EVERY" \
    --shard-games "$SHARD_GAMES" \
    --resume \
    --output-dir "$OUTPUT_DIR"

echo "==========================================================================="
echo "   DATASET GENERATION COMPLETED: $(date)"
echo "   Output files in $OUTPUT_DIR:"
ls -lh "$OUTPUT_DIR"/*.npz
echo "==========================================================================="
