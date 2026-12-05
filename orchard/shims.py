"""`xcrun` and `xcodebuild` shims for scripts written for macOS (fastlane lanes, React Native / Flutter CLIs, CI
scripts). Put `$ORCHARD_HOME/scripts/shims` first on PATH to use them.

They translate the common invocations to isim / orchard and fail loudly (exit 72, like xcrun's "unable to find
utility") on anything they do not implement. They never pretend: `-sdk iphoneos` builds are refused with the reason.
"""

from __future__ import annotations

import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path

from . import sim
from .backends import DEVICES
from .commands import DEVICE_BUILD_MSG

UNSUPPORTED = 72


def _die(msg: str, code: int = UNSUPPORTED) -> int:
    print(f"orchard shim: {msg}", file=sys.stderr)
    return code


def _isim(*args: str, env: dict | None = None) -> int:
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.call([sim.isim_bin(), *args], env=e)


def _sdk_path() -> str:
    out = subprocess.run([sim.isim_bin(), "toolchain", "status"], capture_output=True, text=True).stdout
    real = Path(os.path.realpath(sim.isim_bin()))
    for cand in (real.parent.parent / "sdk", real.parent.parent / "out" / "sdk", real.parent.parent / "SDK"):
        if cand.is_dir():
            return str(cand)
    return out.strip() or ""


# ------------------------------------------------------------------------------------------------ xcrun
def xcrun(argv: list[str]) -> int:
    sdk = None
    while argv and argv[0].startswith("-"):
        a = argv.pop(0)
        if a in ("--sdk", "-sdk"):
            sdk = argv.pop(0)
        elif a == "--show-sdk-path":
            if sdk and sdk.startswith("iphoneos"):
                return _die("no iphoneos SDK on Linux: " + DEVICE_BUILD_MSG)
            print(_sdk_path())
            return 0
        elif a in ("--show-sdk-platform-version", "--show-sdk-version"):
            print(os.environ.get("ORCHARD_SDK_VERSION", "18.0"))
            return 0
        elif a in ("--find", "-f"):
            tool = argv.pop(0)
            found = {"swiftc": "swiftc", "clang": "clang", "simctl": "simctl"}.get(tool)
            if not found:
                return _die(f"unable to find utility \"{tool}\"")
            print(f"orchard-shim:{found}")
            return 0
        elif a in ("-v", "--verbose", "-n", "--no-cache", "-l", "--log", "-r", "--run"):
            continue
        else:
            return _die(f"xcrun option {a} not supported")
    if not argv:
        return _die("usage: xcrun [--sdk SDK] TOOL ARGS…", 64)
    tool, rest = argv[0], argv[1:]
    if sdk and sdk.startswith("iphoneos") and tool in ("swiftc", "clang", "clang++", "cc", "ld"):
        return _die(DEVICE_BUILD_MSG)
    if tool == "simctl":
        return simctl(rest)
    if tool == "swiftc":
        return _isim("swiftc", *rest)
    if tool in ("clang", "cc", "clang++"):
        return _isim("cc", *rest)
    if tool in ("xcodebuild",):
        return xcodebuild(rest)
    return _die(f"unable to find utility \"{tool}\", not a developer tool or in PATH")


# ------------------------------------------------------------------------------------------------ simctl
def _dev(ident: str) -> sim.Device:
    return sim.get(ident)


