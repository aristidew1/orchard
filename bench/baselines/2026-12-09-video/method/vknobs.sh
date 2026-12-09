#!/bin/bash
# vknobs.sh [CONFIGS...]: AVAssetReader decode speed of the numbered intro (vlnum.mp4, 1080x2400 60 fps H.264, one
# slice) on the iOS 26.5 GPU phone orchard-fl-26 under translator settings for AVRepro only (the phone's
# translator.conf, read at each process start; removed at the end). Every config has X86SIM_A64_LIVE_ONLY=AVRepro
# (no image, no .bin: all of AVRepro translated live, the same for every config). Steady fps from the times the
# frame 90 and 480 lines arrive. CONFIG: tag:K=V,K=V (empty settings for the baseline).
OS=26 MODE=gpu ROOT=deployed . /root/work/flnight/fl-env.sh
export APPIMAGE_EXTRACT_AND_RUN=1
Q=/root/work/vknobs; mkdir -p $Q
CONF=$DEVDIR/translator.conf
APP=/root/work/flnight/video/AVRepro.app
REPS=${REPS:-3}
say() { echo "[$(date +%T)] $*"; }
if [ -e "$CONF" ]; then echo "translator.conf exists, refusing"; exit 1; fi
trap 'rm -f "$CONF"' EXIT
CONFIGS=("$@")
[ ${#CONFIGS[@]} -eq 0 ] && CONFIGS=("base:" "pin31:X86SIM_A64_PIN=32,0,31" "pin8_31:X86SIM_A64_PIN=32,0,8,31" \
  "side1:X86SIM_A64_SIDE_EXITS=1" "side2:X86SIM_A64_SIDE_EXITS=2")
say "start load $(cut -d' ' -f1-3 /proc/loadavg)"
timeout 900 $X start $P --wait 600 > $Q/boot.log 2>&1
timeout 600 $X --phone $P wait home 600 >> $Q/boot.log 2>&1
say "home; $($X --phone $P gpu 2>&1 | tail -1)"
$X --phone $P install $APP 2>&1 | tail -1
sleep 10
run() {  # run TAG SETTINGS(comma-separated)
  local tag=$1 set=$2
  echo "AVRepro X86SIM_A64_LIVE_ONLY=AVRepro ${set//,/ }" > "$CONF"
  local L=$Q/$tag.log
  timeout 150 $X --phone $P launch --console --terminate-running-process dev.orchard.avrepro -AVReproFile vlnum \
      -AVReproDecode YES -AVReproNoOutput YES -AVReproSeconds 20 -AVReproExit YES 2>&1 \
    | while IFS= read -r l; do echo "$EPOCHREALTIME $l"; done > $L
  python3 /root/work/vknobs-fps.py $L
}
for rep in $(seq 1 $REPS); do
  for c in "${CONFIGS[@]}"; do
    tag=${c%%:*}; set=${c#*:}
    say "$tag r$rep ($set) load $(cut -d' ' -f1 /proc/loadavg): $(run $tag-r$rep "$set")"
  done
done
rm -f "$CONF"
timeout 300 $X stop $P >/dev/null 2>&1
echo EXIT=0
