#!/usr/bin/env python3
"""idlediff.py RING SECONDS: a still screen's own updates. For SECONDS, every new frame the display publishes: the
rate, the intervals, and the box (device pixels) of the pixels that changed from the previous frame, merged over the
window, plus the most frequent boxes. Tells what animates on a screen nobody touches, and how smoothly."""
import collections
import mmap
import os
import struct
import sys
import time


def main():
    path, secs = sys.argv[1], float(sys.argv[2])
    fd = os.open(path, os.O_RDWR)
    mm = mmap.mmap(fd, os.fstat(fd).st_size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
    os.close(fd)
    _, _, nslots, slot_bytes = struct.unpack_from("<IIII", mm, 0)
    last = struct.unpack_from("<Q", mm, 32)[0]
    prev = None
    times, boxes = [], []
    t_end = time.time() + secs
    want = 0
    while time.time() < t_end:
        now = time.time()
        if now - want > 0.5:
            struct.pack_into("<Q", mm, 48, int(now * 1e9) + 3_000_000_000)
            want = now
        if struct.unpack_from("<Q", mm, 32)[0] != last:
            recs = []
            for k in range(nslots):
                seq, t_ns, w, h, stride, age = struct.unpack_from("<QQIIII", mm, 64 + 32 * k)
                if seq > last:
                    recs.append((seq, k, t_ns, w, h, stride))
            for seq, k, t_ns, w, h, stride in sorted(recs):
                base = 4096 + k * slot_bytes
                cur = bytes(mm[base:base + h * stride])
                if struct.unpack_from("<Q", mm, 64 + 32 * k)[0] != seq:
                    last = seq
                    continue
                last = seq
                if prev is not None and prev[1] == (w, h, stride):
                    p = prev[0]
                    if p == cur:
                        continue   # a repeat: not a new frame on screen
                    y0 = y1 = None
                    x0, x1 = w, -1
                    for y in range(h):
                        a, b = p[y * stride:y * stride + 4 * w], cur[y * stride:y * stride + 4 * w]
                        if a != b:
                            if y0 is None:
                                y0 = y
                            y1 = y
                            # first / last differing pixel in the row (64-pixel chunks, then pixels)
                            for c in range(0, w, 64):
                                if a[4 * c:4 * c + 256] != b[4 * c:4 * c + 256]:
                                    for xx in range(c, min(c + 64, w)):
                                        if a[4 * xx:4 * xx + 4] != b[4 * xx:4 * xx + 4]:
                                            x0 = min(x0, xx)
                                            break
                                    break
                            for c in range((w - 1) // 64 * 64, -1, -64):
                                if a[4 * c:4 * c + 256] != b[4 * c:4 * c + 256]:
                                    for xx in range(min(c + 63, w - 1), c - 1, -1):
                                        if a[4 * xx:4 * xx + 4] != b[4 * xx:4 * xx + 4]:
                                            x1 = max(x1, xx)
                                            break
                                    break
                    if y0 is not None:
                        times.append(t_ns / 1e9)
                        boxes.append((x0 // 30 * 30, y0 // 30 * 30, x1 // 30 * 30, y1 // 30 * 30))
                prev = (cur, (w, h, stride))
        time.sleep(0.001)
    iv = sorted((b - a) * 1000 for a, b in zip(times, times[1:]))
    out = {"new_frames": len(times), "fps": round(len(times) / secs, 1)}
    if iv:
        out.update({"interval_ms_p50": round(iv[len(iv) // 2], 1), "interval_ms_p95": round(iv[int(len(iv) * 0.95)], 1),
                    "interval_ms_max": round(iv[-1], 1), "hitches": sum(1 for v in iv if v > 33.4)})
    if boxes:
        u = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
        out["changed_box_union_px"] = u
        out["changed_box_union_pt"] = tuple(v // 3 for v in u)
        out["top_boxes_pt"] = [(tuple(v // 3 for v in b), n) for b, n in collections.Counter(boxes).most_common(3)]
    print(out)


if __name__ == "__main__":
    main()
