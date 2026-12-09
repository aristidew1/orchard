#!/bin/bash
# fl-guard.sh RUN_ID "SIMFB_K=V ..." : the fidelity guard on this work's phone (fl-env.sh: OS, MODE, ROOT, MTLVK_BIN):
# writes <device>/simfb.env, reboots the phone, runs Screens and MetalProbe once (built on Linux, the backend's SDK
# choice), compares them with Apple's ref9-screens and ref10-ios26.
RUN=$1; CONF=$2
. /root/work/flnight/fl-env.sh
W=/root/work/flnight
: > $DEVDIR/simfb.env
for kv in $CONF; do echo "$kv" >> $DEVDIR/simfb.env; done
echo "== $RUN: simfb.env: $(tr '\n' ' ' < $DEVDIR/simfb.env) ROOT=$ROOT OS=$OS MODE=$MODE mtlvk=${MTLVK_BIN:-deployed}"
$W/fl-boot.sh
$W/fl-bench.sh $RUN 1 screens metalprobe
cd /mnt/c/Users/arist/Dev/dev_ios/orchard && . scripts/env.sh >/dev/null 2>&1
for ref in ref9-screens ref10-ios26; do
  ios bench compare bench/results/$RUN --reference bench/results/$ref > /dev/null 2>&1
  python3 - "$RUN" "$ref" <<'PY'
import json, sys
run, ref = sys.argv[1], sys.argv[2]
d = json.load(open(f"bench/results/{run}/comparison-vs-{ref}.json"))
s = d["scores"]
print(ref, "rendering", s["rendering"].get("value"), "|", s["rendering"]["detail"], "| framework", s["framework"].get("value"), "|", s["framework"]["detail"])
rows = ((d.get("apps", {}).get("screens", {}).get("screens") or {}).get("rows") or {})
ss = sorted(((v.get("content") or {}).get("ssim") or 0, k) for k, v in rows.items())
if ss:
    print("   lowest content SSIM:", ss[:4], "| below 0.98:", sum(1 for x, _ in ss if x < 0.98), "of", len(ss))
PY
done
python3 - "$RUN" <<'PY'
import json, sys
run = sys.argv[1]
sc = json.load(open(f"bench/results/{run}/screens/screens.json"))
print("screens shown:", sum(1 for v in sc.values() if v.get("ok")), "of", len(sc), "| crashed:", sum(1 for v in sc.values() if v.get("crashed")))
PY
