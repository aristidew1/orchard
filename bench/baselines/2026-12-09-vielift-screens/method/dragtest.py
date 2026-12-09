#!/usr/bin/env python3
"""dragtest.py N: a constant-speed drag (500 pt in 1.5 s, then back 450 pt) on the front app, N times, its frames on
screen during the finger's movement read two ways: orchard's RingSampler alone (light: no pixel reads), and with
framelog.py running (copies and compares every frame), to see whether the heavier reader changes the result."""
import subprocess
import sys
import time

import vlscreens as v


def drag(y1, y2, ms):
    t0 = time.time()
    v.x("swipe", str(v.W // 2), str(y1), str(v.W // 2), str(y2), str(ms))
    return t0, time.time()


def one(label, heavy):
    p = subprocess.Popen(["python3", v.FL, str(v.RING), "2.6", v.TMP]) if heavy else None
    s = v.ring.RingSampler(v.RING).start()
    time.sleep(0.3)
    t0, t1 = drag(2200, 700, 1500)
    time.sleep(0.6)
    frames = s.stop()
    if p:
        p.wait()
    m = v.ring.display_metrics(frames, t0 + 0.25, t1 - 0.1)
    print(f"  {label:6s} up   cmd {t1 - t0:.2f}s " + " ".join(f"{k}={m.get(k)}" for k in
          ("frames", "fps", "interval_ms_p50", "interval_ms_p95", "interval_ms_max", "hitches")), flush=True)
    time.sleep(1.0)
    drag(800, 2150, 1500)
    time.sleep(1.5)
    return m


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    for i in range(n):
        one("light", False)
        one("heavy", True)


if __name__ == "__main__":
    main()
