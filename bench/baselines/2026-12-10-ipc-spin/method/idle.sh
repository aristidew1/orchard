#!/bin/bash
# idle.sh ARMS...: the phone idle on its home screen; the VM's CPU over 10 s per arm (ARM = DS:IP, as in ab.sh)
export APPIMAGE_EXTRACT_AND_RUN=1; OSV=${OSV:-27}; export OSV; X=/root/x86sim/x27; [ $OSV = 26 ] && X=/root/x86sim/ios26/x26; P=orchard-fl-$OSV
DS=/root/.local/share/x86sim/var/run-a64-$P/darlingserver-spin-us; IP=/root/.cache/x86sim/a64-ipcspin-us
$X --phone $P home >/dev/null 2>&1 || $X --phone $P button home >/dev/null 2>&1; sleep 8
for a in "$@"; do
  echo ${a%%:*} > $DS; echo ${a##*:} > $IP; sleep 3
  read c0 < <(awk '/^cpu /{print $2+$3+$4+$7+$8}' /proc/stat); t0=$(date +%s.%N); sleep 10
  read c1 < <(awk '/^cpu /{print $2+$3+$4+$7+$8}' /proc/stat); t1=$(date +%s.%N)
  printf "idle %-8s cpu %.3f cores\n" $a $(echo "($c1-$c0)/100/($t1-$t0)" | bc -l)
done
echo 100 > $DS; echo 60 > $IP
