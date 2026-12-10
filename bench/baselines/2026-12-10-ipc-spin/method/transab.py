#!/usr/bin/env python3
# Published copy: the private app's labels are replaced with <...> placeholders (tabs and views keep generic names).
"""transab.py OUT.json [ARM...]: transitions with the IPC spins set live per arm (ARM = DS:IP microseconds, default
0:0 100:60 100:60 0:0), measured as in vlscreens.measure (tap -> first frame changing 1000+ rows; frames in the next
350 ms). Per arm, 2 rounds of: Apple's Settings push General / pop; the app's (APP env, private: names generic here)
full-screen editor open / close and two view switches. Uses x86sim's snapshot (the accessibility runtime is on in
every arm alike)."""
import json
import os
import statistics
import sys
import time

import vlscreens as v

APP = os.environ["APP"]
DS = f"/root/.local/share/x86sim/var/run-a64-{v.P}/darlingserver-spin-us"
IP = "/root/.cache/x86sim/a64-ipcspin-us"
out = sys.argv[1]
arms = sys.argv[2:] or ["0:0", "100:60", "100:60", "0:0"]
results = []


def setarm(a):
    ds, ip = a.split(":")
    open(DS, "w").write(ds + "\n")
    open(IP, "w").write(ip + "\n")
    time.sleep(2.5)


def rec(arm, m):
    m["arm"] = arm
    results.append(m)
    print(f"  {arm:7s} {m['name']:22s} latency={m.get('latency_ms')} anim_fps={m.get('anim_fps')} "
          f"max={m.get('anim_max_ms')}", flush=True)


def settings(arm):
    v.x("launch", "com.apple.Preferences")
    time.sleep(2.5)
    for _ in range(2):
        b = v.ref(r'button "(Back|Settings)"')
        if not b:
            break
        v.tap_ref(b)
        time.sleep(1.2)
    g = v.ref(r'"General"')
    if g:
        rec(arm, v.measure("settings push", lambda: v.tap_ref(g)))
        b = v.ref(r'button "(Back|Settings)"')
        if b:
            rec(arm, v.measure("settings pop", lambda: v.tap_ref(b)))


def app(arm):
    v.x("launch", APP)
    time.sleep(2.5)
    v.go_tab("Programs")
    r = v.ref(r'button "<the active program's card>"')
    if r:
        rec(arm, v.measure("app editor open", lambda: v.tap_ref(r)))
        time.sleep(0.8)
        rec(arm, v.measure("app editor close", lambda: v.x("tap", "112", "300")))
        time.sleep(1.0)
    v.go_tab("Stats")
    for i, name in enumerate(("Calendar", "Records")):
        s = v.ref(rf'button "{name}"')
        if s:
            rec(arm, v.measure(f"app view switch {i + 1}", lambda s=s: v.tap_ref(s)))
            time.sleep(0.6)
    o = v.ref(r'button "Overview"')
    if o:
        v.tap_ref(o)
        time.sleep(0.6)


for arm in arms:
    setarm(arm)
    print(f"== arm {arm} {time.strftime('%H:%M:%S')} load {open('/proc/loadavg').read().split()[0]}", flush=True)
    for _ in range(2):
        settings(arm)
        app(arm)
setarm("100:60")
print("== medians per arm (latency ms / animation fps)")
names = sorted({m["name"] for m in results})
for a in sorted(set(arms)):
    for n in names:
        ms = [m for m in results if m["arm"] == a and m["name"] == n and m.get("latency_ms") is not None]
        if ms:
            lat = statistics.median(m["latency_ms"] for m in ms)
            fps = statistics.median(m["anim_fps"] for m in ms)
            print(f"  {a:7s} {n:22s} n={len(ms)} latency={lat:.0f} anim_fps={fps:.1f}")
json.dump({"phone": v.P, "arms": arms, "results": results}, open(out, "w"), indent=1)