def simctl(argv: list[str]) -> int:
    if not argv:
        return _die("usage: simctl COMMAND", 64)
    cmd, a = argv[0], argv[1:]
    try:
        if cmd == "list":
            as_json = "-j" in a or "--json" in a
            devs = sim.list_devices()
            if as_json:
                by_rt: dict[str, list] = {}
                for d in devs:
                    by_rt.setdefault(f"com.apple.CoreSimulator.SimRuntime.iOS-{d.os}-0", []).append(
                        {"udid": d.udid, "name": d.name, "state": d.state, "isAvailable": True,
                         "deviceTypeIdentifier": f"orchard.{d.model}", "dataPath": str(d.data), "logPath": str(d.log)})
                print(json.dumps({"devices": by_rt, "runtimes": [
                    {"identifier": f"com.apple.CoreSimulator.SimRuntime.iOS-{v}-0", "name": f"iOS {v}", "version": f"{v}.0",
                     "isAvailable": True, "platform": "iOS"} for v in ("17", "18", "26", "27")],
                    "devicetypes": [{"identifier": f"orchard.{k}", "name": v.apple_name} for k, v in DEVICES.items()]}, indent=2))
            else:
                print("== Devices ==")
                for d in devs:
                    print(f"    {d.name} ({d.udid}) ({d.state})")
            return 0
        if cmd == "create":
            name, dtype = a[0], (a[1] if len(a) > 1 else "iphone16pro")
            model = next((k for k, v in DEVICES.items() if dtype in (k, v.apple_name, f"orchard.{k}")), None)
            if model is None:
                return _die(f"unknown device type {dtype}")
            os_v = None
            if len(a) > 2:
                os_v = a[2].rsplit("iOS-", 1)[-1].split("-")[0].split(".")[0] if "iOS" in a[2] else a[2].split(".")[0]
            print(sim.create(name, model, os_v).udid)
            return 0
        if cmd == "boot":
            sim.boot(_dev(a[0]))
            return 0
        if cmd == "bootstatus":
            d = _dev(a[0])
            return 0 if d.refresh().state == "Booted" else 1
        if cmd == "shutdown":
            for d in (sim.list_devices() if a[0] == "all" else [_dev(a[0])]):
                sim.shutdown(d)
            return 0
        if cmd == "erase":
            for d in (sim.list_devices() if a[0] == "all" else [_dev(a[0])]):
                sim.erase(d)
            return 0
        if cmd == "delete":
            for d in (sim.list_devices() if a[0] in ("all", "unavailable") else [_dev(a[0])]):
                sim.delete(d)
            return 0
        if cmd == "install":
            print(sim.install(_dev(a[0]), a[1]))
            return 0
        if cmd == "uninstall":
            sim.uninstall(_dev(a[0]), a[1])
            return 0
        if cmd == "launch":
            opts = [x for x in a if x.startswith("--")]
            pos = [x for x in a if not x.startswith("--")]
            d, bid, args = _dev(pos[0]), pos[1], pos[2:]
            if d.refresh().state == "Booted" and d.mode == "springboard" and not args:
                sim.send(d, f"launch {bid}")
                print(f"{bid}: {d.pid}")
                return 0
            apps = {}
            for app in (d.data / "Applications").glob("*.app"):
                with open(app / "Info.plist", "rb") as f:
                    apps[plistlib.load(f)["CFBundleIdentifier"]] = str(app)
            if bid not in apps:
                return _die(f"{bid} is not installed", 1)
            if d.state == "Booted":
                sim.shutdown(d)
            sim.boot(d, app=apps[bid], args=args)
            print(f"{bid}: {d.pid}")
            if "--console" in opts or "--console-pty" in opts:
                return subprocess.call(["tail", "-n", "+1", "-f", str(d.log)])
            return 0
        if cmd == "terminate":
            d = _dev(a[0])
            if d.mode == "app":
                sim.shutdown(d)
            else:
                sim.send(d, f"terminate {a[1]}")
            return 0
        if cmd == "io" and len(a) >= 3 and a[1] == "screenshot":
            path = [x for x in a[2:] if not x.startswith("--")][0]
            sim.screenshot(_dev(a[0]), path)
            return 0
        if cmd == "openurl":
            sim.send(_dev(a[0]), f"openurl {a[1]}")
            return 0
        if cmd == "push":
            d = _dev(a[0])
            bid, payload = (a[1], a[2]) if len(a) > 2 else (None, a[1])
            sim.send(d, f"push {bid} {payload}" if bid else f"push {payload}")
            return 0
        if cmd == "ui" and len(a) >= 3 and a[1] == "appearance":
            sim.send(_dev(a[0]), f"appearance {a[2]}")
            return 0
        if cmd == "location" and len(a) >= 3 and a[1] == "set":
            lat, lon = a[2].split(",")
            sim.send(_dev(a[0]), f"location {lat} {lon}")
            return 0
        if cmd == "status_bar":
            return _die("status_bar override is set at boot on isim: ISIM_STATUS_TIME=9:41 (orchard isim patch)")
        if cmd == "get_app_container":
            d, bid = _dev(a[0]), a[1]
            kind = a[2] if len(a) > 2 else "app"
            if kind == "data":
                print(d.data / "Containers" / bid)
            else:
                for app in (d.data / "Applications").glob("*.app"):
                    with open(app / "Info.plist", "rb") as f:
                        if plistlib.load(f)["CFBundleIdentifier"] == bid:
                            print(app)
                            return 0
                return _die(f"{bid} is not installed", 1)
            return 0
        if cmd == "spawn" and len(a) >= 3 and a[1] == "log":
            print(sim.logs(_dev(a[0]), 500))
            return 0
    except (LookupError, RuntimeError, ValueError, IndexError) as e:
        return _die(str(e), 1)
    return _die(f"simctl {cmd} is not implemented by the orchard shim")


