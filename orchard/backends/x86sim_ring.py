"""x86sim's frame ring: the frames a phone's display published, read on the Linux host while a fluidity scenario runs.

simfb (x86sim's SimFramebuffer, host/simfb/simfb.c) copies every presented frame into a shared-memory ring of a few
slots (`/dev/shm/x86sim-a64-<device>-simfb.ring`) and stamps each frame with its publish time (CLOCK_REALTIME, the
host's wall clock, which the phone's processes share) and its age (publish time - the render server's SwapSubmit).
Viewers (x86sim serve, `x86sim fps`, screenshots) read that ring, so a frame published there is what the screen shows.

`RingSampler` records every frame published while it runs: its time, its age and, optionally, one pixel (the fluidity
input pad's colour), so that

- frame pacing can be measured on the display side (`display_metrics`: intervals between published frames, p50 / p95 /
  p99, hitches over two refresh periods, how long the GPU path held each frame), which the app's display link cannot
  see when the render server falls behind;
- a touch can be followed to the first published frame that shows it (`fluidity.match_pixels`).

Ring layout (simfb.c, ring version 3, little-endian): header at 0 = magic, version, nslots, slot_bytes, width, height,
stride, pad (u32 each); seq (u64) at 32; latest (u32) at 40; want_ns (u64) at 48: readers move it 3 s ahead on every
read, and simfb publishes every frame while it is in the future (otherwise at most one a second); slot records at 64,
32 bytes each: seq, time_ns (u64), width, height, stride, age_us (u32); frames at 4096 + slot * slot_bytes. A new frame
goes to the slot after `latest`; a present that repeats the latest frame only gets a new seq and time in the same slot
at most once a second (marked `repeat` here: not a new frame on screen).
"""

from __future__ import annotations

import mmap
import os
import struct
import threading
import time
from pathlib import Path
from typing import Any

RING_MAGIC = 0x52424653  # simfb's 'RBFS' (a multi-character constant): "SFBR" in memory
HDR = 4096
SLOT_REC = struct.Struct("<QQIIII")  # seq, time_ns, width, height, stride, age_us
WANT_AHEAD_NS = 3_000_000_000


def ring_path(device_dir: str | None, name: str | None = None) -> Path | None:
    """The phone's ring: /dev/shm/x86sim-a64-<device dir name minus device-a64->-simfb.ring (x86sim's ring_for), else
    the one /dev/shm file that names the phone."""
    shm = Path("/dev/shm")
    if device_dir:
        base = os.path.basename(device_dir.rstrip("/"))
        p = shm / f"x86sim-a64-{base[len('device-a64-'):] if base.startswith('device-a64-') else base}-simfb.ring"
        if p.exists():
            return p
    if name and shm.is_dir():
        hits = sorted(shm.glob(f"x86sim-*{name}*-simfb.ring"))
        if len(hits) == 1:
            return hits[0]
    return None


