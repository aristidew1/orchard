"""simtrace.py TRACE [SECONDS] [--json OUT]: the patched simfb's present trace (SIMFB_TRACE=1, <ring>.trace): per
present the render server's SwapBegin, the end of its backpressure wait, SwapSubmit, the GPU work done, the publish
start and end. Prints the breakdown over the last SECONDS (default 5) of records, or with --watch S over the next S
seconds (reads the trace twice)."""
import json
import mmap
import os
import struct
import sys
import time

REC = struct.Struct("<QQQQQQQII")   # seq tb tbd ts tr tp0 tp1 flags copy_us
HDR = 64


def read(path):
    with open(path, "rb") as f:
        m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    magic, ver, nrec, recsize = struct.unpack_from("<IIII", m, 0)
    n = struct.unpack_from("<Q", m, 16)[0]
    recs = []
    for i in range(max(0, n - nrec), n):
        recs.append(REC.unpack_from(m, HDR + (i % nrec) * recsize))
    return n, recs


def pct(xs, p):
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * p / 100
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summary(recs, t0=None, t1=None):
    pub = [r for r in recs if r[7] in (0, 2) and r[5] and (t0 is None or r[5] / 1e9 >= t0) and (t1 is None or r[5] / 1e9 <= t1)]
    drop = [r for r in recs if r[7] == 1 and (t0 is None or r[3] / 1e9 >= t0) and (t1 is None or r[3] / 1e9 <= t1)]
    ms = lambda a, b: (b - a) / 1e6   # noqa: E731
    cols = {
        "begin_wait": [ms(r[1], r[2]) for r in pub],
        "encode": [ms(r[2], r[3]) for r in pub],
        "gpu": [ms(r[3], r[4]) for r in pub if r[4]],
        "vsync_hold": [ms(r[4], r[5]) for r in pub if r[4]],
        "copy": [ms(r[5], r[6]) for r in pub],
        "memcpy": [r[8] / 1000 for r in pub if r[7] == 0],
        "submit_to_pub": [ms(r[3], r[6]) for r in pub],
        "begin_to_pub": [ms(r[1], r[6]) for r in pub],
    }
    new = [r for r in pub if r[7] == 0]
    iv = [ms(a[6], b[6]) for a, b in zip(new, new[1:])]
    bi = [ms(a[1], b[1]) for a, b in zip(pub, pub[1:])]
    out = {"published": len(new), "repeats": len(pub) - len(new), "dropped": len(drop)}
    if new and len(new) > 1:
        span = (new[-1][6] - new[0][6]) / 1e9
        out["fps"] = round((len(new) - 1) / span, 2) if span else None
    for k, v in list(cols.items()) + [("pub_interval", iv), ("begin_interval", bi)]:
        if v:
            out[k] = {"p50": round(pct(v, 50), 2), "p95": round(pct(v, 95), 2), "p99": round(pct(v, 99), 2),
                      "max": round(max(v), 2), "avg": round(sum(v) / len(v), 2)}
    return out


def main():
    a = sys.argv[1:]
    path = a[0]
    secs = 5.0
    watch = None
    out = None
    i = 1
    while i < len(a):
        if a[i] == "--watch":
            watch = float(a[i + 1]); i += 2
        elif a[i] == "--json":
            out = a[i + 1]; i += 2
        else:
            secs = float(a[i]); i += 1
    if watch:
        t0 = time.time()
        time.sleep(watch)
        t1 = time.time()
        n, recs = read(path)
        s = summary(recs, t0, t1)
    else:
        n, recs = read(path)
        last = max((r[6] for r in recs if r[6]), default=0) / 1e9
        s = summary(recs, last - secs, last + 1)
    s["records_total"] = n
    print(json.dumps(s, indent=1))
    if out:
        json.dump({"summary": s, "records": recs}, open(out, "w"))


if __name__ == "__main__":
    main()
