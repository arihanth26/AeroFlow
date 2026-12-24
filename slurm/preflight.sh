#!/bin/bash
# Read-only look at the cluster. Submits nothing.
set -u
echo "== partitions";  sinfo -o "%P %a %l %D %t %G" | sort -u
echo "== my accounts and QoS"; sacctmgr -nP show assoc user="$USER" format=account,partition,qos,maxjobs,maxsubmit,grptres 2>/dev/null
echo "== QoS limits"; sacctmgr -nP show qos format=name,maxwall,maxtrespu,maxjobspu,maxsubmitpu,grptresrunmins 2>/dev/null
echo "== my jobs"; squeue -u "$USER" -o "%i %j %T %M %R"
echo "== scratch"; df -h "${SCRATCH:-$HOME/scratch}" 2>/dev/null | tail -1
echo "== maintenance or reservations"; scontrol show res 2>/dev/null | head -20
