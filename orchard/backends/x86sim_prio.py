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

`ios native run` boosts its own phone and app; `keep()` (`ios native prio --watch`) does it for every running phone
and its installed apps, also phones started from x86sim serve's hub and apps started from the home screen.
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


def socket_dir_name(run_dir: str) -> str:
    """The folder of a phone's sockets since x86sim 0.18, in the user's run directory: `x86sim-st-<FNV-1a of the real path
    of var/run-a64-<name>>` (x86sim's core rundir.rs). Its GPU helper's command line names it instead of the run folder."""
    h = 0x811C9DC5
    for c in os.path.realpath(run_dir).encode():
        h = ((h ^ c) * 0x01000193) & 0xFFFFFFFF
    return f"x86sim-st-{h:08x}"


def display_path_pids(device_dir: str, apps: tuple[str, ...] = ()) -> dict[int, str]:
    """pid -> role for the phone whose device directory is `device_dir` (…/device-a64-<name>): its darlingserver and
    GPU helpers (found by their command lines) and the guest processes whose environment names the device directory:
    backboardd, SpringBoard, metalhostd and the `apps` (substrings of their executable paths)."""
    d = os.path.realpath(device_dir).rstrip("/")
    base = os.path.basename(d)
    name = base[len("device-a64-"):] if base.startswith("device-a64-") else base
    run_dir = os.path.join(os.path.dirname(d), f"run-a64-{name}")
    helper = (f"{run_dir}/mtlvk", f"/{socket_dir_name(run_dir)}/mtlvk")   # up to 0.17, since 0.18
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
        elif "mtlvk" in cmd.split(" ")[0] and any(h in cmd for h in helper):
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


#: An installed app's executable inside its phone's device directory (the phone's own apps live in the runtime).
APP_DIR = "/data/Containers/Bundle/Application/"
#: Darling's view of the host's root, at the front of the host paths that guest processes see.
DVIEW = "/Volumes/SystemRoot"


def device_dir_of(environ: bytes) -> str | None:
    """A guest process's device directory, from its SIMULATOR_HOST_HOME (`/Volumes/SystemRoot<host path>/data`)."""
    for kv in environ.split(b"\0"):
        if kv.startswith(b"SIMULATOR_HOST_HOME="):
            v = kv.split(b"=", 1)[1].decode(errors="replace").rstrip("/")
            if v.startswith(DVIEW + "/"):
                v = v[len(DVIEW):]
            return v[: -len("/data")] if v.endswith("/data") else v
    return None


def running_device_dirs() -> list[str]:
    """The device directory of every running phone, however it was started (`ios native`, x86sim serve's hub,
    `x86sim start`): one render server (backboardd) per booted phone, whose environment names the directory."""
    out: list[str] = []
    for p in Path("/proc").iterdir():
        if not p.name.isdigit() or "usr/libexec/backboardd" not in _cmdline(int(p.name)):
            continue
        d = device_dir_of(_environ(int(p.name)))
        if d and os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def keep(nice: int | None = None, interval: float = 2.0, once: bool = False, log=print,
         stop=None) -> dict[str, dict[str, tuple[int, int]]]:
    """Keep every running phone's display path and installed apps at `nice`: a phone started from x86sim serve's hub
    (its Start button) or an app started from the home screen gets the priority `ios native run` gives its own phone
    and app. Every `interval` seconds, until `stop` (a threading.Event) is set; one pass with `once`. Logs each process
    the first time it is reniced. Returns the last pass: device dir -> role -> (threads, refused)."""
    nice = nice_setting() if nice is None else nice
    if nice is None or not Path("/proc/self/task").is_dir():
        log("display path priority unchanged (ORCHARD_X86SIM_NICE is off, or not Linux)")
        return {}
    seen: set[int] = set()
    warned = False
    last: dict[str, dict[str, tuple[int, int]]] = {}
    while True:
        last = {}
        for d in running_device_dirs():
            res: dict[str, tuple[int, int]] = {}
            for pid, role in display_path_pids(d, (APP_DIR,)).items():
                ok, bad = renice_threads(pid, nice)
                role = "app" if role == APP_DIR else role
                a, b = res.get(role, (0, 0))
                res[role] = (a + ok, b + bad)
                if pid not in seen:
                    seen.add(pid)
                    what = role if role != "app" else (_cmdline(pid).split(" ")[0].rsplit("/", 1)[-1] or role)
                    log(f"{os.path.basename(d)}: {what} (pid {pid}) at nice {nice}, {ok} threads"
                        + (f", {bad} refused" if bad else ""))
                if bad and not warned:
                    warned = True
                    log("lowering a nice value needs CAP_SYS_NICE (root on WSL): threads refused")
            last[d] = res
        live = {int(p.name) for p in Path("/proc").iterdir() if p.name.isdigit()}
        seen &= live
        if once:
            return last
        if stop is None:
            time.sleep(interval)
        elif stop.wait(interval):
            return last


def describe(res: dict[str, tuple[int, int]], nice: int | None) -> str:
    if not res:
        return "display path priority unchanged"
    refused = sum(b for _, b in res.values())
    parts = ", ".join(f"{role} {ok}" for role, (ok, _) in sorted(res.items()))
    tail = f"; {refused} threads refused (lowering nice needs CAP_SYS_NICE)" if refused else ""
    return f"display path at nice {nice} (threads: {parts}){tail}"
