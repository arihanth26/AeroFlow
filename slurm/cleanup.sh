#!/bin/bash
# Delete AeroFlow data and environment from cluster scratch. Asks first.
set -euo pipefail
source "$(dirname "$0")/env.sh"
case "$AF_SCRATCH" in */aeroflow) ;; *) echo "Unexpected path $AF_SCRATCH, stopping."; exit 1;; esac
du -sh "$AF_SCRATCH"
read -r -p "Permanently delete $AF_SCRATCH? Type yes: " a
[ "$a" = yes ] && rm -rf -- "$AF_SCRATCH" && echo "Deleted."
