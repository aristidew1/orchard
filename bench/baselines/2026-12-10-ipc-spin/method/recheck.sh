#!/bin/bash
# recheck.sh: the IPC spins again, now that both images hold their system libraries: each half alone and both,
# ABCDDCBA, on iOS 26.5 (Settings) then iOS 27.2 (VieLift and Settings). One phone at a time.
export APPIMAGE_EXTRACT_AND_RUN=1
O=/root/work/ipc/recheck; mkdir -p $O
ARMS="0:0 100:0 0:60 100:60 100:60 0:60 100:0 0:0"
med() { for f in $(ls $1/*.txt | sort -V); do printf "%-8s " "$(basename $f .txt | cut -d- -f2)"; grep -E "median" $f | tail -1 | sed "s/^ *median: //"; done; }
echo "== iOS 26.5 Settings $(date +%T) load $(cut -d' ' -f1-3 /proc/loadavg)"
OSV=26 APP=com.apple.Preferences /root/work/ipc/ab.sh $O/s26 $ARMS 2>&1 | grep -E "median|rror"
/root/x86sim/ios26/x26 stop orchard-fl-26 2>&1 | tail -1
echo "== boot orchard-fl-27 $(date +%T)"
(export OS=27 MODE=gpu ROOT=deployed SETTLE=40; timeout 560 bash /root/work/flnight/fl-boot.sh 2>&1 | grep -E "home after|boot done|rror" | head -3)
echo "== iOS 27.2 VieLift $(date +%T) load $(cut -d' ' -f1-3 /proc/loadavg)"
OSV=27 APP=$APP_ID /root/work/ipc/ab.sh $O/v27 $ARMS 2>&1 | grep -E "median|rror"
echo "== iOS 27.2 Settings $(date +%T)"
OSV=27 APP=com.apple.Preferences /root/work/ipc/ab.sh $O/s27 0:0 100:60 100:60 0:0 2>&1 | grep -E "median|rror"
echo "== recheck done $(date +%T)"
