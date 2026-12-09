#!/bin/bash
# vprof.sh TAG [VFILE]: where AVAssetReader decode time goes on iOS 26.5 (x26, GPU phone orchard-fl-26): x86sim ps and
# x86sim profile of the decoding app while it decodes the numbered intro (vlnum.mp4, 1080x2400 60 fps H.264, one slice).
TAG=$1; VFILE=${2:-vlnum}
OS=26 MODE=gpu ROOT=deployed . /root/work/flnight/fl-env.sh
export APPIMAGE_EXTRACT_AND_RUN=1
Q=/root/work/vprof; mkdir -p $Q
APP=/root/work/flnight/video/AVRepro.app
say() { echo "[$(date +%T)] $*"; }
say "start $TAG load $(cut -d" " -f1-3 /proc/loadavg)"
timeout 60 $X --phone $P gpu set auto >/dev/null 2>&1
timeout 900 $X start $P --wait 600 > $Q/$TAG-boot.log 2>&1
timeout 600 $X --phone $P wait home 600 >> $Q/$TAG-boot.log 2>&1
say "home; $($X --phone $P gpu 2>&1 | tail -1)"
$X --phone $P install $APP 2>&1 | tail -1
sleep 5
L=$Q/$TAG-dec.log
( timeout 150 $X --phone $P launch --console --terminate-running-process dev.orchard.avrepro -AVReproFile $VFILE -AVReproDecode YES \
    -AVReproNoOutput YES -AVReproSeconds 40 -AVReproExit YES > $L 2>&1 & )
for k in $(seq 1 120); do grep -q "decode fmt .* frame 30 " $L 2>/dev/null && break; sleep 0.5; done
say "decoding (frame 30 seen)"
timeout 30 $X --phone $P ps > $Q/$TAG-ps.txt 2>&1
top -b -n 1 -o %CPU | head -25 > $Q/$TAG-top.txt
timeout 60 $X profile $P dev.orchard.avrepro --secs 6 --format text --top 60 --out $Q/$TAG-prof.txt > $Q/$TAG-prof.out 2>&1
say "profile done"
for k in $(seq 1 120); do grep -q "frames in" $L 2>/dev/null && break; sleep 1; done
say "decode: $(grep -a -o "decode fmt [^:]*: [0-9]* frames in [0-9.]*s = [0-9.]* fps" $L)"
timeout 300 $X stop $P >/dev/null 2>&1
echo EXIT=0
