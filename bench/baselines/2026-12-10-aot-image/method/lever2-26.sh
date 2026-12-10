#!/bin/bash
# lever2-26.sh: iOS 26.5's AOT image (jc-23F77, also emptied of UIKitCore / SwiftUI by app installs) rebuilt in full by
# the launcher with aot-app-heat.diff (apps compete by heat), for orchard-fl-26's device; cold launches of Settings
# before and after, then Settings drags with the IPC spins on (ab.sh of 2026-12-10-ipc-spin).
export APPIMAGE_EXTRACT_AND_RUN=1
J=/root/.cache/x86sim/jc-23F77
X=/root/x86sim/ios26/x26
D=/root/.local/share/x86sim/var/device-a64-orchard-fl-26
C=$(dirname "$0")/composition.py   # (ran from a scratch copy of this directory)
O=/root/work/ipc/lever2-26; mkdir -p $O
boot() {
    (export OS=26 MODE=gpu ROOT=deployed SETTLE=40; timeout 560 bash /root/work/flnight/fl-boot.sh 2>&1 | grep -E "home after|boot done|rror" | head -4)
    $X --phone orchard-fl-26 snapshot >/dev/null 2>&1
}
echo "== stop the iOS 27.2 phone, boot orchard-fl-26 $(date +%T)"
/root/x86sim/x27 stop orchard-fl-27 2>&1 | tail -1
boot
echo "== before: cold launches"
(cd /root/work/vlscreens && OSV=26 APPS=com.apple.Preferences:Preferences python3 coldlaunch.py $O/cold-before.json 3)
$X stop orchard-fl-26 2>&1 | tail -1
cp $J/aot/manifest.json $O/manifest-before.json
echo "== full build (device orchard-fl-26) $(date +%T)"
nice $X aot --jc $J --device $D build --full --workers 6 2>&1 | grep -vE "^\[(running|building)\]" | tail -6
cp $J/aot/manifest.json $O/manifest-after.json
python3 $C $O/manifest-before.json $O/manifest-after.json | tee $O/composition.txt
$X aot --jc $J --device $D status 2>&1 | sed -n 3,5p
echo "== after: boot, cold launches $(date +%T)"
boot
grep -h "jitcache: loaded" /root/.cache/x86sim/a64prefix-orchard-fl-26/private/var/tmp/x86sim-a64/SpringBoard.*.log 2>/dev/null | tail -1
(cd /root/work/vlscreens && OSV=26 APPS=com.apple.Preferences:Preferences python3 coldlaunch.py $O/cold-after.json 3)
echo "== Settings drags after, off / on / on / off"
OSV=26 APP=com.apple.Preferences /root/work/ipc/ab.sh $O/drag 0:0 100:60 100:60 0:0 2>&1 | grep -E "median|rror"
echo "== lever2-26 done $(date +%T)"
