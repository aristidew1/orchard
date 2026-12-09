#!/usr/bin/env python3
"""abtest.py OUT.json: what makes VieLift's Home scroll slow, with iOS's own accessibility switches and no code change.
Arms, in A/B/C/A/B/C order: base, Reduce Motion (VieMotion.reduced: the breathing dots and other TimelineViews
stop), Reduce Transparency (glass and materials drawn opaque). Each arm: the switch set, VieLift relaunched (every view
reads the switch afresh), then on Home at the top: 3 s untouched (frames on screen, the app's and backboardd's CPU),
then 3 constant-speed drags up and down (vlscreens.measure_drag)."""
import json
import os
import re
import sys
import time

import vlscreens as v

BID = os.environ["VIELIFT_BID"]
ARMS = {"base": ("disabled", "disabled"), "reduce_motion": ("enabled", "disabled"),
        "reduce_transparency": ("disabled", "enabled"), "both": ("enabled", "enabled")}
PICK = os.environ.get("ARMS", "base,reduce_motion,reduce_transparency").split(",")


def cpu(names=("backboardd", "VieLift")):
    out = v.x("ps", "--sort", "cpu")[1]
    got = {}
    for ln in out.splitlines():
        f = ln.split()
        if len(f) > 8 and f[8] in names:
            got[f[8]] = int(f[5])
    return got


def arm(name, results, rnd):
    rm, rt = ARMS[name]
    v.x("ui", "reduce_motion", rm)
    v.x("ui", "reduce_transparency", rt)
    v.x("terminate", BID)
    time.sleep(1)
    v.x("launch", BID)
    time.sleep(9)
    v.go_tab("Home")
    v.to_top()
    time.sleep(2)
    smp = v.ring.RingSampler(v.RING).start()
    time.sleep(3.0)
    frames = smp.stop()
    idle = v.ring.display_metrics(frames)
    c = cpu()
    results.append({"name": f"{name} idle", "kind": "continuous", "round": rnd, "cpu": c, **idle})
    print(f"  {name:20s} idle fps={idle.get('fps')} cpu={c}", flush=True)
    for i in range(3):
        v.run(f"{name} drag up", results, rnd, lambda: v.measure_drag(f"{name} drag up", 2200, 700))
        time.sleep(2.5)
        v.run(f"{name} drag down", results, rnd, lambda: v.measure_drag(f"{name} drag down", 800, 2150))
        time.sleep(2.5)
    v.to_top()


def main():
    out = sys.argv[1]
    results = []
    try:
        for rnd in (1, 2):
            for name in PICK:
                print(f"== {name} round {rnd} {time.strftime('%H:%M:%S')} load {open('/proc/loadavg').read().split()[0]}", flush=True)
                arm(name, results, rnd)
    finally:
        v.x("ui", "reduce_motion", "disabled")
        v.x("ui", "reduce_transparency", "disabled")
    summ = v.summary(results)
    print("== summary")
    for s in summ:
        print("  " + " ".join(f"{k}={val}" for k, val in s.items()))
    json.dump({"phone": v.P, "results": results, "summary": summ}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
