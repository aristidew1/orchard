"""ringchange.py RING SECONDS OUT.json [PNGDIR]: content changes of a phone's display while an app plays a video that
carries no frame number (VieLift's welcome screen). Every frame the display publishes to its ring (simfb) gets a
signature: the pixels of a 24-pixel grid over the whole screen below the status bar (y >= 160). A frame whose
signature differs from the previous one is a content change. Prints per-second counts of changes and the longest
intervals without one; with PNGDIR, writes the first frame after each whole second (1/3 scale) to look at."""
import json
import mmap
import os
import struct
import sys
import time
import zlib


def png(path, w, h, rows):
    raw = b"".join(b"\x00" + r for r in rows)
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def main():
    ring, secs, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
    pngdir = sys.argv[4] if len(sys.argv) > 4 else None
    if pngdir:
        os.makedirs(pngdir, exist_ok=True)
    fd = os.open(ring, os.O_RDWR)
    mm = mmap.mmap(fd, os.fstat(fd).st_size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
    os.close(fd)
    magic, ver, nslots, slot_bytes = struct.unpack_from("<IIII", mm, 0)
    last = struct.unpack_from("<Q", mm, 32)[0]
    frames = []
    prev_sig = None
    t_start = time.time()
    t_end = t_start + secs
    last_want = 0
    next_png = 0
    while time.time() < t_end:
        now = time.time()
        if now - last_want > 0.5:
            struct.pack_into("<Q", mm, 48, int(now * 1e9) + 3_000_000_000)  # keep the display publishing
            last_want = now
        if struct.unpack_from("<Q", mm, 32)[0] != last:
            recs = []
            for k in range(nslots):
                seq, t_ns, w, h, stride, age = struct.unpack_from("<QQIIII", mm, 64 + 32 * k)
                if seq > last:
                    recs.append((seq, k, t_ns, w, h, stride, age))
            for seq, k, t_ns, w, h, stride, age in sorted(recs):
                base = 4096 + k * slot_bytes
                sig = bytearray()
                for y in range(160, h, 24):
                    row = base + y * stride
                    for x in range(12, w, 24):
                        o = row + 4 * x
                        sig += mm[o:o + 3]
                ok = struct.unpack_from("<Q", mm, 64 + 32 * k)[0] == seq   # the slot was not reused meanwhile
                if not ok:
                    continue
                sig = bytes(sig)
                changed = sig != prev_sig
                prev_sig = sig
                t = t_ns / 1e9
                frames.append({"seq": seq, "t": t, "age_ms": age / 1000, "changed": changed})
                if pngdir and t - t_start >= next_png:
                    rows = []
                    n = (w + 2) // 3
                    for y in range(0, h - 2, 3):
                        o = base + y * stride
                        line = mm[o:o + 4 * w]
                        r = bytearray(3 * n)
                        r[0::3] = line[2::12][:n]   # BGRA, every third pixel
                        r[1::3] = line[1::12][:n]
                        r[2::3] = line[0::12][:n]
                        rows.append(bytes(r))
                    png(os.path.join(pngdir, f"t{int(t - t_start):02d}s.png"), n, len(rows), rows)
                    next_png = int(t - t_start) + 1
                last = seq
        time.sleep(0.0005)
    ch = [f for f in frames if f["changed"]]
    summ = {"published": len(frames), "content_changes": len(ch)}
    if len(ch) > 1:
        t0 = ch[0]["t"]
        per_s = {}
        for f in ch:
            per_s[int(f["t"] - t0)] = per_s.get(int(f["t"] - t0), 0) + 1
        summ["changes_per_second"] = [per_s.get(s, 0) for s in range(int(ch[-1]["t"] - t0) + 1)]
        iv = sorted(((b["t"] - a["t"]) * 1000, round(a["t"] - t0, 2)) for a, b in zip(ch, ch[1:]))
        summ["interval_ms_p50"] = round(iv[len(iv) // 2][0], 1)
        summ["longest_holds_ms_at_s"] = [(round(d, 1), at) for d, at in iv[-5:][::-1]]
        summ["first_change_after_start_s"] = round(t0 - t_start, 2)
    print(json.dumps(summ))
    json.dump({"summary": summ, "frames": frames}, open(out, "w"))


if __name__ == "__main__":
    main()
