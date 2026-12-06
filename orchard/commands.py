"""The `ios` developer commands (everything except `bench` and `doctor`, which live in cli.py).

Each command says what it runs underneath. Capabilities that do not exist legally or technically on Linux
exit with status 2 and an explanation; they never pretend to succeed.
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import sim
from .backends import DEVICES
from .util import run, which

EXIT_UNSUPPORTED = 2


def _print(obj, as_json: bool) -> None:
    if as_json:
        print(json.dumps(obj, indent=2))
    elif isinstance(obj, list):
        for row in obj:
            print(row if isinstance(row, str) else json.dumps(row))
    else:
        print(obj)


def _unsupported(msg: str) -> int:
    print(msg, file=sys.stderr)
    return EXIT_UNSUPPORTED


# ------------------------------------------------------------------------------------------------ setup / sdk
def cmd_setup(a) -> int:
    script = Path(__file__).resolve().parents[1] / "scripts" / "install.sh"
    argv = ["bash", str(script)] + (["--yes"] if a.yes else [])
    print("running", " ".join(argv))
    return subprocess.call(argv)


def cmd_sdk_list(a) -> int:
    rows = []
    v = run([sim.isim_bin(), "version"], timeout=30)
    if v.ok:
        lines = v.stdout.strip().splitlines()
        rows.append({"sdk": "isim (clean-room iOS SDK)", "platform": "iphonesimulator", "arch": "x86_64",
                     "version": lines[0], "ios": lines[1] if len(lines) > 1 else None, "license": "Apache-2.0",
                     "notes": "default; no Apple software"})
    ext = Path(os.environ.get("ORCHARD_EXTERNAL_SDKS", os.path.expanduser("~/.local/share/orchard/sdks")))
    for p in sorted(ext.glob("*.sdk")) if ext.is_dir() else []:
        rows.append({"sdk": p.name, "path": str(p), "license": "user-supplied",
                     "notes": "used only if you enable it; the Xcode and Apple SDKs Agreement restricts Apple's SDK to "
                              "Apple-branded hardware (LIMITATIONS.md)"})
    _print(rows, a.json)
    return 0


def cmd_device_list(a) -> int:
    """Physical devices over USB/network, through whichever open tool is installed."""
    for tool, argv in (("idevice_id", ["idevice_id", "-l"]), ("pymobiledevice3", ["pymobiledevice3", "usbmux", "list"]),
                       ("go-ios", ["go-ios", "list"])):
        if which(argv[0]):
            r = run(argv, timeout=30)
            print(f"# via {tool}")
            print(r.stdout.strip() or "(no device)")
            return 0 if r.ok else 1
    return _unsupported("no device tool found: install usbmuxd + libimobiledevice-utils (idevice_id) or pymobiledevice3. "
                        "Note that apps built by the isim backend run only on the simulator (x86_64, isim SDK).")


# ------------------------------------------------------------------------------------------------ simulators
def cmd_sim_list(a) -> int:
    devs = sim.list_devices()
    if a.json:
        _print([d.to_dict() for d in devs], True)
    else:
        if not devs:
            print("no devices; create one: ios simulator create NAME [--model iphone16pro] [--os 18]")
        for d in devs:
            print(f"{d.name:24} {d.udid}  {d.model:14} iOS {d.os:4} {d.state}" + (f" (pid {d.pid}, {d.mode})" if d.pid else ""))
    return 0


def cmd_sim_create(a) -> int:
    d = sim.create(a.name, a.model, a.os)
    print(d.udid)
    return 0


def cmd_sim_boot(a) -> int:
    d = sim.get(a.device)
    sim.boot(d, app=a.app, args=a.args, window=a.window)
    print(f"booted {d.name} ({d.udid}) pid {d.pid}; log: {d.log}")
    return 0


def cmd_sim_shutdown(a) -> int:
    targets = sim.list_devices() if a.device == "all" else [sim.get(a.device)]
    for d in targets:
        sim.shutdown(d)
        print(f"shut down {d.name}")
    return 0


def cmd_sim_erase(a) -> int:
    sim.erase(sim.get(a.device))
    return 0


def cmd_sim_delete(a) -> int:
    sim.delete(sim.get(a.device))
    return 0


def cmd_sim_snapshot(a) -> int:
    """Save or restore a device's data (apps, containers, settings): a shut-down device's data directory."""
    d = sim.get(a.device)
    if d.refresh().state == "Booted":
        print("shut the device down first (its data must not change while it is copied)", file=sys.stderr)
        return 1
    snaps = d.dir / "snapshots"
    snaps.mkdir(exist_ok=True)
    target = snaps / a.name
    if a.action == "save":
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(d.data, target, symlinks=True)
        print(f"saved {a.name}")
    elif a.action == "restore":
        if not target.exists():
            print(f"no snapshot {a.name!r}", file=sys.stderr)
            return 1
        shutil.rmtree(d.data)
        shutil.copytree(target, d.data, symlinks=True)
        print(f"restored {a.name}")
    else:
        for p in sorted(snaps.iterdir()):
            print(p.name)
    return 0


# ------------------------------------------------------------------------------------------------ apps
def cmd_install(a) -> int:
    print(sim.install(sim.get(a.device), a.app))
    return 0


def cmd_uninstall(a) -> int:
    sim.uninstall(sim.get(a.device), a.name)
    return 0


def _build_argv(a) -> list[str]:
    argv = [sim.isim_bin(), "build"]
    if a.workspace:
        argv += ["-workspace", a.workspace]
    elif a.project:
        argv += ["-project", a.project]
    if a.scheme:
        argv += ["-scheme", a.scheme]
    if a.target:
        argv += ["-target", a.target]
    argv += ["-configuration", a.configuration]
    if a.output:
        argv += ["-o", a.output]
    return argv


def _do_build(a) -> tuple[int, str | None]:
    if getattr(a, "sdk", None) and a.sdk.startswith("iphoneos"):
        return _unsupported(DEVICE_BUILD_MSG), None
    p = subprocess.Popen(_build_argv(a), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    app = None
    assert p.stdout is not None
    for line in p.stdout:
        sys.stdout.write(line)
        if "done:" in line:
            app = line.split("done:", 1)[1].strip()
    return p.wait(), app


DEVICE_BUILD_MSG = ("ios build -sdk iphoneos: device builds need Apple's iOS SDK, which the Xcode and Apple SDKs Agreement "
                    "allows only on Apple-branded hardware. Build, sign and upload the same project with Xcode on a macOS "
                    "CI runner (docs/DEVICE.md); the Linux backend builds for the simulator.")


def cmd_build(a) -> int:
    code, _ = _do_build(a)
    return code


def cmd_run(a) -> int:
    app = a.app
    if not app:
        code, app = _do_build(a)
        if code or not app:
            return code or 1
    d = None
    if a.device:
        d = sim.get(a.device)
    if d is not None and d.refresh().state == "Booted" and d.mode == "springboard":
        bid = sim.install(d, app)
        sim.send(d, f"launch {bid}")
        print(f"launched {bid} on {d.name}")
        return 0
    if d is None:
        try:
            d = sim.get("agent") if a.session else None
        except LookupError:
            d = None
    if a.session:
        d = d or sim.create("agent", a.model or "iphone16pro", a.os)
        if d.refresh().state == "Booted":
            sim.shutdown(d)
        sim.boot(d, app=app, args=a.args, window=a.window)
        print(f"running {app} on {d.name} ({d.udid}); ios screenshot/ui/tap/logs talk to it")
        return 0
    env = dict(os.environ)
    if not a.window:
        env["ISIM_HEADLESS"] = "1"
    if a.model:
        env["ISIM_DEVICE"] = a.model
    if a.os:
        env["ISIM_OS_VERSION"] = a.os
    return subprocess.call([sim.isim_bin(), "run", app] + list(a.args or []), env=env)


def cmd_test(a) -> int:
    argv = [sim.isim_bin(), "test"]
    if a.workspace:
        argv += ["-workspace", a.workspace]
    elif a.project:
        argv += ["-project", a.project]
    if a.scheme:
        argv += ["-scheme", a.scheme]
    for t in a.only_testing or []:
        argv.append(f"-only-testing:{t}")
    if a.result_bundle:
        argv += ["-resultBundlePath", a.result_bundle]
    return subprocess.call(argv)


def _sources_mtime(root: Path) -> float:
    latest = 0.0
    for ext in ("*.swift", "*.m", "*.mm", "*.h", "*.c", "*.cpp", "*.storyboard", "*.xib", "*.xcassets", "*.strings",
                "*.xcstrings", "*.plist", "*.pbxproj", "Package.swift"):
        for p in root.rglob(ext):
            if "/build/" in str(p) or "/.build/" in str(p):
                continue
            try:
                latest = max(latest, p.stat().st_mtime)
            except OSError:
                pass
    return latest


def cmd_dev(a) -> int:
    """Rebuild and relaunch on every source change (a relaunch, not in-process hot reload; ROADMAP.md)."""
    root = Path(a.project or a.workspace or ".").resolve().parent
    d = sim.get(a.device) if a.device else None
    if d is None:
        try:
            d = sim.get("dev")
        except LookupError:
            d = sim.create("dev", a.model or "iphone16pro", a.os)
    last = -1.0
    print(f"watching {root} (Ctrl-C to stop)")
    try:
        while True:
            m = _sources_mtime(root)
            if m != last:
                last = m
                code, app = _do_build(a)
                if code == 0 and app:
                    if d.refresh().state == "Booted":
                        sim.shutdown(d)
                    sim.boot(d, app=app, args=a.args, window=a.window)
                    print(f"[dev] relaunched {Path(app).name} on {d.name} at {time.strftime('%H:%M:%S')}")
                else:
                    print("[dev] build failed; waiting for the next change")
            time.sleep(a.interval)
    except KeyboardInterrupt:
        sim.shutdown(d)
        return 0


# ------------------------------------------------------------------------------------------------ observing / driving
def cmd_screenshot(a) -> int:
    print(sim.screenshot(sim.get(a.device), a.path))
    return 0


def cmd_record(a) -> int:
    """Video from periodic screenshots (isim has no video capture command yet), encoded with ffmpeg."""
    if not which("ffmpeg"):
        return _unsupported("ios record needs ffmpeg")
    d = sim.get(a.device)
    tmp = Path(tempfile.mkdtemp(prefix="orchard-rec-"))
    frames, start = 0, time.monotonic()
    try:
        while time.monotonic() - start < a.seconds:
            sim.screenshot(d, tmp / f"f{frames:05d}.png")
            frames += 1
    except KeyboardInterrupt:
        pass
    fps = max(1, round(frames / max(0.1, time.monotonic() - start)))
    r = run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "f%05d.png"),
             "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", a.path])
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"{a.path}: {frames} frames at {fps} fps" if r.ok else r.tail())
    return 0 if r.ok else 1


def cmd_logs(a) -> int:
    d = sim.get(a.device)
    if not a.follow:
        print(sim.logs(d, a.lines))
        return 0
    with open(d.log, errors="replace") as f:
        f.seek(0, 2)
        try:
            while True:
                line = f.readline()
                if line:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                else:
                    time.sleep(0.2)
        except KeyboardInterrupt:
            return 0


def cmd_ui(a) -> int:
    d = sim.get(a.device)
    if a.views:
        print(sim.view_tree(d))
        return 0
    els = sim.snapshot(d)
    if a.json:
        _print(els, True)
    else:
        for e in els:
            text = " ".join(f'{k}="{e[k]}"' for k in ("identifier", "label", "value", "placeholder") if e[k])
            print(f"{e['ref']:6} {'  ' * e['depth']}{e['type']} ({e['x']:.0f},{e['y']:.0f} {e['width']:.0f}x{e['height']:.0f}) {text}")
    return 0


def _element_center(d, target: str) -> tuple[float, float]:
    els = sim.snapshot(d)
    for e in els:
        if target in (e["ref"], e["identifier"], e["label"]):
            return e["x"] + e["width"] / 2, e["y"] + e["height"] / 2
    raise LookupError(f"no element {target!r} on screen (ios ui)")


def cmd_tap(a) -> int:
    d = sim.get(a.device)
    if a.y is not None:
        sim.send(d, f"tap {a.target} {a.y}")
    else:
        x, y = _element_center(d, a.target)
        sim.send(d, f"tap {x:.1f} {y:.1f}")
    return 0


def cmd_swipe(a) -> int:
    sim.send(sim.get(a.device), f"drag {a.x1} {a.y1} {a.x2} {a.y2} {a.seconds}")
    return 0


def cmd_type(a) -> int:
    sim.send(sim.get(a.device), "type " + a.text.replace(";", "\\;"))
    return 0


def cmd_send(a) -> int:
    sim.send(sim.get(a.device), a.command)
    return 0


def cmd_openurl(a) -> int:
    sim.send(sim.get(a.device), f"openurl {a.url}")
    return 0


def lldb_env() -> dict[str, str]:
    """Swift 6.2.4's LLDB links libpython3.12 and libxml2.so.2. Hosts without them (Kali, Debian testing) get the copies
    the installer puts under the orchard prefix; isim debug passes them to LLDB only (the app does not inherit them)."""
    env: dict[str, str] = {}
    prefix = Path(os.environ.get("ORCHARD_PREFIX", "/opt/orchard"))
    py = prefix / "python3.12"
    libs = []
    if (py / "lib" / "libpython3.12.so.1.0").exists() and not any(
            Path(d, "libpython3.12.so.1.0").exists() for d in ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib")):
        libs.append(str(py / "lib"))
        env["ISIM_LLDB_PYTHONHOME"] = str(py)
    xml = Path(os.environ.get("ORCHARD_TOOLCHAIN_LIBXML2", "/opt/libxml2/lib"))
    if (xml / "libxml2.so.2").exists() and not any(
            Path(d, "libxml2.so.2").exists() for d in ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib")):
        libs.append(str(xml))
    if libs:
        env["ISIM_LLDB_LIBRARY_PATH"] = ":".join(libs)
    return env


def cmd_debug(a) -> int:
    """Source-level debugging with Swift's LLDB: isim debug (breakpoints on Swift/C/ObjC lines, bt, frame variable,
    Swift expr/po). Build the app in Debug first (ios build; Debug is the default)."""
    argv = [sim.isim_bin(), "debug"]
    if a.attach:
        argv += ["--attach", str(a.attach)]
    for c in a.command or []:
        argv += ["-o", c]
    if a.batch:
        argv.append("-b")
    if a.headless:
        argv.append("--headless")
    if a.app and not a.attach:
        argv.append(a.app)
    env = {**os.environ, **lldb_env()}
    if a.device and a.device != "booted":
        d = sim.get(a.device)
        env.setdefault("ISIM_DATA", str(d.data))
    return subprocess.call(argv, env=env)


def cmd_archive(a) -> int:
    return _unsupported(DEVICE_BUILD_MSG.replace("ios build -sdk iphoneos", "ios archive"))


def cmd_export(a) -> int:
    return _unsupported(DEVICE_BUILD_MSG.replace("ios build -sdk iphoneos", "ios export"))


# ------------------------------------------------------------------------------------------------ registration
def _project_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("-project", dest="project")
    p.add_argument("-workspace", dest="workspace")
    p.add_argument("-scheme", dest="scheme")
    p.add_argument("-target", dest="target")
    p.add_argument("-configuration", dest="configuration", default="Debug")
    p.add_argument("-sdk", dest="sdk", default="iphonesimulator")
    p.add_argument("-destination", dest="destination")
    p.add_argument("-o", dest="output")


def register(sub) -> None:
    s = sub.add_parser("setup", help="install or update the toolchain (scripts/install.sh)")
    s.add_argument("--yes", action="store_true")
    s.set_defaults(func=cmd_setup)

    sdk = sub.add_parser("sdk", help="SDKs").add_subparsers(dest="sdk_cmd", required=True)
    x = sdk.add_parser("list")
    x.add_argument("--json", action="store_true")
    x.set_defaults(func=cmd_sdk_list)

    dev = sub.add_parser("device", help="physical devices").add_subparsers(dest="device_cmd", required=True)
    dev.add_parser("list").set_defaults(func=cmd_device_list)

    simp = sub.add_parser("simulator", aliases=["sim"], help="simulator devices (like xcrun simctl)")
    ss = simp.add_subparsers(dest="sim_cmd", required=True)
    x = ss.add_parser("list")
    x.add_argument("--json", action="store_true")
    x.set_defaults(func=cmd_sim_list)
    x = ss.add_parser("create")
    x.add_argument("name")
    x.add_argument("--model", default="iphone16pro", choices=sorted(DEVICES))
    x.add_argument("--os")
    x.set_defaults(func=cmd_sim_create)
    x = ss.add_parser("boot")
    x.add_argument("device")
    x.add_argument("--app", help="run this .app alone instead of the home screen")
    x.add_argument("--window", action="store_true", help="show the device window (needs a display)")
    x.add_argument("args", nargs="*")
    x.set_defaults(func=cmd_sim_boot)
    for name, f in (("shutdown", cmd_sim_shutdown), ("erase", cmd_sim_erase), ("delete", cmd_sim_delete)):
        x = ss.add_parser(name)
        x.add_argument("device")
        x.set_defaults(func=f)
    x = ss.add_parser("snapshot", help="save / restore / list device-data snapshots")
    x.add_argument("action", choices=["save", "restore", "list"])
    x.add_argument("device")
    x.add_argument("name", nargs="?", default="default")
    x.set_defaults(func=cmd_sim_snapshot)

    x = sub.add_parser("install")
    x.add_argument("app")
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_install)
    x = sub.add_parser("uninstall")
    x.add_argument("name")
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_uninstall)

    x = sub.add_parser("build", help="build an Xcode project/workspace (isim build; xcodebuild-style options)")
    _project_args(x)
    x.set_defaults(func=cmd_build)
    x = sub.add_parser("run", help="build (unless --app) and run an app")
    _project_args(x)
    x.add_argument("--app")
    x.add_argument("--device")
    x.add_argument("--model")
    x.add_argument("--os")
    x.add_argument("--window", action="store_true")
    x.add_argument("--session", action="store_true", help="keep it running on the 'agent' device for screenshot/ui/tap")
    x.add_argument("args", nargs="*")
    x.set_defaults(func=cmd_run)
    x = sub.add_parser("dev", help="rebuild + relaunch on every change")
    _project_args(x)
    x.add_argument("--device")
    x.add_argument("--model")
    x.add_argument("--os")
    x.add_argument("--window", action="store_true")
    x.add_argument("--watch", action="store_true", help="(default behaviour; accepted for familiarity)")
    x.add_argument("--interval", type=float, default=1.0)
    x.add_argument("args", nargs="*")
    x.set_defaults(func=cmd_dev)
    x = sub.add_parser("test", help="run XCTest / Swift Testing / XCUITest (isim test)")
    _project_args(x)
    x.add_argument("-only-testing", dest="only_testing", action="append")
    x.add_argument("-resultBundlePath", dest="result_bundle")
    x.set_defaults(func=cmd_test)

    x = sub.add_parser("screenshot")
    x.add_argument("path", nargs="?", default="screenshot.png")
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_screenshot)
    x = sub.add_parser("record")
    x.add_argument("path", nargs="?", default="recording.mp4")
    x.add_argument("--seconds", type=float, default=10)
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_record)
    x = sub.add_parser("logs")
    x.add_argument("--device", default="booted")
    x.add_argument("-n", "--lines", type=int, default=200)
    x.add_argument("-f", "--follow", action="store_true")
    x.set_defaults(func=cmd_logs)
    x = sub.add_parser("ui", help="the accessibility tree (refs @eN for tap)")
    x.add_argument("--device", default="booted")
    x.add_argument("--json", action="store_true")
    x.add_argument("--views", action="store_true", help="the UIView tree instead")
    x.set_defaults(func=cmd_ui)
    x = sub.add_parser("tap", help="tap an element (@eN, identifier, label) or a point (X Y)")
    x.add_argument("target")
    x.add_argument("y", nargs="?")
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_tap)
    x = sub.add_parser("swipe")
    for k in ("x1", "y1", "x2", "y2"):
        x.add_argument(k, type=float)
    x.add_argument("--seconds", type=float, default=0.3)
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_swipe)
    x = sub.add_parser("type")
    x.add_argument("text")
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_type)
    x = sub.add_parser("send", help="send a raw isim script command")
    x.add_argument("command")
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_send)
    x = sub.add_parser("openurl")
    x.add_argument("url")
    x.add_argument("--device", default="booted")
    x.set_defaults(func=cmd_openurl)
    x = sub.add_parser("debug", help="debug an app with LLDB (breakpoints, bt, frame variable, Swift expr)")
    x.add_argument("app", nargs="?", help="the .app (a Debug build)")
    x.add_argument("--attach", type=int, metavar="PID", help="attach to a running app (isim run --wait-for-debugger)")
    x.add_argument("-o", "--command", action="append", help="an LLDB command to run (repeatable)")
    x.add_argument("-b", "--batch", action="store_true", help="exit after the -o commands")
    x.add_argument("--headless", action="store_true")
    x.add_argument("--device", default="booted", help="an orchard device whose data to use")
    x.set_defaults(func=cmd_debug)
    sub.add_parser("archive").set_defaults(func=cmd_archive)
    sub.add_parser("export").set_defaults(func=cmd_export)
    from .native import register as register_native
    register_native(sub, _project_args)
    from .kotlin import register as register_kotlin
    register_kotlin(sub)
