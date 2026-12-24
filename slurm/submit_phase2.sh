#!/bin/bash
# Phase 2 on a cluster where the capacity forecasts exist. CPU only: every model it needs is already trained.
#   CORES=48 HOURS=8 bash slurm/submit_phase2.sh
# The second job starts only if the first one stops early. Finished episodes are never repeated.
set -euo pipefail
cd "$(dirname "$0")/.."
source slurm/env.sh
W="$AEROFLOW_DATA/runs/full"
for f in flights.parquet loads.parquet panel.pkl weather.pkl cap_gnn.pkl cap_gnn_no_edges.pkl cap_lgbm_graph.pkl cap_lgbm_local.pkl cap_climatology.pkl; do
  test -s "$W/$f" || { echo "missing $f"; exit 1; }
done
if squeue -h -u "$USER" -n af-phase2,af-phase2b | grep -q .; then echo "Already submitted."; exit 1; fi
mkdir -p logs
S="p2_duration p2_val p2_search p2_scale p2_final"
OPT=(-o logs/%x-%j.out -p "${AF_CPU_PART:-coc-cpu}" -N 1 -c "${CORES:-48}" --mem="${MEM:-160G}" -t "${HOURS:-8}:00:00")
A=$(sbatch --parsable "${OPT[@]}" -J af-phase2 slurm/job.sh $S | cut -d';' -f1)
B=$(sbatch --parsable "${OPT[@]}" -J af-phase2b -d afternotok:"$A" --kill-on-invalid-dep=yes slurm/job.sh $S | cut -d';' -f1)
echo "phase2=$A fallback=$B"
