"""Scheduling priority for an x86sim phone's display path, set from the Linux host.

A Mac schedules the render server and the app's UI threads ahead of background daemons (QoS classes); under x86sim
every process of the phone runs at the same Linux priority (nice 0), its render server, the app and the background
daemons an install wakes (Spotlight, searchd, healthappd, ...) alike, so a busy moment on the host delays a touch's
frame. Darling's processes are Linux processes and Linux nice is per thread: renicing every thread of the display path
to a lower nice value (default -5) lets it run first when the host is busy. The display path: the phone's
darlingserver (every Mach message goes through it), its GPU helper (mtlvk) and metalhostd, the render server
(backboardd), SpringBoard, and the app.

Measured on orchard-fl-26 (iOS 26.5 on the GPU, 2026-12-09, `inputab.py`: rounds alternating on one booted phone, 72
touches each, host load 1.3-11): touch -> pixel p50 27.3 -> 25.2 ms, p95 60.7 -> 42.0 ms, max 84 -> 44 ms; frame ->
pixel p95 39.6 -> 21.8 ms; HID event -> touch p50 21.0 -> 16.6 ms.

Lowering a nice value needs CAP_SYS_NICE (root on this WSL host); without it nothing changes and the call says so.
ORCHARD_X86SIM_NICE sets the value ("0" or "off": leave the phone as it is).
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

DEFAULT_NICE = -5


def nice_setting() -> int | None:
    """The nice value to give the display path (ORCHARD_X86SIM_NICE, default -5), None when switched off."""
    v = os.environ.get("ORCHARD_X86SIM_NICE", "").strip().lower()
    if v in ("off", "no", "0", "false"):
        return None
    try:
        return int(v) if v else DEFAULT_NICE
    except ValueError:
        return DEFAULT_NICE


def _cmdline(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except OSError:
        return ""


def _environ(pid: int) -> bytes:
    try:
        return Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return b""


def display_path_pids(device_dir: str, apps: tuple[str, ...] = ()) -> dict[int, str]:
    """pid -> role for the phone whose device directory is `device_dir` (…/device-a64-<name>): its darlingserver and
    GPU helpers (found by their command lines) and the guest processes whose environment names the device directory:
    backboardd, SpringBoard, metalhostd and the `apps` (substrings of their executable paths)."""
    d = os.path.realpath(device_dir).rstrip("/")
    base = os.path.basename(d)
    name = base[len("device-a64-"):] if base.startswith("device-a64-") else base
    run_dir = os.path.join(os.path.dirname(d), f"run-a64-{name}")
    out: dict[int, str] = {}
    guest = {"usr/libexec/backboardd": "backboardd", "SpringBoard.app/SpringBoard": "SpringBoard", "metalhostd": "metalhostd"}
    guest.update({a: a for a in apps})
    key = (base + "/").encode()
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        pid = int(p.name)
        cmd = _cmdline(pid)
        if not cmd:
            continue
        if re.match(rf"darlingserver \S*a64prefix-{re.escape(name)}( |$)", cmd):
            out[pid] = "darlingserver"
        elif "mtlvk" in cmd.split(" ")[0] and f"{run_dir}/mtlvk" in cmd:
            out[pid] = "mtlvk"
        else:
            for needle, role in guest.items():
                if needle in cmd and key in _environ(pid):
                    out[pid] = role
                    break
    return out


def renice_threads(pid: int, nice: int) -> tuple[int, int]:
    """Every thread of `pid` to `nice`: (threads changed, threads refused)."""
    ok = bad = 0
    try:
        tids = [int(t) for t in os.listdir(f"/proc/{pid}/task")]
    except OSError:
        return 0, 0
    for tid in tids:
        try:
            os.setpriority(os.PRIO_PROCESS, tid, nice)
            ok += 1
        except OSError:
            bad += 1
    return ok, bad


def boost(device_dir: str, apps: tuple[str, ...] = (), nice: int | None = None) -> dict[str, tuple[int, int]]:
    """Renice the phone's display path; role -> (threads changed, refused). Empty when switched off or not Linux."""
    nice = nice_setting() if nice is None else nice
    if nice is None or not Path("/proc/self/task").is_dir():
        return {}
    res: dict[str, tuple[int, int]] = {}
    for pid, role in display_path_pids(device_dir, apps).items():
        ok, bad = renice_threads(pid, nice)
        a, b = res.get(role, (0, 0))
        res[role] = (a + ok, b + bad)
    return res


def boost_app_when_up(device_dir: str, app: str, nice: int | None = None, wait_s: float = 30.0) -> dict[str, tuple[int, int]]:
    """Wait for the app's process (up to `wait_s`), then renice it with the rest of the display path."""
    t_end = time.time() + wait_s
    while time.time() < t_end:
        if app in display_path_pids(device_dir, (app,)).values():
            break
        time.sleep(0.5)
    return boost(device_dir, (app,), nice)


def describe(res: dict[str, tuple[int, int]], nice: int | None) -> str:
    if not res:
        return "display path priority unchanged"
    refused = sum(b for _, b in res.values())
    parts = ", ".join(f"{role} {ok}" for role, (ok, _) in sorted(res.items()))
    tail = f"; {refused} threads refused (lowering nice needs CAP_SYS_NICE)" if refused else ""
    return f"display path at nice {nice} (threads: {parts}){tail}"
