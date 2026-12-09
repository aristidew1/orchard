"""tracewin.py RUN TRACE.bin: the simfb present trace (tracedump.py) over each fluidity launch's measured window
(fluidity.json's measure_wall + the app's 5 s): where each published frame's time went, per scenario launch."""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, "/root/work/flnight")
from simtrace import REC, summary  # noqa: E402

run, binf = sys.argv[1], sys.argv[2]
d = json.loads((Path("/mnt/c/Users/arist/Dev/dev_ios/orchard/bench/results") / run / "fluidity" / "fluidity.json").read_text())
data = Path(binf).read_bytes()
recs = [REC.unpack_from(data, i) for i in range(0, len(data) - 63, 64)]
for r in d["runs"]:
    mw = r.get("measure_wall")
    if not mw:
        continue
    s = summary(recs, mw, mw + 5)
    keys = ("begin_wait", "encode", "gpu", "vsync_hold", "copy", "memcpy", "submit_to_pub", "pub_interval", "begin_interval")
    print(f"{r['scenario']:15s} fps {s.get('fps')} published {s['published']} dropped {s['dropped']} repeats {s['repeats']}")
    for k in keys:
        if k in s:
            v = s[k]
            print(f"    {k:14s} avg {v['avg']:6.2f} p50 {v['p50']:6.2f} p95 {v['p95']:6.2f} p99 {v['p99']:6.2f} max {v['max']:7.2f}")
