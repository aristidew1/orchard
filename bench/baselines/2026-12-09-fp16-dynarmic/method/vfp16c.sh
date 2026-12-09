#!/bin/bash
# vfp16c.sh TAG (OSV=26|27): AVRepro decode mode on the GPU phone orchard-fl-$OSV (420f pass, then the BGRA pass that runs
# VideoToolbox's FEAT_FP16 conversion), twice, with host perf (cpu-clock) during the first BGRA pass; prints the fps
# and the frame checksums of both passes (to compare across translators).
TAG=$1
OS=${OSV:-26}; MODE=gpu; ROOT=deployed; . /root/work/flnight/fl-env.sh  # (a prefix assignment to . is undone when it returns)
if [ "$OS" = 26 ]; then JIT=/root/x86sim/ios26/dar/darling-userns/libexec/darling/usr/libexec/darling/libarm64jit.so
else JIT=/root/.local/share/x86sim/app/0.11.0/darling/libexec/darling/usr/libexec/darling/libarm64jit.so; fi
export APPIMAGE_EXTRACT_AND_RUN=1
Q=/root/work/vfp16/$TAG; mkdir -p $Q
APP=/root/work/flnight/video/AVRepro.app
say() { echo "[$(date +%T)] $*"; }
say "start $TAG load $(cut -d' ' -f1-3 /proc/loadavg); translator $(md5sum < $JIT | cut -c1-8) phone $P"
timeout 900 $X start $P --wait 600 > $Q/boot.log 2>&1
timeout 600 $X --phone $P wait home 600 >> $Q/boot.log 2>&1
say "home; $($X --phone $P gpu 2>&1 | tail -1)"
$X --phone $P install $APP 2>&1 | tail -1
sleep 10
for r in 1 2; do
  L=$Q/dec-$r.log
  ( timeout 150 $X --phone $P launch --console --terminate-running-process dev.orchard.avrepro -AVReproFile vlnum \
      -AVReproDecode YES -AVReproNoOutput YES -AVReproSeconds 60 -AVReproExit YES > $L 2>&1 & )
  for k in $(seq 1 120); do grep -q "decode fmt 0x42475241 frame 30 " $L 2>/dev/null && break; sleep 0.5; done
  if [ $r = 1 ]; then
    PID=$(pgrep -x AVRepro | head -1)
    timeout 20 perf record -e cpu-clock -F 499 -p $PID -o $Q/bgra.perf -- sleep 4 > $Q/perf-record.log 2>&1
    perf report -i $Q/bgra.perf --no-children --sort dso,sym --stdio 2>/dev/null | grep "%" | head -25 > $Q/bgra-report.txt
  fi
  for k in $(seq 1 150); do grep -q "decode fmt 0x42475241: " $L 2>/dev/null && break; sleep 1; done
  say "run $r: $(grep -a -o "decode fmt 0x34323066: [0-9]* frames in [0-9.]*s = [0-9.]* fps" $L) | $(grep -a -o "decode fmt 0x42475241: [0-9]* frames in [0-9.]*s = [0-9.]* fps" $L)"
  grep -a -o "decode fmt 0x[0-9a-f]* frame [0-9]* pts [0-9.]* surface [0-9]* sum [0-9a-f]*" $L | sed 's/ surface [0-9]*//' > $Q/sums-$r.txt
  timeout 20 $X --phone $P terminate dev.orchard.avrepro >/dev/null 2>&1
  sleep 5
done
timeout 300 $X stop $P >/dev/null 2>&1
echo EXIT=0
