#!/bin/bash
# Delete AeroFlow data and environment from cluster scratch. Asks first.
set -euo pipefail
source "$(dirname "$0")/env.sh"
case "$AF_SCRATCH" in */aeroflow) ;; *) echo "Unexpected path $AF_SCRATCH, stopping."; exit 1;; esac
EXTRA="$HOME/aeroflow_overflow"   # raw files moved here when scratch was full
du -sh "$AF_SCRATCH" "$EXTRA" 2>/dev/null || true
read -r -p "Permanently delete these folders? Type yes: " a
[ "$a" = yes ] && rm -rf -- "$AF_SCRATCH" "$EXTRA" && echo "Deleted."
