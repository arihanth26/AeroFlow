#!/bin/bash
# One command from a login node: build the environment, then submit four jobs.
# The jobs are independent of the SSH session, the VPN and the laptop.
#   bash slurm/submit.sh            submit
#   DRY=1 bash slurm/submit.sh      print the commands, submit nothing
# Optional: AF_ACCOUNT, AF_CPU_PART (default ice-cpu), AF_GPU_PART (default ice-gpu), AF_CORES (default 16)
set -euo pipefail
cd "$(dirname "$0")/.."
source slurm/env.sh
CPU="${AF_CPU_PART:-ice-cpu}"; GPU="${AF_GPU_PART:-ice-gpu}"; CORES="${AF_CORES:-16}"
ACC=(); [ -n "${AF_ACCOUNT:-}" ] && ACC=(-A "$AF_ACCOUNT")
RUN() { if [ -n "${DRY:-}" ]; then echo "sbatch $*" >&2; echo "DRY$RANDOM"; else sbatch --parsable "$@" | cut -d';' -f1; fi; }

if squeue -h -u "$USER" -n af-prep,af-gpu,af-cpu,af-final 2>/dev/null | grep -q .; then
  echo "AeroFlow jobs are already queued or running. Nothing submitted."; exit 1
fi
if [ -z "${DRY:-}" ] && [ ! -f "$AF_SCRATCH/venv/.ready" ]; then
  python3 -m venv "$AF_SCRATCH/boot" && "$AF_SCRATCH/boot/bin/pip" -q install uv
  "$AF_SCRATCH/boot/bin/uv" venv -q --python 3.13 "$AF_SCRATCH/venv"
  VIRTUAL_ENV="$AF_SCRATCH/venv" "$AF_SCRATCH/boot/bin/uv" pip install -q -r requirements.txt
  touch "$AF_SCRATCH/venv/.ready"
fi

# Ask the scheduler which eligible GPU type could start first. --test-only submits nothing.
best=""; when=9999999999
for g in h200 h100 a100 l40s a40 v100; do
  out=$(sbatch --test-only "${ACC[@]}" -p "$GPU" --gres="gpu:$g:1" -c 8 --mem=64G -t 3:00:00 --wrap true 2>&1) || continue
  t=$(date -d "$(sed -n 's/.*to start at \([^ ]*\).*/\1/p' <<<"$out")" +%s 2>/dev/null) || continue
  # A faster type wins unless a slower one starts over ten minutes sooner.
  if [ "$t" -lt $((when - 600)) ]; then best=$g; when=$t; fi
done
GRES="gpu:${best:+$best:}1"
echo "GPU request: $GRES"

LOG=(-o logs/%x-%j.out)
A=$(RUN "${ACC[@]}" "${LOG[@]}" -J af-prep -p "$CPU" -c 8 --mem=64G -t 3:00:00 slurm/job.sh data panel weather network queue_check)
B=$(RUN "${ACC[@]}" "${LOG[@]}" -J af-gpu -p "$GPU" --gres="$GRES" -c 8 --mem=64G -t 3:00:00 -d afterok:"$A" --kill-on-invalid-dep=yes slurm/job.sh gnn)
C=$(RUN "${ACC[@]}" "${LOG[@]}" -J af-cpu -p "$CPU" -c "$CORES" --mem=96G -t 8:00:00 -d afterok:"$A" --kill-on-invalid-dep=yes slurm/job.sh tabular recovery)
# afterany: if the GPU job fails or times out, this job resumes that stage on CPU from its checkpoint.
D=$(RUN "${ACC[@]}" "${LOG[@]}" -J af-final -p "$CPU" -c "$CORES" --mem=96G -t 8:00:00 -d afterany:"$B":"$C" --kill-on-invalid-dep=yes slurm/job.sh)
echo "Submitted: prep=$A gpu=$B cpu=$C final=$D"
echo "Status:  source slurm/env.sh; \$AF_SCRATCH/venv/bin/python -m aeroflow status --run-id full"
echo "Resume:  bash slurm/submit.sh   (finished stages are skipped)"
