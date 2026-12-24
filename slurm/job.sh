#!/bin/bash
# Usage: job.sh stage [stage ...]. With no stages, runs whatever is unfinished.
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source slurm/env.sh
source "$AF_SCRATCH/venv/bin/activate"
echo "job $SLURM_JOB_ID on $(hostname) at $(date -u)"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null || true
if [[ " $* " == *" recovery "* || $# -eq 0 ]]; then
  export AEROFLOW_WORKERS="$SLURM_CPUS_PER_TASK"
fi
if [ $# -gt 0 ]; then set -- --stages "$@"; fi
python -m aeroflow run --config "${AF_CONFIG:-configs/full.yaml}" "$@"
