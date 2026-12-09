#!/usr/bin/env python3
"""pushdump.py: one push (General) and one pop in Apple's Settings, every new frame: ms after the tap, rows changed."""
import time
import vlscreens as v


def dump(label, act, settle=1.8):
    t0, t1, d = v.record(act, settle)
    fr = [f for f in d["frames"] if f["t"] >= t0 - 0.05]
    print(f"== {label}: cmd {1000 * (t1 - t0):.0f} ms, {len(fr)} frames, missed {d['missed']}")
    print("  " + " ".join(f"{1000 * (f['t'] - t0):.0f}:{f['rows']}" for f in fr))


g = v.ref(r'"General"')
dump("push General", lambda: v.tap_ref(g))
time.sleep(0.5)
b = v.ref(r'button "(Back|Settings)"')
dump("pop", lambda: v.tap_ref(b))
