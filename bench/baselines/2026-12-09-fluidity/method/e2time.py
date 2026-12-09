"""When did mtlvk's first-use waits happen? Pairs each 'mtlvk metrics:' line of an E2 arm's mtlvk.log with the
SIGUSR1 sent just before it (the .usr1 file: epoch seconds and the log's line count at the signal) and prints the
counters' increments per interval that had any."""
import re
import sys
from datetime import datetime

log, usr1 = sys.argv[1], sys.argv[2]
sig = [(float(t), int(n)) for t, n in (l.split() for l in open(usr1) if l.strip())]
keys = ("pipelines_created", "pipeline_creation_nanos", "first_use_waits", "first_use_wait_nanos", "translations",
        "translations_loaded", "translation_nanos")
rows = []
for i, line in enumerate(open(log, errors="replace"), 1):
    if line.startswith("mtlvk metrics:"):
        vals = {k: int(m.group(1)) for k in keys for m in [re.search(rf"\b{k}: (\d+)", line)] if m}
        t = max((s for s in sig if s[1] < i), default=(None, 0))[0]
        rows.append((t, vals))
prev = None
seen_t = set()
for t, v in rows:
    if t in seen_t:          # one line per connection per signal: keep the first
        continue
    seen_t.add(t)
    if prev is not None:
        d = {k: v.get(k, 0) - prev.get(k, 0) for k in keys}
        if any(d.values()):
            ts = datetime.fromtimestamp(t).strftime("%H:%M:%S") if t else "?"
            print(f"{ts}  pipelines +{d['pipelines_created']} ({d['pipeline_creation_nanos']/1e6:.0f} ms)  "
                  f"first-use waits +{d['first_use_waits']} ({d['first_use_wait_nanos']/1e6:.0f} ms)  "
                  f"translations +{d['translations']} new ({d['translation_nanos']/1e6:.0f} ms), +{d['translations_loaded']} from disk")
    else:
        ts = datetime.fromtimestamp(t).strftime("%H:%M:%S") if t else "?"
        print(f"{ts}  first snapshot: {v}")
    prev = v
