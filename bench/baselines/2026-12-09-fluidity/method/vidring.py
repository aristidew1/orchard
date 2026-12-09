"""vidring.py RING SECONDS OUT.json: the frame numbers a phone's display published while vlnum.mp4 plays (AVRepro).

vlnum.mp4 is VieLift's intro (1080x2400, 60 fps, H.264 High, one slice) with its frame number drawn as 10 white boxes
(bit k at video x = 60 + 96k .. +80, y = 200..280) on a black bar. AVRepro shows it aspect-fill on the 1206x2622 screen:
scale 1206/1080 = 1.1167, 29 px cropped at the top. For each published frame of the ring: its publish time, age and the
frame number read from the boxes' centres (luma over 128 = 1). Prints the summary: distinct video frames shown, per
second, the gaps in frame numbers (frames never shown), repeated numbers, intervals between new numbers."""
import json
import mmap
import os
import struct
import sys
import time

S = 1206 / 1080
PTS = [(round((100 + 96 * k) * S), round(240 * S - 29)) for k in range(10)]
REF_BLACK = (round(1050 * S), round(240 * S - 29))   # inside the bar, right of the boxes


def main():
    ring, secs, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
    fd = os.open(ring, os.O_RDWR)
    mm = mmap.mmap(fd, os.fstat(fd).st_size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
    os.close(fd)
    magic, ver, nslots, slot_bytes = struct.unpack_from("<IIII", mm, 0)
    last = struct.unpack_from("<Q", mm, 32)[0]
    last_slot = struct.unpack_from("<I", mm, 40)[0]
    frames = []
    t_end = time.time() + secs
    last_want = 0
    while time.time() < t_end:
        now = time.time()
        if now - last_want > 0.5:
            struct.pack_into("<Q", mm, 48, int(now * 1e9) + 3_000_000_000)
            last_want = now
        if struct.unpack_from("<Q", mm, 32)[0] != last:
            recs = []
            for k in range(nslots):
                seq, t_ns, w, h, stride, age = struct.unpack_from("<QQIIII", mm, 64 + 32 * k)
                if seq > last:
                    recs.append((seq, k, t_ns, w, h, stride, age))
            for seq, k, t_ns, w, h, stride, age in sorted(recs):
                base = 4096 + k * slot_bytes
                bits, lum = 0, []
                for i, (x, y) in enumerate(PTS):
                    off = base + y * stride + 4 * x
                    b, g, r = mm[off], mm[off + 1], mm[off + 2]
                    l = (r * 299 + g * 587 + b * 114) // 1000
                    lum.append(l)
                    if l > 128:
                        bits |= 1 << i
                x, y = REF_BLACK
                off = base + y * stride + 4 * x
                ref = (mm[off + 2] * 299 + mm[off + 1] * 587 + mm[off] * 114) // 1000
                ok = struct.unpack_from("<Q", mm, 64 + 32 * k)[0] == seq
                frames.append({"seq": seq, "t": t_ns / 1e9, "age_ms": age / 1000, "n": bits if ok else None,
                               "repeat": k == last_slot, "ref": ref, "lmin": min(lum), "lmax": max(lum)})
                last, last_slot = seq, k
        time.sleep(0.0005)
    new = [f for f in frames if not f["repeat"] and f["n"] is not None]
    nums = [f["n"] for f in new]
    distinct = sorted(set(nums))
    summ = {"published": len(new), "distinct_numbers": len(distinct)}
    if len(new) > 1:
        span = new[-1]["t"] - new[0]["t"]
        summ["published_fps"] = round((len(new) - 1) / span, 2)
        # video frames per second actually shown: distinct numbers over the time from the first to the last
        firsts = {}
        for f in new:
            firsts.setdefault(f["n"], f["t"])
        order = sorted(firsts.items(), key=lambda kv: kv[1])
        if len(order) > 1:
            summ["video_frames_shown_per_s"] = round((len(order) - 1) / (order[-1][1] - order[0][1]), 2)
            summ["first_number"], summ["last_number"] = order[0][0], order[-1][0]
            skipped = [b[0] - a[0] - 1 for a, b in zip(order, order[1:]) if b[0] > a[0]]
            summ["numbers_skipped"] = sum(skipped)
            summ["skips_over_1"] = sum(1 for s in skipped if s > 0)
            summ["backwards"] = sum(1 for a, b in zip(order, order[1:]) if b[0] < a[0])
            iv = sorted((b[1] - a[1]) * 1000 for a, b in zip(order, order[1:]))
            summ["new_number_interval_ms_p50"] = round(iv[len(iv) // 2], 1)
            summ["new_number_interval_ms_p95"] = round(iv[int(len(iv) * 0.95)], 1)
            summ["new_number_interval_ms_max"] = round(iv[-1], 1)
            # lateness: frame n is due at (n - n0) / 60 s after frame n0 was shown
            n0, t0 = order[0]
            late = [(t - t0) - (n - n0) / 60 for n, t in order]
            summ["lateness_ms_end"] = round(late[-1] * 1000, 1)
        summ["age_ms_p50"] = sorted(f["age_ms"] for f in new)[len(new) // 2]
    print(json.dumps(summ, indent=1))
    json.dump({"summary": summ, "frames": frames}, open(out, "w"))


if __name__ == "__main__":
    main()
