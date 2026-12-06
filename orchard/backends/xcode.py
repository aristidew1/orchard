"""Xcode backend (macOS on Apple hardware only): the reference the Linux backend is measured against.

Builds with `xcodebuild`, runs on a dedicated simulator created with `xcrun simctl` (never the user's
own devices), screenshots with `simctl io`, tests with `xcodebuild test`. The settings mirror the isim
backend's: same device model, iOS major version, appearance, locale, time zone, status bar time and
animations disabled by the apps themselves (`-OrchardNoAnimations YES`).
"""

from __future__ import annotations

import json
import os
import platform
import plistlib
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from ..procmon import monitor
from ..util import run
from . import BuildOutcome, DeviceSpec, LaunchOutcome, TestOutcome
from .common import diagnostics, parse_test_cases

DEVICE_NAME = "orchard-bench"


class XcodeBackend:
    name = "xcode"

    def __init__(self, derived: str | None = None):
        if platform.system() != "Darwin":
            raise RuntimeError("the xcode backend runs only on macOS (Apple hardware); use it for reference runs")
        self.derived = Path(derived or os.environ.get("ORCHARD_DERIVED", tempfile.mkdtemp(prefix="orchard-dd-")))
        self._udid: dict[str, str] = {}
        self.device_spec: DeviceSpec | None = None   # set by the runner: builds target the benchmark's simulator

    def describe(self) -> dict[str, Any]:
        xv = run(["xcodebuild", "-version"]).stdout.strip()
        sw = run(["swiftc", "--version"]).stdout.strip().splitlines()
        rts = run(["xcrun", "simctl", "list", "runtimes", "-j"]).stdout
        return {"backend": self.name, "version": xv.replace("\n", " "), "swift": sw[0] if sw else None,
                "runtimes": [r.get("name") for r in json.loads(rts or "{}").get("runtimes", []) if r.get("isAvailable")]}

    # -- build -------------------------------------------------------------------------------
    def build(self, workdir: Path, project: str, scheme: str, configuration: str = "Debug",
              out_dir: Path | None = None, timeout: float = 3600) -> BuildOutcome:
        kind = "-workspace" if project.endswith(".xcworkspace") else "-project"
        dd = (out_dir or self.derived) / "DerivedData"
        # Like a developer building for the simulator they run: the benchmark device's architecture only
        # (a generic destination would also build x86_64 on Apple silicon).
        dest = f"id={self.device(self.device_spec)}" if self.device_spec else "generic/platform=iOS Simulator"
        # No -sdk: the destination picks each target's SDK, as in Xcode (-sdk iphonesimulator would also force the
        # iOS SDK on an embedded watchOS app's targets).
        argv = ["xcodebuild", kind, project, "-scheme", scheme, "-configuration", configuration,
                "-destination", dest, "-derivedDataPath", str(dd),
                # non-interactive equivalents of trusting a package's macros / plugins in Xcode's UI
                "-skipMacroValidation", "-skipPackagePluginValidation", "build"]
        r = run(argv, cwd=workdir, timeout=timeout)
        log = r.stdout + "\n" + r.stderr
        errors, warnings = diagnostics(log)
        app = None
        products = dd / "Build" / "Products" / f"{configuration}-iphonesimulator"
        if products.is_dir():
            apps = sorted(products.glob("*.app"))
            if apps:
                app = str(apps[0])
        ok = r.ok and app is not None
        return BuildOutcome(ok, round(r.seconds, 2), r.returncode, app, errors, warnings, r.tail(60), argv)

    # -- simulator ---------------------------------------------------------------------------
    def _runtime_for(self, os_major: str) -> str:
        data = json.loads(run(["xcrun", "simctl", "list", "runtimes", "-j"]).stdout)
        cands = [r for r in data["runtimes"] if r.get("isAvailable") and r.get("platform", "iOS") == "iOS"
                 and r["version"].split(".")[0] == os_major]
        if not cands:
            raise RuntimeError(f"no iOS {os_major} simulator runtime installed")
        cands.sort(key=lambda r: [int(x) for x in r["version"].split(".")])
        return cands[-1]["identifier"]

    def device(self, spec: DeviceSpec) -> str:
        key = f"{spec.apple_name}/{spec.os}"
        if key in self._udid:
            return self._udid[key]
        runtime = self._runtime_for(spec.os)
        udid = run(["xcrun", "simctl", "create", f"{DEVICE_NAME}-{spec.key}-{spec.os}", spec.apple_name, runtime]).stdout.strip()
        if not udid:
            raise RuntimeError(f"could not create a {spec.apple_name} simulator on {runtime}")
        run(["xcrun", "simctl", "boot", udid])
        run(["xcrun", "simctl", "bootstatus", udid, "-b"], timeout=600)
        # Same fixed status bar on both sides (isim draws 9:41 when ISIM_LOCK_TIME is set).
        run(["xcrun", "simctl", "status_bar", udid, "override", "--time", "9:41", "--dataNetwork", "wifi",
             "--wifiMode", "active", "--wifiBars", "3", "--cellularMode", "active", "--cellularBars", "4",
             "--batteryState", "charged", "--batteryLevel", "100"])
        self._udid[key] = udid
        return udid

    def shutdown_all(self) -> None:
        for udid in self._udid.values():
            run(["xcrun", "simctl", "shutdown", udid])
            run(["xcrun", "simctl", "delete", udid])
        self._udid.clear()

    @staticmethod
    def _bundle_id(app: Path) -> str:
        with open(app / "Info.plist", "rb") as f:
            return plistlib.load(f)["CFBundleIdentifier"]

    def launch(self, app: str | Path, *, args: list[str] | None = None, device: DeviceSpec | None = None,
               appearance: str = "light", screenshots: list[tuple[float, str]] | None = None,
               timeout: float = 120, stop_when: str | None = None, script_extra: str = "",
               on_line=None) -> LaunchOutcome:
        device = device or DeviceSpec()
        app = Path(app)
        udid = self.device(device)
        bid = self._bundle_id(app)
        run(["xcrun", "simctl", "terminate", udid, bid])
        run(["xcrun", "simctl", "uninstall", udid, bid])
        run(["xcrun", "simctl", "install", udid, str(app)], timeout=300)
        run(["xcrun", "simctl", "ui", udid, "appearance", appearance])
        env = {"SIMCTL_CHILD_TZ": "UTC"}
        argv = ["xcrun", "simctl", "launch", "--console-pty", "--terminate-running-process", udid, bid] + list(args or [])
        shots: list[str] = []
        if screenshots:
            # Launch in the background, take the screenshots on schedule, then terminate.
            import threading
            start = time.monotonic()
            holder: dict[str, Any] = {}
            appeared = threading.Event()

            def seen(line: str) -> None:
                if "ORCHARD-EVENT appear" in line:
                    appeared.set()
                if on_line is not None:
                    on_line(line)

            th = threading.Thread(target=lambda: holder.setdefault("m", monitor(argv, env=env, timeout=timeout,
                                                                                ps_match=f"{app.name}/", on_line=seen)),
                                  daemon=True)
            th.start()
            # Corpus apps print "ORCHARD-EVENT appear" once their screen is up: the shots keep their delays from that
            # moment (a fixed delay from launch caught the home screen on a slow runner: Resources storyboard-light in
            # run 47582362072). Apps that print nothing (real-world apps) keep the delays from launch.
            if appeared.wait(timeout=min(20.0, timeout)):
                start = time.monotonic() - 1.0   # the shots' delays assume ~1 s from launch to first appearance
            elif time.monotonic() > start + screenshots[0][0]:
                start = time.monotonic() - screenshots[0][0]   # no marker: keep the shots' spacing from now
            for at, path in screenshots:
                delay = start + at - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                run(["xcrun", "simctl", "io", udid, "screenshot", "--type=png", path])
                if Path(path).exists():
                    shots.append(path)
            run(["xcrun", "simctl", "terminate", udid, bid])
            th.join(30)
            m = holder["m"]
        else:
            m = monitor(argv, env=env, timeout=timeout, ps_match=f"{app.name}/", stop_when=stop_when, on_line=on_line)
            run(["xcrun", "simctl", "terminate", udid, bid])
        events = {}
        for t, line in m.lines:
            if "ORCHARD-" in line:
                key = line.split("{", 1)[0].strip().split("ORCHARD-", 1)[1]
                events.setdefault(key, round(t, 3))
        crashed = any(s in m.stdout for s in ("Fatal error:", "terminating due to uncaught exception", "Segmentation fault"))
        lines = [l for _, l in m.lines]
        return LaunchOutcome(not crashed and not m.timed_out, m.returncode, round(m.seconds, 3), m.timed_out, crashed,
                             lines, events, m.peak_rss_mb, m.cpu_seconds, shots)

    # -- tests -------------------------------------------------------------------------------
    def test(self, workdir: Path, project: str, scheme: str, device: DeviceSpec | None = None,
             timeout: float = 3600) -> TestOutcome:
        device = device or DeviceSpec()
        udid = self.device(device)
        kind = "-workspace" if project.endswith(".xcworkspace") else "-project"
        rb = Path(tempfile.mkdtemp(prefix="orchard-xcresult-")) / "result.xcresult"
        argv = ["xcodebuild", kind, project, "-scheme", scheme, "-destination", f"id={udid}",
                "-derivedDataPath", str(self.derived / "DerivedData-test"), "-resultBundlePath", str(rb), "test"]
        r = run(argv, cwd=workdir, timeout=timeout)
        log = r.stdout + "\n" + r.stderr
        return TestOutcome(r.returncode == 0, round(r.seconds, 2), r.returncode, parse_test_cases(log), r.tail(80))
