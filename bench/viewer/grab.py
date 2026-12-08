#!/usr/bin/env python3
"""bench/viewer: records a phone's stream from x86sim serve as a browser gets it (/ws/<id>?codec=..&w=..&q=..&fps=..)
for S seconds.

  grab.py DEVICE_ID OUTBASE "codec=h264&w=640&q=1&fps=30" [seconds] [hub] [token] [extra]

Writes OUTBASE.h264 (the Annex B access units as sent) or OUTBASE-N.jpg (JPEG), and prints per-packet stats as JSON
(packets/s, Mbit/s, sizes, key frames, frame age at arrival = arrival - capture stamp, same clock: both in WSL).
"""
import base64, json, os, socket, struct, sys, time

dev, out, query = sys.argv[1], sys.argv[2], sys.argv[3]
S = float(sys.argv[4]) if len(sys.argv) > 4 else 5
hub = sys.argv[5] if len(sys.argv) > 5 else "127.0.0.1:7380"
tok = sys.argv[6] if len(sys.argv) > 6 else ""
h, p = hub.split(":")
s = socket.create_connection((h, int(p)))
s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
key = base64.b64encode(os.urandom(16)).decode()
path = f"/ws/{dev}?{query}" + (f"&t={tok}" if tok else "")
s.sendall((f"GET {path} HTTP/1.1\r\nHost: {hub}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
           f"Sec-WebSocket-Version: 13\r\nOrigin: http://{hub}\r\n\r\n").encode())
buf = b""
while b"\r\n\r\n" not in buf:
    buf += s.recv(65536)
hdr, buf = buf.split(b"\r\n\r\n", 1)
assert b" 101 " in hdr.split(b"\r\n")[0], hdr[:200]


def need(n):
    global buf
    while len(buf) < n:
        d = s.recv(1 << 20)
        if not d:
            raise EOFError
        buf += d


def frame():
    global buf
    need(2)
    op, ln = buf[0] & 0x0f, buf[1] & 0x7f
    o = 2
    if ln == 126:
        need(4); ln = struct.unpack_from(">H", buf, 2)[0]; o = 4
    elif ln == 127:
        need(10); ln = struct.unpack_from(">Q", buf, 2)[0]; o = 10
    need(o + ln)
    d = buf[o:o + ln]
    buf = buf[o + ln:]
    return op, d


t_end = time.time() + S
pk = []
vid = open(out + ".h264", "wb") if "codec=jpeg" not in query else None
nj = 0
first_text = []
s.settimeout(0.5)
while time.time() < t_end:
    try:
        op, d = frame()
    except socket.timeout:
        continue
    now = time.time_ns() // 1000
    if op == 1:
        first_text.append(d.decode()[:300])
        continue
    if op != 2 or len(d) < 14:
        continue
    kind, kf, w, hh, t = d[0], d[1], *struct.unpack_from("<HHQ", d, 2)
    if kind not in (1, 2):
        continue
    pk.append((now, len(d) - 14, kf, now - t, w, hh))
    if kind == 1:
        vid.write(d[14:])
    else:
        nj += 1
        open(f"{out}-{nj}.jpg", "wb").write(d[14:])


def q(v, pp):
    v = sorted(v)
    return round(v[min(len(v) - 1, int(pp * len(v)))], 1) if v else None


dur = (pk[-1][0] - pk[0][0]) / 1e6 if len(pk) > 1 else S
iv = [(b[0] - a[0]) / 1000 for a, b in zip(pk, pk[1:])]
print(json.dumps({"query": query, "packets": len(pk), "fps": round((len(pk) - 1) / dur, 1) if len(pk) > 1 else 0,
                  "mbit_s": round(sum(x[1] for x in pk) * 8 / dur / 1e6, 2) if pk else 0, "size": pk[-1][4:6] if pk else None,
                  "keys": sum(x[2] for x in pk), "bytes_p50": q([x[1] for x in pk], .5), "bytes_max": max([x[1] for x in pk] or [0]),
                  "age_ms_p50": q([x[3] / 1000 for x in pk], .5), "age_ms_p90": q([x[3] / 1000 for x in pk], .9),
                  "interval_ms_p50": q(iv, .5), "interval_ms_p90": q(iv, .9), "jpegs": nj, "hello": first_text[:1]}))
