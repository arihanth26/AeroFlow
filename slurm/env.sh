# Sourced by every job. Everything large lives on cluster scratch.
umask 077
export AF_SCRATCH="${AF_SCRATCH:-${SCRATCH:-$HOME/scratch}/aeroflow}"
export AEROFLOW_DATA="$AF_SCRATCH/data" UV_CACHE_DIR="$AF_SCRATCH/uv" UV_PYTHON_INSTALL_DIR="$AF_SCRATCH/python"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-4}" PYTHONUNBUFFERED=1
mkdir -p "$AEROFLOW_DATA" logs
