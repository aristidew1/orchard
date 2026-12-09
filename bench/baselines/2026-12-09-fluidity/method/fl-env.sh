# fl-env.sh: source with OS=26|27, MODE=gpu|cpu, ROOT=deployed|private. Tonight's fluidity work on the phones
# orchard-fl-26 / orchard-fl-27. ROOT=deployed: the wrappers x26 / x27 (deployed launcher, data root
# /root/x86sim/ios26/root); ROOT=private: the same with this work's data root (/root/work/flnight/root: host/simfb
# replaced), wrappers xf26 / xf27.
OS=${OS:-26}; MODE=${MODE:-gpu}; ROOT=${ROOT:-deployed}
W=/root/work/flnight
# iOS 26.5 needs the private Darling tree's translator (x26: X86SIM_PREFIX); 27.2 the installed one (x27)
if [ "$ROOT" = private ]; then X=$W/xf$OS; elif [ "$OS" = 26 ]; then X=/root/x86sim/ios26/x26; else X=/root/x86sim/x27; fi
P=orchard-fl-$OS
DEVDIR=/root/.local/share/x86sim/var/device-a64-orchard-fl-$OS
RUNDIR=/root/.local/share/x86sim/var/run-a64-orchard-fl-$OS
unset VK_ADD_DRIVER_FILES MESA_VK_IGNORE_CONFORMANCE_WARNING X86SIM_MTLVK
if [ "$MODE" = gpu ]; then
  export VK_ADD_DRIVER_FILES=${DZN_ICD:-/opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json}
  export MESA_VK_IGNORE_CONFORMANCE_WARNING=1
  export X86SIM_MTLVK=${MTLVK_BIN:-/root/x86sim/deploy/bin/mtlvk}
fi
export OS MODE ROOT W X P DEVDIR RUNDIR
