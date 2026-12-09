"""mp4dur.py ORIG NEW [--write]: show, and with --write copy into NEW, the presentation durations of ORIG (mvhd, each
track header and each edit-list segment duration). Same-size fields only, so no offset moves. Both files must have
the same tracks in the same order and the same movie timescale."""
import struct, sys
def boxes(d, o, end, out, path):
    while o < end:
        n, t = struct.unpack(">I4s", d[o:o + 8]); t = t.decode("latin1")
        if t in ("moov", "trak", "edts"):
            boxes(d, o + 8, o + n, out, path + [t])
        elif t in ("mvhd", "tkhd", "elst"):
            out.append((t, o + 8, len([p for p in path if p == "trak"]) and sum(1 for x in out if x[0] == "tkhd") - (t != "tkhd")))
        o += n
def fields(d):
    out = []; boxes(d, 0, len(d), out, [])
    res = []
    for t, o, _ in out:
        v = d[o]
        if t == "mvhd":
            res.append(("mvhd.timescale", o + (12 if v == 0 else 20), 4)); res.append(("mvhd.duration", o + (16 if v == 0 else 24), 4 if v == 0 else 8))
        elif t == "tkhd":
            res.append(("tkhd.duration", o + (20 if v == 0 else 28), 4 if v == 0 else 8))
        else:
            cnt = struct.unpack(">I", d[o + 4:o + 8])[0]
            for i in range(cnt):
                res.append(("elst.segment_duration", o + 8 + i * (12 if v == 0 else 20), 4 if v == 0 else 8))
    return res
a = open(sys.argv[1], "rb").read(); b = bytearray(open(sys.argv[2], "rb").read())
fa, fb = fields(a), fields(b)
assert [x[0] for x in fa] == [x[0] for x in fb] and [x[2] for x in fa] == [x[2] for x in fb], (fa, fb)
val = lambda d, o, n: int.from_bytes(d[o:o + n], "big")
for (name, oa, n), (_, ob, _) in zip(fa, fb):
    print(f"{name:24s} orig {val(a, oa, n):8d} new {val(b, ob, n):8d}")
    if name == "mvhd.timescale": assert val(a, oa, n) == val(b, ob, n), "movie timescales differ"
    elif "--write" in sys.argv: b[ob:ob + n] = a[oa:oa + n]
if "--write" in sys.argv: open(sys.argv[2], "wb").write(b); print("written")
