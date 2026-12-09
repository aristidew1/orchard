#!/bin/bash
# WSL memory settings against the phone-wide stalls, A/B/A/B under a realistic load: a GPU phone running the
# fluidity benchmark (iOS 27.2) while a second phone (iOS 26.5, CPU) installs and launches small corpus apps in a loop.
#   A (current): swappiness 60, compaction_proactiveness 100, watermark_boost_factor 15000
#   B (candidate): swappiness 10, compaction_proactiveness 20 (kernel default), watermark_boost_factor 0
# vm.min_free_kbytes stays 1 GB in both (it protects the 9p mount's order-7 allocations). Per round: the fluidity
# summary lines, the frame-ring stalls from fluidity.json, and the deltas of swap-ins/outs, compaction and reclaim
# stalls and PSI memory "full" over the round. Restores A at the end.
cd /mnt/c/Users/arist/Dev/dev_ios/orchard && . scripts/env.sh >/dev/null 2>&1
export ORCHARD_SCRATCH=/root/work/orchard-scratch ORCHARD_CALIBRATE_SWIFTC=/opt/swift-6.3.3/usr/bin/swiftc
export ORCHARD_X86SIM_METAL=/root/audit/x86sim/build/linux-metal.sh X86SIM_SCRATCH=/root/work/metal-scratch
W=/root/work/memab; mkdir -p $W
setA() { sysctl -q vm.swappiness=60 vm.compaction_proactiveness=100 vm.watermark_boost_factor=15000; }
setB() { sysctl -q vm.swappiness=10 vm.compaction_proactiveness=20 vm.watermark_boost_factor=0; }
snap() { awk '/^(pswpin|pswpout|compact_stall|allocstall_normal|allocstall_movable) /{printf "%s=%s ", $1, $2}' /proc/vmstat
         awk '/^full/{split($5,a,"="); printf "psi_full_us=%s", a[2]}' /proc/pressure/memory; }
delta() { python3 - "$1" "$2" <<'EOF'
import sys
a = dict(kv.split("=") for kv in sys.argv[1].split())
b = dict(kv.split("=") for kv in sys.argv[2].split())
print(" ".join(f"{k}+{int(b[k]) - int(a[k])}" for k in a))
EOF
}
bgloop() {   # the second phone: install and launch DataKit, Packages, Swift6Lab again and again (CPU, its own phone)
  ( unset VK_ADD_DRIVER_FILES X86SIM_MTLVK
    export ORCHARD_X86SIM=/root/x86sim/ios26/x26 ORCHARD_X86SIM_PHONE=orchard-membg-26
    i=0; while [ ! -f $W/stop-bg ]; do i=$((i+1))
      nice -n 5 ios bench run --backend x86sim --os 26 --apps datakit packages swift6lab --repeats 1 --no-compile-probes --run-id membg-$1-$i > $W/bg-$1-$i.log 2>&1
    done ) &
}
echo "== start $(date -Is)"
for round in A1 B1 A2 B2; do
  case $round in A*) setA;; B*) setB;; esac
  echo "== $round $(sysctl -n vm.swappiness vm.compaction_proactiveness vm.watermark_boost_factor | tr '\n' ' ') $(date +%T)"
  rm -f $W/stop-bg; bgloop $round; sleep 60     # let the background phone boot and start churning
  s0=$(snap)
  ( export ORCHARD_X86SIM=/root/x86sim/x27 ORCHARD_X86SIM_PHONE=orchard-memfg-27
    export VK_ADD_DRIVER_FILES=/opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json MESA_VK_IGNORE_CONFORMANCE_WARNING=1
    export X86SIM_MTLVK=$HOME/x86sim/deploy/bin/mtlvk
    ios bench run --backend x86sim --os 27 --apps fluidity --repeats 2 --no-compile-probes --run-id memab-$round > $W/fg-$round.log 2>&1 )
  s1=$(snap)
  touch $W/stop-bg; wait
  grep -a -E "fluidity .* run" $W/fg-$round.log | cut -c1-120
  python3 - bench/results/memab-$round/fluidity/fluidity.json <<'EOF'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except Exception as e:
    print("   no fluidity.json:", e); sys.exit()
for r in d.get("runs", []):
    ds = r.get("display") or {}
    keys = [k for k in ds if any(s in k for s in ("stall", "gap", "max", "p99", "hitch"))]
    print("  ", r.get("scenario"), "load", (r.get("load") or ["?"])[0], {k: ds[k] for k in keys})
EOF
  echo "   vm: $(delta "$s0" "$s1")"
  /root/x86sim/x27 stop orchard-memfg-27 >/dev/null 2>&1; /root/x86sim/ios26/x26 stop orchard-membg-26 >/dev/null 2>&1
done
setA
echo "== end $(date -Is) (settings back to A)"
