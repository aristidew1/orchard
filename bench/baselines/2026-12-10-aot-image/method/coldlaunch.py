#!/usr/bin/env python3
"""coldlaunch.py OUT.json [N]: N cold launches of each app (terminated first): the frames the screen published in the
10 s after the launch command (the first and the last that changed 1000+ rows: the launch animation's start and the
moment the screen settles), then the app's own translation work so far (the translator's memlog on SIGUSR1: blocks
translated live, seconds spent translating). APPS: "bundle_id:process_name,..." (default Settings)."""
import glob
import json
import os
import re
import subprocess
import sys
import time

import vlscreens as v

LOGDIR = f"/root/.cache/x86sim/a64prefix-{v.P}/private/var/tmp/x86sim-a64"
apps = [a.split(":") for a in os.environ.get("APPS", "com.apple.Preferences:Preferences").split(",")]
out = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 3
res = []


def memlog(proc):
    subprocess.run(["pkill", "-USR1", "-x", proc[:15]])
    time.sleep(2.0)
    logs = sorted(glob.glob(f"{LOGDIR}/{proc}.*.log"), key=os.path.getmtime)
    if not logs:
        return {}
    txt = open(logs[-1], errors="replace").read()
    img = re.findall(r"jitcache: loaded (\d+) blocks", txt)
    m = re.findall(r"memlog: shared blocks (\d+) .*? code ([\d.]+) MB translate ([\d.]+)s", txt)
    if not m:
        return {}
    blocks, code, tr = m[-1]
    loaded = int(img[-1]) if img else 0
    return {"image_blocks": loaded, "live_blocks": int(blocks) - loaded, "code_mb": float(code), "translate_s": float(tr)}


for bid, proc in apps:
    for i in range(n):
        v.x("terminate", bid)
        time.sleep(2.5)
        t0, t1, d = v.record(lambda: v.x("launch", bid), 10.0)
        big = [f for f in d["frames"] if f["t"] >= t0 and f["rows"] >= v.BIG]
        m = {"app": proc, "run": i + 1, "cmd_s": round(t1 - t0, 2),
             "first_big_ms": round((big[0]["t"] - t0) * 1000) if big else None,
             "last_big_ms": round((big[-1]["t"] - t0) * 1000) if big else None, "big_frames": len(big)}
        m.update(memlog(proc))
        res.append(m)
        print("  " + " ".join(f"{k}={val}" for k, val in m.items()), flush=True)
json.dump(res, open(out, "w"), indent=1)
