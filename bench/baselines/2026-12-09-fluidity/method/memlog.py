"""memlog.py OUT.jsonl [SECONDS]: every 0.25 s, the host's memory-stall counters (/proc/vmstat: direct compaction
stalls, direct reclaim, major faults, swap-ins; /proc/pressure/memory "full" total in us) as JSON lines, to line up
with the phone's frame trace."""
import json
import sys
import time

KEYS = ("compact_stall", "allocstall_movable", "allocstall_normal", "pgmajfault", "pswpin", "pswpout", "pgscan_direct")
out, secs = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 3600
t_end = time.time() + secs
with open(out, "a") as f:
    while time.time() < t_end:
        v = {}
        for line in open("/proc/vmstat"):
            k, _, n = line.partition(" ")
            if k in KEYS:
                v[k] = int(n)
        for line in open("/proc/pressure/memory"):
            if line.startswith("full"):
                v["psi_full_us"] = int(line.split("total=")[1])
        v["t"] = time.time()
        f.write(json.dumps(v) + "\n")
        f.flush()
        time.sleep(0.25)