# ------------------------------------------------------------------------------------------------ xcodebuild
def xcodebuild(argv: list[str]) -> int:
    opts: dict[str, str] = {}
    actions: list[str] = []
    settings: list[str] = []
    flags: set[str] = set()
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-project", "-workspace", "-scheme", "-target", "-configuration", "-sdk", "-destination",
                 "-derivedDataPath", "-resultBundlePath", "-archivePath", "-exportPath", "-exportOptionsPlist"):
            opts[a] = argv[i + 1]
            i += 2
            continue
        if a.startswith("-only-testing:") or a.startswith("-skip-testing:"):
            settings.append(a)
        elif a in ("-list", "-showBuildSettings", "-json", "-quiet", "-version", "-showsdks", "-allowProvisioningUpdates",
                   "-exportArchive", "-hideShellScriptEnvironment"):
            flags.add(a)
        elif "=" in a and not a.startswith("-"):
            settings.append(a)
        elif not a.startswith("-"):
            actions.append(a)
        i += 1
    if "-version" in flags:
        print("orchard xcodebuild shim (isim backend)\nBuild version: isim")
        return 0
    if "-showsdks" in flags:
        print("iOS Simulator SDKs:\n\tisim (clean-room)  -sdk iphonesimulator")
        return 0
    sdk = opts.get("-sdk", "")
    dest = opts.get("-destination", "")
    if sdk.startswith("iphoneos") or "generic/platform=iOS," in dest or dest == "generic/platform=iOS" \
            or "archive" in actions or "-exportArchive" in flags:
        return _die(DEVICE_BUILD_MSG, 70)
    base: list[str] = []
    if "-workspace" in opts:
        base += ["-workspace", opts["-workspace"]]
    elif "-project" in opts:
        base += ["-project", opts["-project"]]
    if "-scheme" in opts:
        base += ["-scheme", opts["-scheme"]]
    if "-target" in opts:
        base += ["-target", opts["-target"]]
    if "-list" in flags:
        return _isim("build", *base, "-list", *(["-json"] if "-json" in flags else []))
    if "-showBuildSettings" in flags:
        return _isim("build", *base, "-showBuildSettings", *(["-json"] if "-json" in flags else []))
    actions = actions or ["build"]
    code = 0
    for act in actions:
        if act in ("build", "build-for-testing"):
            out = []
            if "-derivedDataPath" in opts:
                out = ["-o", str(Path(opts["-derivedDataPath"]) / "Build" / "Products" /
                                f"{opts.get('-configuration', 'Debug')}-iphonesimulator")]
            code = _isim("build", *base, "-configuration", opts.get("-configuration", "Debug"), *out)
        elif act in ("test", "test-without-building"):
            extra = [s for s in settings if s.startswith("-only-testing:")]
            if "-resultBundlePath" in opts:
                extra += ["-resultBundlePath", opts["-resultBundlePath"]]
            code = _isim("test", *base, *extra)
        elif act == "clean":
            continue
        else:
            return _die(f"xcodebuild action {act!r} is not implemented by the orchard shim")
        if code:
            return code
    return code


def main_xcrun() -> int:
    return xcrun(sys.argv[1:])


def main_xcodebuild() -> int:
    return xcodebuild(sys.argv[1:])


if __name__ == "__main__":
    tool = Path(sys.argv[0]).name
    sys.exit(main_xcodebuild() if tool == "xcodebuild" else main_xcrun())