class RingSampler:
    """Polls the ring every `poll_s` on a thread of its own and records each newly published frame:
    {"seq", "t" (publish time, s since the epoch), "age_ms", "slot", "repeat", "px" (B, G, R, A at `pixel`, or None)}.
    `pixel` is (x, y) in device pixels."""

    def __init__(self, path: Path, pixel: tuple[int, int] | None = None, poll_s: float = 0.0005):
        self.path, self.pixel, self.poll_s = Path(path), pixel, poll_s
        self.frames: list[dict[str, Any]] = []
        self.error: str | None = None
        self.started = self.stopped = None
        self._stop = threading.Event()
        self._th: threading.Thread | None = None

    def start(self) -> "RingSampler":
        self.started = time.time()
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()
        return self

    def stop(self) -> list[dict[str, Any]]:
        self._stop.set()
        if self._th:
            self._th.join(5)
        self.stopped = time.time()
        return self.frames

    def _run(self) -> None:
        try:
            fd = os.open(self.path, os.O_RDWR)
        except OSError as e:
            self.error = f"{self.path}: {e}"
            return
        try:
            size = os.fstat(fd).st_size
            mm = mmap.mmap(fd, size, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        except (OSError, ValueError) as e:
            os.close(fd)
            self.error = f"{self.path}: {e}"
            return
        os.close(fd)
        try:
            self._loop(mm)
        finally:
            mm.close()

    def _loop(self, mm: mmap.mmap) -> None:
        magic, version, nslots, slot_bytes = struct.unpack_from("<IIII", mm, 0)
        if magic != RING_MAGIC or version < 3 or not 1 <= nslots <= 4:
            self.error = f"{self.path}: not a version-3 frame ring (magic {magic:#x}, version {version})"
            return
        last_seq = struct.unpack_from("<Q", mm, 32)[0]   # frames published before the start are not ours
        last_slot = struct.unpack_from("<I", mm, 40)[0]
        last_want = 0.0
        while not self._stop.is_set():
            now = time.time()
            if now - last_want > 0.5:
                struct.pack_into("<Q", mm, 48, int(now * 1e9) + WANT_AHEAD_NS)
                last_want = now
            if struct.unpack_from("<Q", mm, 32)[0] != last_seq:
                recs = []
                for k in range(nslots):
                    seq, t_ns, w, h, stride, age = SLOT_REC.unpack_from(mm, 64 + 32 * k)
                    if seq > last_seq:
                        recs.append((seq, k, t_ns, w, h, stride, age))
                for seq, k, t_ns, w, h, stride, age in sorted(recs):
                    px = None
                    if self.pixel and w and h and stride:
                        x, y = self.pixel
                        if 0 <= x < w and 0 <= y < h and y * stride + 4 * x + 4 <= slot_bytes:
                            off = HDR + k * slot_bytes + y * stride + 4 * x
                            px = tuple(mm[off:off + 4])
                        if SLOT_REC.unpack_from(mm, 64 + 32 * k)[0] != seq:
                            px = None   # the slot was reused while we read it
                    self.frames.append({"seq": seq, "t": t_ns / 1e9, "age_ms": age / 1000, "slot": k,
                                        "repeat": k == last_slot, "px": px})
                    last_seq, last_slot = seq, k
            time.sleep(self.poll_s)


def _pct(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def display_metrics(frames: list[dict[str, Any]], t0: float | None = None, t1: float | None = None,
                    period_ms: float = 1000 / 60) -> dict[str, Any]:
    """Frame pacing as the display published it, over [t0, t1] (s since the epoch; default: all frames): new frames
    only (a repeated present is not a frame on screen). Intervals are between consecutive new frames; a hitch is an
    interval over twice the refresh period, as fluidity.frame_metrics counts the app's frames."""
    new = [f for f in frames if not f.get("repeat") and (t0 is None or f["t"] >= t0) and (t1 is None or f["t"] <= t1)]
    out: dict[str, Any] = {"frames": len(new)}
    if len(new) < 2:
        return out
    iv = [(b["t"] - a["t"]) * 1000 for a, b in zip(new, new[1:])]
    span = (t1 - t0) if t0 is not None and t1 is not None else (new[-1]["t"] - new[0]["t"])
    r = lambda x: None if x is None else round(x, 2)   # noqa: E731
    ages = [f["age_ms"] for f in new]
    out.update({
        "seconds": round(span, 3),
        "fps": r(len(new) / span) if span > 0 else None,
        "interval_ms_p50": r(_pct(iv, 50)), "interval_ms_p95": r(_pct(iv, 95)), "interval_ms_p99": r(_pct(iv, 99)),
        "interval_ms_max": r(max(iv)),
        "hitches": sum(1 for x in iv if x > 2 * period_ms),
        "dropped_frames": sum(max(0, round(x / period_ms) - 1) for x in iv),
        "age_ms_p50": r(_pct(ages, 50)), "age_ms_p95": r(_pct(ages, 95)),
        "repeats": sum(1 for f in frames if f.get("repeat")),
    })
    return out
