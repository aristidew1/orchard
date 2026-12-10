#!/bin/bash
# flab.sh: orchard fluidity app on orchard-fl-27, IPC spins off/on/on/off (live settings), 1 launch per scenario each
R=/root/.local/share/x86sim/var/run-a64-orchard-fl-27
set_arm() { echo $1 > $R/darlingserver-spin-us; echo $2 > /root/.cache/x86sim/a64-ipcspin-us; sleep 3; }
i=0
for arm in off on on off; do
  i=$((i+1))
  if [ $arm = on ]; then set_arm 100 60; else set_arm 0 0; fi
  echo "== run $i $arm $(date +%T)"
  bash /root/work/flnight/fl-bench.sh fl-27-ipc-$arm$i 1 fluidity 2>&1 | grep -E "start|bench exit|error|Error" | head -5
done
set_arm 100 60
