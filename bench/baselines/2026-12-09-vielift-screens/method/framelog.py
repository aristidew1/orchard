#!/usr/bin/env python3
"""framelog.py RING SECONDS OUT.json: every new frame a phone's display publishes for SECONDS (x86sim's frame ring):
its publish time, age, and how many pixel rows changed from the previous frame (with the first and last one). A
transition or a scroll changes most rows; a small looping animation (a breathing dot) a few dozen. Frames the
reader could not copy before simfb reused their slot are counted as missed (their rows unknown)."""
import json
import mmap
import os
import struct
import sys
import time


def main():
    path, secs, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
    fd = os.open(path, os.O_RDWR)
    mm = mmap.mmap(fd, os.fstat(fd).st_size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
    os.close(fd)
    _, _, nslots, slot_bytes = struct.unpack_from("<IIII", mm, 0)
    last = struct.unpack_from("<Q", mm, 32)[0]
    prev = None
    frames, missed, seq_gaps, prev_seq = [], 0, 0, last
    t_start = time.time()
    t_end = t_start + secs
    want = 0
    while time.time() < t_end:
        now = time.time()
        if now - want > 0.5:
            struct.pack_into("<Q", mm, 48, int(now * 1e9) + 3_000_000_000)
            want = now
        if struct.unpack_from("<Q", mm, 32)[0] == last:
            time.sleep(0.0005)
            continue
        recs = []
        for k in range(nslots):
            seq, t_ns, w, h, stride, age = struct.unpack_from("<QQIIII", mm, 64 + 32 * k)
            if seq > last:
                recs.append((seq, k, t_ns, w, h, stride, age))
        for seq, k, t_ns, w, h, stride, age in sorted(recs):
            seq_gaps += max(0, seq - prev_seq - 1)   # publishes overwritten before this reader saw them
            prev_seq = seq
            base = 4096 + k * slot_bytes
            cur = mm[base:base + h * stride]
            if struct.unpack_from("<Q", mm, 64 + 32 * k)[0] != seq:   # the slot was reused while copying
                missed += 1
                last = seq
                prev = None
                continue
            last = seq
            if prev is not None and len(prev) == len(cur):
                if prev == cur:
                    continue   # a repeated present, not a new frame on screen
                rows = [y for y in range(0, h) if prev[y * stride:(y + 1) * stride] != cur[y * stride:(y + 1) * stride]]
                frames.append({"t": t_ns / 1e9, "age_ms": age / 1000, "rows": len(rows),
                               "y0": rows[0] if rows else None, "y1": rows[-1] if rows else None})
            prev = cur
    json.dump({"t_start": t_start, "seconds": secs, "missed": missed + seq_gaps, "frames": frames}, open(out, "w"))


if __name__ == "__main__":
    main()
