#!/bin/bash
# Usage: job.sh stage [stage ...]. With no stages, runs whatever is unfinished.
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source slurm/env.sh
source "$AF_SCRATCH/venv/bin/activate"
echo "job $SLURM_JOB_ID on $(hostname) at $(date -u)"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null || true
if [[ " $* " == *" recovery "* || " $* " == *" replay_"* || " $* " == *" p2_"* || $# -eq 0 ]]; then
  export AEROFLOW_WORKERS="$SLURM_CPUS_PER_TASK"
fi
# Settle the GPU job first: cancel it if it never started, or wait if it is running.
if [[ "${AF_GPU_JOB:-none}" =~ ^[0-9]+$ ]]; then
  while :; do
    st=$(squeue -h -j "$AF_GPU_JOB" -o %T 2>/dev/null || true)
    case "$st" in
      PENDING) echo "GPU job never started, using CPU"; scancel --state=PENDING "$AF_GPU_JOB"; sleep 10;;
      "") break;;
      *) sleep 30;;
    esac
  done
fi
if [ $# -gt 0 ]; then set -- --stages "$@"; fi
python -m aeroflow run --config "${AF_CONFIG:-configs/full.yaml}" "$@"
