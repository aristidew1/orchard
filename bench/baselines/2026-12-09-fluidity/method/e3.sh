#!/bin/bash
# E3: mtlvk with finisher threads (pipelines made right after a state's creation) against the first use making them
# (MTLVK_FINISH_THREADS=0, the old behaviour), same binary, iOS 27.2 GPU phone, GPU caches emptied for every arm so that
# pipelines are really compiled; arms alternate off/on/off/on, then one warm arm with the finisher. One phone at a time.
Q=/root/work/q1209; mkdir -p $Q
O=/mnt/c/Users/arist/Dev/dev_ios/orchard
X27=/root/x86sim/x27
VAR=/root/.local/share/x86sim/var
C=/root/.cache
NEW=${NEW_MTLVK:-/root/x86sim/deploy/finish-test/mtlvk}  # named mtlvk: x86sim knows its helper by comm
export APPIMAGE_EXTRACT_AND_RUN=1
cd $O && . scripts/env.sh >/dev/null 2>&1
export ORCHARD_SCRATCH=/root/work/orchard-scratch ORCHARD_CALIBRATE_SWIFTC=/opt/swift-6.3.3/usr/bin/swiftc
export ORCHARD_X86SIM_METAL=/root/audit/x86sim/build/linux-metal.sh X86SIM_SCRATCH=/root/work/metal-scratch
export VK_ADD_DRIVER_FILES=/opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json:/root/.local/share/x86sim/app/0.11.0/linux/mtlvk/target/lavapipe/lvp_icd.json
export MESA_VK_IGNORE_CONFORMANCE_WARNING=1 X86SIM_MTLVK=$NEW
say() { echo "[$(date +%T)] $*"; }
P=orchard-fl-27
usr1_loop() {
  while [ ! -f $Q/E3-stop ]; do
    for p in $(pgrep -f "run-a64-$P/mtlvk.sock"); do
      [ "$(cat /proc/$p/comm 2>/dev/null)" = mtlvk ] && kill -USR1 $p && echo "$(date +%s.%N) $(wc -l < $VAR/run-a64-$P/mtlvk.log)" >> $Q/E3-$1.usr1
    done
    sleep 5
  done
}
echo "== start $(date -Is) mtlvk $NEW"
timeout 300 $X27 stop $P >/dev/null 2>&1
for arm in ${ARMS:-off1 on1 off2 on2 warm-on}; do
  case $arm in off*|warm-off*) export MTLVK_FINISH_THREADS=0;; *) unset MTLVK_FINISH_THREADS;; esac
  say "E3 $arm (MTLVK_FINISH_THREADS=${MTLVK_FINISH_THREADS-default})"
  cold=0; case $arm in warm*) ;; *) cold=1;; esac
  if [ $cold = 1 ]; then
    mv $C/metal2vulkan-rt $C/metal2vulkan-rt.keep-e3 && mv $C/mesa_shader_cache $C/mesa_shader_cache.keep-e3 || { say "cache move failed"; exit 1; }
  fi
  timeout 60 $X27 --phone $P gpu set auto >/dev/null 2>&1
  timeout 2400 $X27 start $P --wait 1800 > $Q/E3-$arm-phone.log 2>&1
  timeout 2400 $X27 --phone $P wait home 1800 >> $Q/E3-$arm-phone.log 2>&1
  m=$(pgrep -f "run-a64-$P/mtlvk.sock" | head -1)
  say "   mtlvk pid $m exe $(readlink /proc/$m/exe) FINISH=$(tr '\0' '\n' < /proc/$m/environ 2>/dev/null | grep MTLVK_FINISH_THREADS || echo unset)"
  rm -f $Q/E3-stop $Q/E3-$arm.usr1
  usr1_loop $arm &
  ( export ORCHARD_X86SIM=$X27 ORCHARD_X86SIM_PHONE=$P
    timeout 3600 ios bench run --backend x86sim --os 27 --apps fluidity --repeats 2 --no-compile-probes --run-id q1209-e3-$arm ) > $Q/E3-$arm.log 2>&1
  sleep 6; touch $Q/E3-stop; wait
  grep -a -E "fluidity .* run" $Q/E3-$arm.log | cut -c1-130
  cp $VAR/run-a64-$P/mtlvk.log $Q/E3-$arm.mtlvk.log
  grep -a "finisher" $Q/E3-$arm.mtlvk.log | head -2 | sed 's/^/   /'
  python3 - $Q/E3-$arm.mtlvk.log <<'EOF'
import re, sys
keys = ("pipelines_created", "pipeline_creation_nanos", "finished_pipelines", "finished_pipeline_nanos", "failed_finishes", "first_use_waits",
        "first_use_wait_nanos", "first_use_wait_max_nanos", "first_use_unfinished_waits", "first_use_unfinished_wait_nanos", "first_use_unfinished_wait_max_nanos",
        "translations", "translation_nanos")
last = None
for line in open(sys.argv[1], errors="replace"):
    if line.startswith("mtlvk metrics:"):
        last = {k: int(m.group(1)) for k in keys for m in [re.search(rf"\b{k}: (\d+)", line)] if m}
print("   counters:", last)
EOF
  timeout 300 $X27 stop $P >/dev/null 2>&1
  if [ $cold = 1 ]; then
    rm -rf $C/metal2vulkan-rt $C/mesa_shader_cache
    mv $C/metal2vulkan-rt.keep-e3 $C/metal2vulkan-rt && mv $C/mesa_shader_cache.keep-e3 $C/mesa_shader_cache
    say "   caches restored: $(du -sh $C/metal2vulkan-rt $C/mesa_shader_cache | tr '\n\t' '  ')"
  fi
done
echo "== end $(date -Is)"
echo EXIT=0
