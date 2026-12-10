#!/bin/bash
# APP_ID: the private app's bundle id (not recorded here).
# confirm.sh OUT: the final builds (scripts/x86sim-ipc-spin.sh's darlingserver, ipc-reply-spin.diff's translator) on
# orchard-fl-27: ABBA drags in VieLift and in Settings, idle CPU, and the RPC round trip during a drag, off and on.
OUT=$1; mkdir -p $OUT
export APPIMAGE_EXTRACT_AND_RUN=1; X=/root/x86sim/x27; P=orchard-fl-27
DS=/root/.local/share/x86sim/var/run-a64-$P/darlingserver-spin-us; IP=/root/.cache/x86sim/a64-ipcspin-us
echo "== VieLift drags"; APP=$APP_ID /root/work/ipc/ab.sh $OUT/vielift 0:0 100:60 100:60 0:0
echo "== Settings drags"; APP=com.apple.Preferences /root/work/ipc/ab.sh $OUT/settings 0:0 100:60 100:60 0:0
echo "== RPC round trip during a drag (VieLift's main thread)"
$X --phone $P launch $APP_ID >/dev/null 2>&1; sleep 6
for a in 0:0 100:60; do
  echo ${a%%:*} > $DS; echo ${a##*:} > $IP; sleep 2.5
  $X --phone $P tap 603 30 --after none >/dev/null 2>&1; sleep 1.5
  ( sleep 0.3; $X --phone $P swipe 603 2200 603 700 1500 >/dev/null 2>&1 ) &
  echo "-- $a"; python3 /root/work/vlscreens/rpclat.py VieLift darlingserver 1.5 | grep -E "calls in|total|to_server|server  |to_client"
  wait; sleep 2
done
echo "== idle"; /root/work/ipc/idle.sh 0:0 100:60 0:0 100:60
echo 100 > $DS; echo 60 > $IP
