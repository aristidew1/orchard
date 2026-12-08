#!/usr/bin/env python3
"""aarcheck.py LOG BLOCKADDR: parse an ATLASCAP hex dump of a captured Apple Archive (Dyld.framework's encoder) and
check the CRC32C hypothesis: each entry ends with an xattr com.apple.dyld.crc32c = <u32 length> <u32 crc32c>."""
import plistlib
import struct
import sys


def crc32c(data, crc=0):
    crc ^= 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def load(log, addr):
    out, on = bytearray(), False
    for line in open(log, errors="replace"):
        if line.startswith("ATLASCAP block "):
            on = line.split()[2] == addr
            continue
        if on and line.startswith("ATLASCAP "):
            out += bytes(int(x, 16) for x in line.split(":", 1)[1].split())
    return bytes(out)


def parse(buf):
    off = 0
    while off + 6 <= len(buf) and buf[off:off + 4] == b"AA01":
        hsize = struct.unpack_from("<H", buf, off + 4)[0]
        p, fields, blobs = off + 6, [], []
        while p < off + hsize:
            key, t = buf[p:p + 3].decode(), chr(buf[p + 3])
            p += 4
            if t in "1248":
                n = int(t); v = int.from_bytes(buf[p:p + n], "little"); p += n
            elif t == "P":
                n = struct.unpack_from("<H", buf, p)[0]; v = buf[p + 2:p + 2 + n].decode(); p += 2 + n
            elif t in "ABC":
                n = {"A": 2, "B": 4, "C": 8}[t]; v = int.from_bytes(buf[p:p + n], "little"); p += n; blobs.append((key, v))
            else:
                v = chr(buf[p]) if key == "TYP" else None; p += 1
            fields.append((key + t, v))
        q = off + hsize
        data = {}
        for key, n in blobs:
            data[key] = buf[q:q + n]; q += n
        print("entry at", off, "header", hsize, fields, "end", q)
        x = data.get("XAT")
        if x:
            sz = struct.unpack_from("<I", x, 0)[0]
            name = x[4:x.index(b"\0", 4)].decode()
            val = x[x.index(b"\0", 4) + 1:sz]
            ln, crc = struct.unpack_from("<II", val, 0)
            print("  xattr", name, "length", ln, "crc %#010x" % crc, "entry bytes", q - off)
            print("  crc32c(entry[:-4]) = %#010x" % crc32c(buf[off:q - 4]), " residue over all = %#010x" % crc32c(buf[off:q]))
        if "DAT" in data:
            d = data["DAT"]
            print("  DAT", len(d), "bytes, starts", d[:8])
            if d.startswith(b"bplist00"):
                print("  plist:", plistlib.loads(d))
        off = q


if __name__ == "__main__":
    parse(load(sys.argv[1], sys.argv[2]))
