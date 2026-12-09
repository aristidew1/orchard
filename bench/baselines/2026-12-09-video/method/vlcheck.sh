#!/bin/bash
# vlcheck.sh: VieLift's welcome video on iOS 27.2 (GPU phone orchard-fl-27, one phone at a time), with the previous
# translator (63b8dbde, fp16-convert) and then the new one (a5fcd6d0, fp16-dynarmic):
#   1. vidplay.sh: AVRepro plays vlnum.mp4 (VieLift's intro with frame numbers) in an AVPlayerLayer, as VieLift does,
#      3 rounds; vidring.py reads the numbers the display shows; then AVAssetReader's decode speed
#   2. VieLift itself, fresh data (uninstalled first), launched twice: ringchange.py counts the screen's content
#      changes for 30 s and keeps one frame per second
# The new translator is put back on exit, whatever happens.
set -u
W=/root/work/flnight
J=/root/.local/share/x86sim/app/0.11.0/darling/libexec/darling/usr/libexec/darling/libarm64jit.so
NEW=/root/work/dynfp16/libarm64jit.dynfp16.27.so
OLD=$J.pre-dynfp16
S=${VLCHECK_SRC:-$(cd "$(dirname "$0")" && pwd)}   # ringchange.py
Q=/root/work/vlcheck; mkdir -p $Q
tr -d '\r' < $S/ringchange.py > $Q/ringchange.py
export OS=27 MODE=gpu ROOT=deployed APPIMAGE_EXTRACT_AND_RUN=1
. $W/fl-env.sh
A=${VIELIFT_APP:?the VieLift build (.app)}
BID=${VIELIFT_BID:?its bundle id}
RING=/dev/shm/x86sim-a64-orchard-fl-27-simfb.ring
say() { echo "[$(date +%T)] $*"; }
set_tr() { cp "$1" $J.new && mv $J.new $J; say "translator $(md5sum < $J | cut -c1-8)"; }
cleanup() { timeout 300 $X stop $P >/dev/null 2>&1; set_tr $NEW; }
trap cleanup EXIT
if pgrep -f "sbin/launchd_sim" > /dev/null; then say "a phone is running: not starting another"; exit 1; fi
cmp -s $NEW $J || { say "installed translator is not the new one"; exit 1; }
for tr in old new; do
  if [ $tr = old ]; then set_tr $OLD; else set_tr $NEW; fi
  say "== $tr: boot $P load $(cut -d' ' -f1-3 /proc/loadavg)"
  timeout 900 $X start $P --wait 600 > $Q/boot-$tr.log 2>&1
  timeout 600 $X --phone $P wait home 600 >> $Q/boot-$tr.log 2>&1
  say "home; $($X --phone $P gpu 2>&1 | tail -1)"
  sleep 15
  $W/vidplay.sh vl27-$tr 3 2>&1 | grep -v "^ *$"
  say "VieLift: fresh install"
  timeout 120 $X --phone $P uninstall $BID > /dev/null 2>&1
  timeout 600 $X --phone $P install $A 2>&1 | tail -1
  sleep 5
  for r in 1 2; do
    ( timeout 120 $X --phone $P launch --console --terminate-running-process $BID > $Q/vielift-$tr-$r.log 2>&1 & )
    python3 $Q/ringchange.py $RING 30 $Q/vielift-$tr-$r.json $Q/png-$tr-$r | sed "s/^/   launch $r: /"
    timeout 60 $X --phone $P terminate $BID > /dev/null 2>&1
    sleep 5
  done
  timeout 120 $X --phone $P uninstall $BID > /dev/null 2>&1
  timeout 300 $X stop $P > /dev/null 2>&1
done
echo EXIT=0
