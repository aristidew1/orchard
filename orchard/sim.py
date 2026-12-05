"""Simulator devices on the isim backend, managed like `xcrun simctl`.

Each device is a directory under $ORCHARD_DATA/simulators/<UDID>/ holding:
  device.json   name, model, iOS version, state, the process id while booted
  data/         the device data (ISIM_DATA): installed apps, containers, settings. Never the user's own isim data.
  control       the control FIFO the running device reads script commands from (docs/SCRIPTING.md in isim)
  device.log    everything the device and its apps print (os_log, print, crash backtraces)

A booted device is an `isim boot` (home screen) or `isim run App.app` (one app, like an XCUITest host) process
started in its own session. Commands go through the FIFO; results come back through files (`shot`, `dump`).
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .backends import DEVICES
from .util import run, which


def data_root() -> Path:
    base = os.environ.get("ORCHARD_DATA") or os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "orchard")
    p = Path(base) / "simulators"
    p.mkdir(parents=True, exist_ok=True)
    return p


def isim_bin() -> str:
    return os.environ.get("ORCHARD_ISIM") or which("isim", ["/opt/orchard/bin"]) or "isim"


@dataclass
class Device:
    udid: str
    name: str
    model: str
    os: str
    created: float = field(default_factory=time.time)
    state: str = "Shutdown"
    pid: int | None = None
    mode: str | None = None          # "springboard" | "app"
    app: str | None = None
    headless: bool = True

    @property
    def dir(self) -> Path:
        return data_root() / self.udid

    @property
    def data(self) -> Path:
        return self.dir / "data"

    @property
    def fifo(self) -> Path:
        return self.dir / "control"

    @property
    def log(self) -> Path:
        return self.dir / "device.log"

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "device.json").write_text(json.dumps(asdict(self), indent=2) + "\n")

    def refresh(self) -> "Device":
        if self.state == "Booted" and (self.pid is None or not _alive(self.pid)):
            self.state, self.pid = "Shutdown", None
            self.save()
        return self

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["dataPath"] = str(self.data)
        d["logPath"] = str(self.log)
        return d


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a zombie is not running
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True


def list_devices() -> list[Device]:
    out = []
    for p in sorted(data_root().glob("*/device.json")):
        try:
            out.append(Device(**json.loads(p.read_text())).refresh())
        except (TypeError, ValueError):
            continue
    return out


def get(ident: str) -> Device:
    """By UDID, UDID prefix, name, or "booted" (the most recently booted device)."""
    devs = list_devices()
    if ident == "booted":
        booted = [d for d in devs if d.state == "Booted"]
        if not booted:
            raise LookupError("no booted device (ios simulator boot NAME)")
        return max(booted, key=lambda d: d.created)
    for d in devs:
        if d.udid == ident or d.name == ident:
            return d
    pref = [d for d in devs if d.udid.startswith(ident.upper())]
    if len(pref) == 1:
        return pref[0]
    raise LookupError(f"no device {ident!r} (ios simulator list)")


def create(name: str, model: str = "iphone16pro", os_version: str | None = None) -> Device:
    if model not in DEVICES:
        raise ValueError(f"unknown model {model!r}; known: {', '.join(DEVICES)}")
    if any(d.name == name for d in list_devices()):
        raise ValueError(f"a device named {name!r} exists")
    d = Device(str(uuid.uuid4()).upper(), name, model, os_version or DEVICES[model].os)
    d.data.mkdir(parents=True, exist_ok=True)
    d.save()
    return d


def _env(d: Device, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env.update({"ISIM_DATA": str(d.data), "ISIM_DEVICE": d.model, "ISIM_OS_VERSION": d.os,
                "ISIM_SHOT_SCALE": str(DEVICES[d.model].scale)})
    if d.headless:
        env["ISIM_HEADLESS"] = "1"
    env.pop("ISIM_SCRIPT", None)
    if extra:
        env.update(extra)
    return env


def boot(d: Device, app: str | None = None, args: list[str] | None = None, window: bool = False,
         env: dict[str, str] | None = None, wait: float = 30) -> Device:
    """Boot the device: the home screen, or `app` alone. Returns once the device reads its control FIFO."""
    d.refresh()
    if d.state == "Booted":
        raise RuntimeError(f"{d.name} is already booted (pid {d.pid})")
    d.headless = not window
    if d.fifo.exists():
        d.fifo.unlink()
    os.mkfifo(d.fifo)
    argv = [isim_bin(), "run", app, "--control", str(d.fifo)] + list(args or []) if app else \
        [isim_bin(), "boot", "--control", str(d.fifo)]
    log = open(d.log, "ab", buffering=0)
    log.write(f"\n=== boot {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(argv)}\n".encode())
    p = subprocess.Popen(argv, env=_env(d, env), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True)
    d.state, d.pid, d.mode, d.app, d.created = "Booted", p.pid, "app" if app else "springboard", app, time.time()
    d.save()
    # Ready when the device has opened the FIFO for reading: a non-blocking writer open then succeeds.
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if p.poll() is not None:
            d.state, d.pid = "Shutdown", None
            d.save()
            raise RuntimeError(f"the device exited during boot (status {p.returncode}); see {d.log}")
        try:
            fd = os.open(d.fifo, os.O_WRONLY | os.O_NONBLOCK)
            os.close(fd)
            return d
        except OSError:
            time.sleep(0.1)
    return d


def send(d: Device, command: str) -> None:
    d.refresh()
    if d.state != "Booted":
        raise RuntimeError(f"{d.name} is not booted")
    with open(d.fifo, "w") as f:
        f.write(command.replace("\n", " ") + "\n")


def _wait_file(path: Path, d: Device, timeout: float) -> bool:
    end = time.monotonic() + timeout
    last = -1
    while time.monotonic() < end:
        if path.exists():
            size = path.stat().st_size
            if size > 0 and size == last:
                return True
            last = size
        if d.pid is None or not _alive(d.pid):
            return False
        time.sleep(0.05)
    return path.exists()


def screenshot(d: Device, path: str | Path, timeout: float = 15) -> Path:
    path = Path(path).resolve()
    if path.exists():
        path.unlink()
    send(d, f"shot {path}")
    if not _wait_file(path, d, timeout):
        raise TimeoutError(f"no screenshot from {d.name} within {timeout} s")
    return path


def snapshot(d: Device, timeout: float = 15) -> list[dict[str, Any]]:
    """The accessibility tree: one dict per element (type, frame in points, identifier, label, value, flags)."""
    tmp = d.dir / f"snap-{time.monotonic_ns()}.txt"
    send(d, f"dump {tmp}")
    end = time.monotonic() + timeout
    text = None
    while time.monotonic() < end:
        if tmp.exists():
            t = tmp.read_text(errors="replace")
            if t == "" or t.endswith("\n"):
                text = t
                break
        time.sleep(0.03)
    tmp.unlink(missing_ok=True)
    if text is None:
        raise TimeoutError(f"no accessibility snapshot from {d.name}")
    out = []
    for i, line in enumerate(text.splitlines()):
        f = line.split("\t") + [""] * 11
        try:
            out.append({"ref": f"@e{i + 1}", "depth": int(f[0]), "type": f[1], "x": float(f[2]), "y": float(f[3]),
                        "width": float(f[4]), "height": float(f[5]), "identifier": f[6], "label": f[7], "value": f[8],
                        "placeholder": f[9], "enabled": "e" in f[10], "flags": f[10]})
        except ValueError:
            continue
    return out


def view_tree(d: Device, timeout: float = 15) -> str:
    tmp = d.dir / f"views-{time.monotonic_ns()}.txt"
    send(d, f"dump views {tmp}")
    if not _wait_file(tmp, d, timeout):
        raise TimeoutError(f"no view dump from {d.name}")
    t = tmp.read_text(errors="replace")
    tmp.unlink(missing_ok=True)
    return t


def logs(d: Device, lines: int = 200) -> str:
    if not d.log.exists():
        return ""
    with open(d.log, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 400_000))
        data = f.read().decode(errors="replace")
    return "\n".join(data.splitlines()[-lines:])


def shutdown(d: Device, timeout: float = 10) -> Device:
    d.refresh()
    if d.state == "Booted" and d.pid:
        try:
            send(d, "quit")
        except OSError:
            pass
        end = time.monotonic() + timeout
        while time.monotonic() < end and _alive(d.pid):
            time.sleep(0.1)
        if _alive(d.pid):
            try:
                os.killpg(d.pid, signal.SIGTERM)
            except OSError:
                pass
    d.state, d.pid, d.mode, d.app = "Shutdown", None, None, None
    d.save()
    return d


def erase(d: Device) -> Device:
    if d.refresh().state == "Booted":
        raise RuntimeError("shut the device down before erasing it")
    shutil.rmtree(d.data, ignore_errors=True)
    d.data.mkdir(parents=True)
    return d


def delete(d: Device) -> None:
    if d.refresh().state == "Booted":
        shutdown(d)
    shutil.rmtree(d.dir, ignore_errors=True)


def install(d: Device, app: str) -> str:
    r = run([isim_bin(), "install", app], env={"ISIM_DATA": str(d.data)}, timeout=300)
    if not r.ok:
        raise RuntimeError(r.tail())
    import plistlib
    with open(Path(app) / "Info.plist", "rb") as f:
        return plistlib.load(f)["CFBundleIdentifier"]


def uninstall(d: Device, name: str) -> None:
    r = run([isim_bin(), "uninstall", name], env={"ISIM_DATA": str(d.data)}, timeout=120)
    if not r.ok:
        raise RuntimeError(r.tail())
