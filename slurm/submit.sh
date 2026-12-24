#!/bin/bash
# One command from a login node: build the environment, then submit four jobs.
# The jobs are independent of the SSH session, the VPN and the laptop.
#   bash slurm/submit.sh            submit
#   DRY=1 bash slurm/submit.sh      print the commands, submit nothing
# Optional: AF_ACCOUNT, AF_CPU_PART, AF_GPU_PART (space separated), AF_CORES (default 16)
set -euo pipefail
cd "$(dirname "$0")/.."
source slurm/env.sh
CPU="${AF_CPU_PART:-coc-cpu}"; GPU="${AF_GPU_PART:-coc-gpu ice-bw-gpu ice-gpu}"; CORES="${AF_CORES:-16}"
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

# Stop early when scratch is nearly full, rather than failing hours into a run.
if [ -z "${DRY:-}" ] && ! { head -c 2G /dev/zero > "$AF_SCRATCH/.space"; } 2>/dev/null; then
  rm -f "$AF_SCRATCH/.space"; echo "Less than 2 GB free in $AF_SCRATCH. Free some space first (see pace-quota)."; exit 1
fi
rm -f "$AF_SCRATCH/.space"

# Ask the scheduler which GPU could start first, fastest type first. --test-only submits nothing.
# V100, MI210 and R9700 are left out: slow, or unsupported by the pinned PyTorch build.
best=""; part=""; when=9999999999
for g in h200 h100 rtx_pro_6000_blackwell a100 l40s a40; do
  for p in $GPU; do
    out=$(sbatch --test-only "${ACC[@]}" -p "$p" --gres="gpu:$g:1" -c 4 --mem=32G -t 1:00:00 --wrap true 2>&1) || continue
    t=$(date -d "$(sed -n 's/.*to start at \([^ ]*\).*/\1/p' <<<"$out")" +%s 2>/dev/null) || continue
    # A faster type wins unless a slower one starts over ten minutes sooner.
    if [ "$t" -lt $((when - 600)) ]; then best=$g; part=$p; when=$t; fi
  done
done

LOG=(-o logs/%x-%j.out)
DEP=--kill-on-invalid-dep=yes
A=$(RUN "${ACC[@]}" "${LOG[@]}" -J af-prep -p "$CPU" -c 8 --mem=32G -t 2:00:00 slurm/job.sh data panel weather network queue_check)
if [ -n "$best" ]; then
  echo "GPU request: $best on $part, estimated start $(date -d "@$when")"
  B=$(RUN "${ACC[@]}" "${LOG[@]}" -J af-gpu -p "$part" --gres="gpu:$best:1" -c 4 --mem=32G -t 1:00:00 -d afterok:"$A" $DEP slurm/job.sh gnn)
else
  echo "No supported GPU found. The graph network will run on CPU."; B=none
fi
C=$(RUN "${ACC[@]}" "${LOG[@]}" -J af-cpu -p "$CPU" -c "$CORES" --mem=64G -t 6:00:00 -d afterok:"$A" $DEP slurm/job.sh tabular recovery)
# The final job waits for the CPU work only. If the GPU job has not started by then, it is
# cancelled and its stage runs on CPU, so a long GPU queue cannot block the project.
D=$(RUN "${ACC[@]}" "${LOG[@]}" -J af-final -p "$CPU" -c "$CORES" --mem=64G -t 8:00:00 -d afterany:"$C" --export=ALL,AF_GPU_JOB="$B" slurm/job.sh)
echo "Submitted: prep=$A gpu=$B cpu=$C final=$D"
echo "Status:  source slurm/env.sh; \$AF_SCRATCH/venv/bin/python -m aeroflow status --run-id full"
echo "Resume:  bash slurm/submit.sh   (finished stages are skipped)"
