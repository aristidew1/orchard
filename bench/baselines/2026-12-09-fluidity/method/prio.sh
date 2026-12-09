#!/bin/bash
# prio.sh DEVDIR_NAME NICE [APP_NAME...]: renice every thread of a phone's display-path processes on the host
# (Darling's processes are Linux processes; Linux nice is per thread): backboardd (the render server), SpringBoard,
# the phone's darlingserver (every Mach message goes through it), its GPU helper (mtlvk) and the given apps.
# DEVDIR_NAME: the device directory's name without device-a64- (orchard-fl-26).
D=$1; N=$2; shift 2
pids=""
for p in $(pgrep -f "darlingserver /root/.cache/x86sim/a64prefix-$D( |$)"); do pids="$pids $p"; done
for p in $(pgrep -f "[m]tlvk .*run-a64-$D/mtlvk"); do pids="$pids $p"; done
for p in $(pgrep -f "usr/libexec/[b]ackboardd|SpringBoard.app/[S]pringBoard" ); do
  tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep -q "device-a64-$D/" && pids="$pids $p"
done
for app in "$@"; do
  for p in $(pgrep -f "$app"); do
    tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep -q "device-a64-$D/" && pids="$pids $p"
  done
done
for p in $pids; do
  n=0
  for t in /proc/$p/task/*; do renice -n $N -p $(basename $t) >/dev/null 2>&1 && n=$((n+1)); done
  echo "pid $p ($(cut -c1-60 /proc/$p/comm)) $n threads -> nice $N"
done
