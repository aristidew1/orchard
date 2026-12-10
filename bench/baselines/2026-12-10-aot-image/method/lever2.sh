#!/bin/bash
# APP_ID: the private app's bundle id (not recorded here).
# lever2.sh: the iOS 27.2 AOT image rebuilt in full (x86sim aot build --full) after incremental updates had evicted
# UIKitCore, SwiftUI, Foundation, ... for app chunks; then orchard-fl-27 booted alone and the same cold launches as
# before (accessibility turned on first by one snapshot, as in the "before" run, which followed transab.py).
export APPIMAGE_EXTRACT_AND_RUN=1
J=/root/.cache/x86sim/jc-24B8117
X=/root/x86sim/x27
echo "== stop every phone"
X86SIM_SCRATCH=/root/work/metal-scratch /root/x86sim/ios26/x26 stop orchard-fl-26 2>&1 | tail -1
/root/x86sim/ios26/x26 stop orchard-fl-26 2>&1 | tail -1
$X stop orchard-fl-27 2>&1 | tail -1
mkdir -p /root/work/ipc/lever2
cp $J/aot/manifest.json /root/work/ipc/lever2/manifest-before.json
X86SIM_A64_JITCACHE_DIR=$J $X aot status > /root/work/ipc/lever2/status-before.txt 2>&1
echo "== full build $(date +%T)"
X86SIM_A64_JITCACHE_DIR=$J nice $X aot build --full --workers 6 2>&1 | grep -vE "^\[running\]" | tail -15
echo "== built $(date +%T)"
X86SIM_A64_JITCACHE_DIR=$J $X aot status > /root/work/ipc/lever2/status-after.txt 2>&1; head -6 /root/work/ipc/lever2/status-after.txt
cp $J/aot/manifest.json /root/work/ipc/lever2/manifest-after.json
python3 - <<'EOF'
import json
for tag in ("before", "after"):
    m = json.load(open(f"/root/work/ipc/lever2/manifest-{tag}.json"))
    c = m["chunks"]
    def st(n):
        r = c.get(n) or {}
        return r.get("state")
    keys = ["/System/Library/PrivateFrameworks/UIKitCore.framework/UIKitCore", "/System/Library/Frameworks/SwiftUI.framework/SwiftUI",
            "/System/Library/Frameworks/SwiftUICore.framework/SwiftUICore", "/System/Library/Frameworks/Foundation.framework/Foundation",
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation", "/System/Library/Frameworks/QuartzCore.framework/QuartzCore"]
    built = [r for r in c.values() if r.get("state") in ("built", "truncated")]
    print(tag, "built chunks", len(built), "MB", round(sum(r.get("bytes", 0) for r in built) / 2**20),
          "image", m.get("image", {}).get("blocks"), "blocks;", {k.rsplit("/", 1)[1]: st(k) for k in keys})
EOF
echo "== boot orchard-fl-27 $(date +%T)"
export OS=27 MODE=gpu ROOT=deployed SETTLE=30
timeout 560 bash /root/work/flnight/fl-boot.sh 2>&1 | grep -E "home after|boot done|rror" | head -5
$X --phone orchard-fl-27 snapshot >/dev/null 2>&1
grep -h "jitcache: loaded" /root/.cache/x86sim/a64prefix-orchard-fl-27/private/var/tmp/x86sim-a64/SpringBoard.*.log 2>/dev/null | tail -1
echo "== lever 2 after: cold launches"
(cd /root/work/vlscreens && OSV=27 APPS=$APP_ID:VieLift,com.apple.Preferences:Preferences python3 coldlaunch.py /root/work/ipc/cold-after.json 3)
echo "== drags after (spins on), VieLift"
APP=$APP_ID /root/work/ipc/ab.sh /root/work/ipc/lever2/drag 100:60 100:60
echo "== lever2 done $(date +%T)"
