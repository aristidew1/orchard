#!/usr/bin/env python3
"""techdump.py: close the open sheet (swipe down), then open the exercise's technique sheet: every new frame, ms after
the tap and rows changed; then the sheet's own frames on screen for 4 s (the looping exercise video)."""
import time
import vlscreens as v


def dump(label, act, settle=2.0):
    t0, t1, d = v.record(act, settle)
    fr = [f for f in d["frames"] if f["t"] >= t0 - 0.05]
    print(f"== {label}: cmd {1000 * (t1 - t0):.0f} ms, {len(fr)} frames, missed {d['missed']}")
    print("  " + " ".join(f"{1000 * (f['t'] - t0):.0f}:{f['rows']}" for f in fr[:60]))


dump("close (swipe down)", lambda: v.swipe(700, 2300, 250))
time.sleep(1.5)
te = v.ref(r'button "<the exercise's technique button>')
dump("technique open", lambda: v.tap_ref(te))
m = v.measure_cont("technique video", lambda: None, hold=4.0)
print("video:", {k: m.get(k) for k in ("frames", "fps", "interval_ms_p50", "interval_ms_p95", "interval_ms_max", "hitches")})
