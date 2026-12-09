#!/bin/bash
# vlenctest.sh: VieLift's welcome video re-encoded with 8 slices, on iOS 27.2 (GPU phone orchard-fl-27, one phone at a
# time, the installed translator):
#   1. AVRepro plays the intro with frame numbers drawn in, 3 rounds each: vlnum (1 slice, keyframes at 0 and 6 s, as
#      shipped), vlnum8 (8 slices, same keyframes), vlnum8k60 (8 slices, a keyframe every second); vidring.py reads the
#      numbers the display shows; then AVAssetReader's decode speed of each file
#   2. VieLift (a copy of the local build) with its welcome videos as shipped, re-encoded with 8 slices
#      (vlenc/s8), and with 8 slices and a keyframe every second (vlenc/s8k60): fresh install, 2 launches of 30 s,
#      ringchange.py counts the screen's content changes and keeps one frame per second
set -u
W=/root/work/flnight
E=/root/work/vlenc
Q=$E/test${OSV:-27}; mkdir -p $Q
export OS=${OSV:-27} MODE=gpu ROOT=deployed APPIMAGE_EXTRACT_AND_RUN=1
. $W/fl-env.sh
A=/root/work/realapps/vielift/out/VieLift.app
BID=$(python3 -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1]+"/Info.plist","rb"))["CFBundleIdentifier"])' $A)
RING=/dev/shm/x86sim-a64-orchard-fl-$OS-simfb.ring
say() { echo "[$(date +%T)] $*"; }
trap 'timeout 300 $X stop $P >/dev/null 2>&1' EXIT
if pgrep -f "[s]bin/launchd_sim" > /dev/null; then say "a phone is running: not starting another"; exit 1; fi
# the app copies: the welcome videos replaced, nothing else
for v in ${APPS:-orig s8 s8k60}; do
  rm -rf $E/apps/$v; mkdir -p $E/apps/$v; cp -a $A $E/apps/$v/
  cp $E/$v/intro.mp4 $E/$v/loop.mp4 $E/apps/$v/VieLift.app/assets/welcome/
done
cp $W/video/vlnum8k60.mp4 $W/video/AVRepro.app/
say "translator $(md5sum < /root/.local/share/x86sim/app/0.11.0/darling/libexec/darling/usr/libexec/darling/libarm64jit.so | cut -c1-8); boot $P load $(cut -d' ' -f1-3 /proc/loadavg)"
timeout 900 $X start $P --wait 600 > $Q/boot.log 2>&1
timeout 600 $X --phone $P wait home 600 >> $Q/boot.log 2>&1
say "home; $($X --phone $P gpu 2>&1 | tail -1)"
sleep 15
for f in ${VFILES:-vlnum vlnum8 vlnum8k60}; do
  VFILE=$f $W/vidplay.sh enc-$f 3 2>&1 | grep -v "^ *$"
done
for v in ${APPS:-orig s8 s8k60}; do
  app=$E/apps/$v/VieLift.app
  say "VieLift $v: fresh install ($(md5sum < $app/assets/welcome/intro.mp4 | cut -c1-8) $(md5sum < $app/assets/welcome/loop.mp4 | cut -c1-8))"
  timeout 120 $X --phone $P uninstall $BID > /dev/null 2>&1
  timeout 600 $X --phone $P install $app 2>&1 | tail -1
  sleep 5
  for r in 1 2; do
    ( timeout 120 $X --phone $P launch --console --terminate-running-process $BID > $Q/vielift-$v-$r.log 2>&1 & )
    python3 $E/ringchange.py $RING 30 $Q/vielift-$v-$r.json $Q/png-$v-$r | sed "s/^/   launch $r: /"
    timeout 60 $X --phone $P terminate $BID > /dev/null 2>&1
    sleep 5
  done
done
timeout 120 $X --phone $P uninstall $BID > /dev/null 2>&1
echo EXIT=0
