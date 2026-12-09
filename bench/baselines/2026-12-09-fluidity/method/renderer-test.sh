#!/bin/bash
# renderer-test.sh: the case behind "an ios native phone came up on llvmpipe": a phone started without the GPU
# environment (as x86sim serve's hub starts one: no Dozen ICD, the unpatched mtlvk) renders on the CPU with its GPU
# setting "auto"; `ios native run` used such a running phone as it was. ensure_renderer (orchard/native.py) must see it
# and restart it on the GPU. Phone orchard-fl-27 (iOS 27.2).
W=/root/work/flnight
X=/root/x86sim/x27; P=orchard-fl-27; DEVDIR=/root/.local/share/x86sim/var/device-a64-orchard-fl-27
if ! $X device list 2>/dev/null | grep -q " $P\$"; then $X device create --model "iPhone 16 Pro" --ios 27.2 $P 2>&1 | tail -1; fi
cat > $DEVDIR/launcher.json <<EOF
{"metal":"all","mem_max":"","cpu_quota":"","cpu_weight":"","io_max":"","io_iops":"","jobs":"std","extra_env":"","share_mtlvk":false,"gpu":"auto","scaling":"smooth"}
EOF
$X stop $P >/dev/null 2>&1
echo "start without the GPU environment (as the hub's serve process has it) $(date -Is)"
( unset VK_ADD_DRIVER_FILES MESA_VK_IGNORE_CONFORMANCE_WARNING
  export X86SIM_MTLVK=/root/x86sim/ios26/root/linux/mtlvk/target/release/mtlvk
  $X start $P --wait 1800 2>&1 | tail -1; $X --phone $P wait home 1800 2>&1 | tail -1 )
echo "x86sim gpu from a shell without the ICD:"; $X --phone $P gpu 2>&1 | sed 's/^/   /'
head -2 /root/.local/share/x86sim/var/run-a64-orchard-fl-27/mtlvk.log | sed 's/^/   mtlvk.log: /'
cd /mnt/c/Users/arist/Dev/dev_ios/orchard && . scripts/env.sh >/dev/null 2>&1
ORCHARD_X86SIM=$X python3 - <<'PY'
from orchard import native
from orchard.cli import build_parser
a = build_parser().parse_args(["native", "run", "--os", "27", "--app", "unused.app"])
b = native._backend(a)
print("ios native wants the GPU:", a.gpu, "| env:", {k: v for k, v in b.env.items() if k != "APPIMAGE_EXTRACT_AND_RUN"})
print("final:", native.ensure_renderer(b, a, "orchard-fl-27"))
PY
head -2 /root/.local/share/x86sim/var/run-a64-orchard-fl-27/mtlvk.log | sed 's/^/   mtlvk.log: /'
echo "done $(date -Is)"
