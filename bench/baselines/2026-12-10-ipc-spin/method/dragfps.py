#!/usr/bin/env python3
"""dragfps.py N: N constant-speed drags up and back on the front screen (vlscreens.measure_drag), coordinates only (no
snapshot); prints each drag's frames on screen per second, p95 interval and hitches, then the medians."""
import statistics
import sys
import time

import vlscreens as v

n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
ups, downs = [], []
for i in range(n):
    u = v.measure_drag("up", 2200, 700)
    time.sleep(2.5)
    d = v.measure_drag("down", 800, 2150)
    time.sleep(2.5)
    ups.append(u)
    downs.append(d)
    print(f"  drag {i + 1}: up fps={u.get('fps')} p95={u.get('interval_ms_p95')} hitches={u.get('hitches')} | "
          f"down fps={d.get('fps')} p95={d.get('interval_ms_p95')} hitches={d.get('hitches')}", flush=True)
med = lambda xs, k: round(statistics.median(m[k] for m in xs if m.get(k) is not None), 1)  # noqa: E731
print(f"  median: up {med(ups, 'fps')} fps ({med(ups, 'hitches')} hitches), down {med(downs, 'fps')} fps "
      f"({med(downs, 'hitches')} hitches)")
v.x("tap", str(v.W // 2), "30")
