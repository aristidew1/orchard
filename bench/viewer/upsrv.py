#!/usr/bin/env python3
"""Receives files from a browser page over a WebSocket (the hub's CSP allows ws: anywhere, not fetch): a text message
names the file, the next binary message is its content; saved in OUTDIR. Also answers {"t":"now"} with this host's
clock (microseconds): probe.js's clock offset between the page (Windows) and the server (WSL).
  upsrv.py [port (7398)] [OUTDIR (./up)]"""
import base64, hashlib, json, os, socket, struct, sys, threading, time

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 7398
OUT = sys.argv[2] if len(sys.argv) > 2 else "up"
os.makedirs(OUT, exist_ok=True)


def recv_exact(c, n):
    b = b""
    while len(b) < n:
        d = c.recv(n - len(b))
        if not d:
            raise EOFError
        b += d
    return b


def send(c, op, data):
    n = len(data)
    h = bytes([0x80 | op]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n) if n < 65536 else bytes([127]) + struct.pack(">Q", n))
    c.sendall(h + data)


def serve(c):
    req = b""
    while b"\r\n\r\n" not in req:
        req += c.recv(4096)
    key = [l.split(b":", 1)[1].strip() for l in req.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0]
    acc = base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
    c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
    name = None
    data = b""
    while True:
        h = recv_exact(c, 2)
        fin, op, ln = h[0] & 0x80, h[0] & 0x0f, h[1] & 0x7f
        if ln == 126:
            ln = struct.unpack(">H", recv_exact(c, 2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", recv_exact(c, 8))[0]
        mask = recv_exact(c, 4)
        p = bytearray(recv_exact(c, ln))
        for i in range(len(p)):
            p[i] ^= mask[i & 3]
        if op == 8:
            return
        data += bytes(p)
        if not fin:
            continue
        msg, data = data, b""
        if op == 1:
            m = json.loads(msg)
            if m.get("t") == "now":
                send(c, 1, json.dumps({"t": "now", "us": time.time_ns() // 1000, "c": m.get("c")}).encode())
            else:
                name = os.path.basename(m["name"])
        elif op in (0, 2) and name:
            open(os.path.join(OUT, name), "wb").write(msg)
            send(c, 1, json.dumps({"saved": name, "bytes": len(msg)}).encode())
            name = None


def safe(c):
    try:
        serve(c)
    except Exception as e:
        print('conn:', e, flush=True)
    finally:
        c.close()


s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", PORT))
s.listen(8)
while True:
    c, _ = s.accept()
    c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    threading.Thread(target=lambda c=c: safe(c), daemon=True).start()
