#!/bin/bash
# ab.sh OUT ARMS...: drags on one booted phone with the IPC spins set live per arm. ARM = DS:IP, darlingserver's spin
# and the translator's reply spin in microseconds (0: off), written to the phone's settings files (re-read every
# second). Per arm: 3 constant-speed drag pairs (dragfps.py) on the app in front, and the VM's CPU over the arm.
# APP: the bundle id of the app to drag (launched first, scrolled to the top, 2 warm-up pairs).
OUT=$1; shift; mkdir -p "$OUT"; cd /root/work/vlscreens
export APPIMAGE_EXTRACT_AND_RUN=1; OSV=${OSV:-27}; export OSV; X=/root/x86sim/x27; [ $OSV = 26 ] && X=/root/x86sim/ios26/x26; P=orchard-fl-$OSV; APP=${APP:?bundle id of the app}
DS=/root/.local/share/x86sim/var/run-a64-$P/darlingserver-spin-us; IP=/root/.cache/x86sim/a64-ipcspin-us
$X --phone $P launch "$APP" >/dev/null 2>&1; sleep 10; $X --phone $P tap 603 30 --after none >/dev/null 2>&1; sleep 2
echo 0 > $DS; echo 0 > $IP; sleep 2
python3 dragfps.py 2 >/dev/null 2>&1
i=0
for a in "$@"; do
  i=$((i+1)); echo ${a%%:*} > $DS; echo ${a##*:} > $IP; sleep 2.5
  read c0 < <(awk '/^cpu /{print $2+$3+$4+$7+$8}' /proc/stat); t0=$(date +%s.%N)
  python3 dragfps.py 3 > "$OUT/$i-$a.txt" 2>&1
  read c1 < <(awk '/^cpu /{print $2+$3+$4+$7+$8}' /proc/stat); t1=$(date +%s.%N)
  printf "%-8s %s | cpu %.2f cores\n" $a "$(grep median "$OUT/$i-$a.txt")" $(echo "($c1-$c0)/100/($t1-$t0)" | bc -l)
done
echo 100 > $DS; echo 60 > $IP
