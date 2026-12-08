#!/usr/bin/env python3
"""bench/viewer: the phone's own input-to-present latency, without any viewer: the same drag as probe.js's lat, sent
through the hub's socket, timed against the frame ring's present times (simfb's CLOCK_REALTIME stamps). Run it on the
phone's host: RING is $XDG_RUNTIME_DIR/x86sim-a64-<name>-simfb.ring.

  phonelat.py RING DEVICE_ID [n] [hub] [token]
"""
import base64, json, mmap, os, socket, struct, sys, time

ring_path, dev = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 12
hub = sys.argv[4] if len(sys.argv) > 4 else "127.0.0.1:7380"
tok = sys.argv[5] if len(sys.argv) > 5 else ""


class WS:
    def __init__(self, hostport, path):
        h, p = hostport.split(":")
        self.s = socket.create_connection((h, int(p)))
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: http://{hostport}\r\n\r\n")
        self.s.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        assert b" 101 " in buf.split(b"\r\n")[0], buf[:200]
        self.s.setblocking(False)

    def send(self, obj):
        data = json.dumps(obj).encode()
        mask = os.urandom(4)
        hdr = bytes([0x81])
        n = len(data)
        hdr += bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n)
        self.s.sendall(hdr + mask + bytes(b ^ mask[i & 3] for i, b in enumerate(data)))

    def drain(self):
        try:
            while self.s.recv(1 << 20):
                pass
        except BlockingIOError:
            pass


f = open(ring_path, "r+b")
mm = mmap.mmap(f.fileno(), 0)
u32 = lambda o: struct.unpack_from("<I", mm, o)[0]
u64 = lambda o: struct.unpack_from("<Q", mm, o)[0]
stamped = [0.0]


def stamp():
    if time.time() - stamped[0] > 0.5:
        struct.pack_into("<Q", mm, 48, time.time_ns() + 3_000_000_000)
        stamped[0] = time.time()


def latest():
    """(seq, t_ns, strip bytes) of the newest frame: a row at 16% height, every 2nd pixel's BGR"""
    stamp()
    nslots, slot_bytes, li = u32(8), u32(12), u32(40)
    o = 64 + 32 * li
    seq, t_ns, w, h, stride = u64(o), u64(o + 8), u32(o + 16), u32(o + 20), u32(o + 24)
    y = int(h * 0.16)
    base = 4096 + li * slot_bytes + y * stride
    row = mm[base:base + w * 4]
    return seq, t_ns, row


def diff(a, b):
    s = n = 0
    for i in range(0, min(len(a), len(b)), 8):
        s += abs(a[i] - b[i]) + abs(a[i + 1] - b[i + 1]) + abs(a[i + 2] - b[i + 2])
        n += 3
    return s / max(n, 1)


ws = WS(hub, f"/ws/{dev}?codec=jpeg&w=160&q=0&fps=5" + (f"&t={tok}" if tok else ""))
x0, yd, dx = 0.7, 0.45, -0.25
pres, seen = [], []
for i in range(N):
    ws.send({"t": "touch", "p": "down", "x": x0, "y": yd})
    t_end = time.time() + 0.15
    while time.time() < t_end:
        ws.drain(); time.sleep(0.005)
    seq0, _, base = latest()
    t0 = time.time_ns()
    ws.send({"t": "touch", "p": "move", "x": x0 + dx, "y": yd})
    hit = None
    last = seq0
    lim = time.time() + 1.5
    while time.time() < lim:
        seq, t_ns, row = latest()
        if seq != last:
            last = seq
            if diff(row, base) > 6:
                hit = (t_ns - t0) / 1e6, (time.time_ns() - t0) / 1e6
                break
        time.sleep(0.0005)
    if hit:
        pres.append(hit[0]); seen.append(hit[1])
    ws.send({"t": "touch", "p": "move", "x": x0, "y": yd})
    time.sleep(0.06)
    ws.send({"t": "touch", "p": "up", "x": x0, "y": yd})
    t_end = time.time() + 0.9
    while time.time() < t_end:
        ws.drain(); time.sleep(0.01)


def q(v, p):
    s = sorted(v)
    return round(s[min(len(s) - 1, int(p * len(s)))], 1) if s else None


print(json.dumps({"n": N, "hits": len(pres), "present_p50": q(pres, .5), "present_p90": q(pres, .9), "present_min": q(pres, 0),
                  "ring_seen_p50": q(seen, .5), "all_present": [round(x, 1) for x in pres]}))
