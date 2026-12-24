#!/bin/bash
# Round two on a cluster where the first run is complete. Three jobs, one on a GPU.
#   GPU=l40s PART=coc-gpu bash slurm/submit_replay.sh     choose the GPU by hand
#   bash slurm/submit_replay.sh                           take the fastest type with a free card
set -euo pipefail
cd "$(dirname "$0")/.."
source slurm/env.sh
CPU="${AF_CPU_PART:-coc-cpu}"; PARTS="${PART:-coc-gpu ice-gpu ice-bw-gpu}"; BAD="${AF_BAD_NODES:-atl1-1-03-004-21-0}"
for f in flights.parquet panel.pkl weather.pkl; do test -s "$AEROFLOW_DATA/runs/full/$f" || { echo "missing $f"; exit 1; }; done
if squeue -h -u "$USER" -n af-tab,af-gnn,af-replay | grep -q .; then echo "Already submitted."; exit 1; fi

# Count free cards per type. A node also needs four idle cores.
free() { sinfo -h -N -p "$1" -t idle,mix -O NodeList:40,Gres:60,GresUsed:80,CPUsState:30 | grep -v "$BAD" | awk -v g="gpu:$2:" '
  index($2,g){split($2,a,g); split($3,b,g); split($4,c,"/"); n+=(c[2]>=4 && a[2]+0>b[2]+0)?a[2]-b[2]:0} END{print n+0}'; }
g="${GPU:-}"; p="${PART:-}"
if [ -z "$g" ]; then
  for q in $PARTS; do for t in h200 h100 rtx_pro_6000_blackwell a100 l40s a40; do
    k=$(free "$q" "$t"); [ "$k" -gt 0 ] && echo "free: $k $t in $q" && [ -z "$g" ] && g=$t && p=$q
  done; done || true
fi
LOG=(-o logs/%x-%j.out)
A=$(sbatch --parsable "${LOG[@]}" -J af-tab -p "$CPU" -c 16 --mem=48G -t 1:00:00 slurm/job.sh loads cap_tabular | cut -d';' -f1)
B=none
[ -n "$g" ] && B=$(sbatch --parsable "${LOG[@]}" -J af-gnn -p "$p" --gres="gpu:$g:1" -x "$BAD" -c 4 --mem=32G -t 0:40:00 slurm/job.sh cap_gnn | cut -d';' -f1)
C=$(sbatch --parsable "${LOG[@]}" -J af-replay -p "$CPU" -c 16 --mem=64G -t 5:00:00 -d afterok:"$A" --kill-on-invalid-dep=yes \
  --export=ALL,AF_GPU_JOB="$B" slurm/job.sh cap_gnn replay_val replay_select replay_final | cut -d';' -f1)
echo "tabular=$A gnn=$B ($g on $p) replay=$C"
