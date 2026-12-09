#!/bin/bash
# vidplay.sh TAG [ROUNDS]: VieLift's intro with its frame number drawn in (vlnum.mp4: 1080x2400, 60 fps, H.264 High,
# one slice) played by AVRepro in an AVPlayerLayer (no video output) on this work's phone (fl-env.sh), while
# vidring.py reads the frame numbers the display publishes; then AVAssetReader's decode speed of the same file.
TAG=$1; ROUNDS=${2:-2}; VFILE=${VFILE:-vlnum}
. /root/work/flnight/fl-env.sh
W=/root/work/flnight
V=$W/video
APP=$V/AVRepro.app
if [ ! -d $APP ]; then cp -a /root/work/avrepro/out/AVRepro.app $APP; fi
for f in vlnum vlnum8; do [ -f $APP/$f.mp4 ] || cp $V/$f.mp4 $APP/$f.mp4; done
RING=/dev/shm/x86sim-a64-orchard-fl-$OS-simfb.ring
echo "== $TAG start $(date +%T) load $(cut -d' ' -f1-3 /proc/loadavg) phone $P ($($X --phone $P gpu 2>&1 | tail -1))"
$X --phone $P install $APP 2>&1 | tail -1
for r in $(seq 1 $ROUNDS); do
  L=$V/play-$TAG-$r.log
  (timeout 120 $X --phone $P launch --console --terminate-running-process dev.orchard.avrepro -AVReproFile $VFILE \
     -AVReproNoOutput YES -AVReproSeconds 16 -AVReproExit YES > $L 2>&1 &)
  for k in $(seq 1 60); do grep -q "AVREPRO t=2.0" $L 2>/dev/null && break; sleep 0.5; done
  echo "round $r: $(grep -a -o "t=2.0s status [0-9] rate [0-9.]* time [0-9.]*" $L) load $(cut -d' ' -f1 /proc/loadavg)"
  python3 $W/vidring.py $RING 9 $V/ring-$TAG-$r.json | tr -d '\n' | sed 's/  */ /g'; echo
  sleep 8
  echo "   app: $(grep -a -o "t=[0-9.]*s status [0-9] rate [0-9.]* time [0-9.]*" $L | tr '\n' ' ' | cut -c1-300)"
done
L=$V/dec-$TAG.log
timeout 120 $X --phone $P launch --console --terminate-running-process dev.orchard.avrepro -AVReproFile $VFILE -AVReproDecode YES \
  -AVReproNoOutput YES -AVReproSeconds 25 -AVReproExit YES > $L 2>&1
echo "decode: $(grep -a -o "decode fmt [^:]*: [0-9]* frames in [0-9.]*s = [0-9.]* fps" $L | tr '\n' ' ')"
echo "== $TAG end $(date +%T) load $(cut -d' ' -f1-3 /proc/loadavg)"
