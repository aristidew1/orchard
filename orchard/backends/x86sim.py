"""x86sim backend: Apple's real iOS simulator runtime on Linux (opt-in, for personal use only).

x86sim (https://github.com/x86sim/x86sim, GPL-3.0-or-later) runs Apple's own arm64 iOS 27 simulator runtimes on
x86-64 Linux: a Darling fork for the Mach-O/XNU layer, an arm64 translator, Metal on Vulkan (or the CPU). The app
runs on Apple's UIKit, SwiftUI and Foundation, not on re-implementations, so behaviour is Apple's by construction.

Licence boundary: Apple's simulator runtime and the parts of Xcode x86sim needs come from Apple and are licensed
for Apple-branded hardware only (Xcode and Apple SDKs Agreement). This backend is therefore never the default, is
meant for the user's own machine, and orchard never commits, uploads or redistributes anything from Apple. isim
remains the backend for everything published (CI, releases, documentation numbers).

What it can do here:
- run apps built with Apple's SDK for the arm64 iOS Simulator (x86sim refuses x86_64-only binaries). The Xcode
  reference workflow keeps the corpus apps it builds (`ios bench run --keep-apps`); run them with
  `ios bench run --backend x86sim --prebuilt bench/results/<reference run>`;
- build: only once Apple's iOS SDK is set up from the user's Xcode.xip (`x86sim dev setup sdk --xip ...`); until then
  build() reports that precisely.
"""

from __future__ import annotations

import json
import os
import plistlib
import threading
import time
from pathlib import Path
from typing import Any

from ..procmon import monitor
from ..util import run, which
from . import BuildOutcome, DeviceSpec, LaunchOutcome, TestOutcome

DEVICE_PREFIX = "orchard"


def _find_x86sim() -> list[str]:
    exe = os.environ.get("ORCHARD_X86SIM") or which("x86sim")
    if not exe:
        cands = sorted(Path.home().glob("x86sim/x86sim-*-x86_64.AppImage")) + sorted(Path("/root/x86sim").glob("x86sim-*-x86_64.AppImage"))
        exe = str(cands[-1]) if cands else "x86sim"
    # The AppImage dispatches on its first argument; a checkout's cli/x86sim does not need it.
    return [exe, "x86sim"] if exe.endswith(".AppImage") else [exe]


class X86simBackend:
    name = "x86sim"

    def __init__(self, x86sim: list[str] | None = None):
        self.cmd = x86sim or _find_x86sim()
        self.env = {"APPIMAGE_EXTRACT_AND_RUN": "1"}  # WSL and containers often lack FUSE for AppImages
        self.device_spec: DeviceSpec | None = None
        self._phones: dict[str, str] = {}

    def x(self, *args: str, phone: str | None = None, timeout: float = 600):
        argv = self.cmd + (["--phone", phone] if phone else []) + list(args)
        return run(argv, env=self.env, timeout=timeout)

    def describe(self) -> dict[str, Any]:
        v = self.x("version", timeout=60)
        rt = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "x86sim" / "runtimes"
        return {"backend": self.name, "x86sim": self.cmd[0], "version": (v.stdout or v.stderr).strip().splitlines()[:1],
                "runtimes": sorted(d.name for d in rt.iterdir() if d.name.split("-")[0] in ("ios", "tvos", "watchos", "xros")) if rt.is_dir() else [],
                "licence_note": "Apple's simulator runtime on non-Apple hardware: personal use only, never published"}

    # -- build -------------------------------------------------------------------------------
    def _sdk_ready(self) -> bool:
        st = self.x("dev", "status", timeout=120)
        return st.ok and "sdk" in (st.stdout or "").lower() and "missing" not in (st.stdout or "").lower()

    def build(self, workdir: Path, project: str, scheme: str, configuration: str = "Debug",
              out_dir: Path | None = None, timeout: float = 3600) -> BuildOutcome:
        if not self._sdk_ready():
            msg = ("x86sim builds need Apple's iOS SDK from the user's Xcode.xip (x86sim dev setup sdk --xip Xcode.xip); "
                   "run apps built by Xcode instead: ios bench run --backend x86sim --prebuilt <reference run>")
            return BuildOutcome(False, 0.0, 2, None, [msg], [], msg, [])
        kind = "-workspace" if project.endswith(".xcworkspace") else "-project"
        argv = self.cmd + ["dev", "xcodebuild", kind, project, "-scheme", scheme, "-configuration", configuration,
                           "-destination", "generic/platform=iOS Simulator", "build"]
        r = run(argv, cwd=workdir, env=self.env, timeout=timeout)
        from .common import diagnostics
        errors, warnings = diagnostics(r.stdout + "\n" + r.stderr)
        apps = sorted(Path(workdir).rglob(f"{configuration}-iphonesimulator/*.app"))
        app = str(apps[0]) if apps else None
        return BuildOutcome(r.ok and app is not None, round(r.seconds, 2), r.returncode, app, errors, warnings, r.tail(60), argv)

    # -- devices ----------------------------------------------------------------------------
    def device(self, spec: DeviceSpec) -> str:
        name = f"{DEVICE_PREFIX}-{spec.key}"
        if name in self._phones:
            return name
        listing = self.x("device", "list", timeout=120).stdout or ""
        if name not in listing:
            r = self.x("device", "create", "--model", spec.apple_name, name, timeout=300)
            if not r.ok:
                raise RuntimeError(f"x86sim device create {spec.apple_name}: {(r.stderr or r.stdout)[-400:]}")
        self.x("start", name, "--wait", "1800", timeout=2400)
        w = self.x("wait", "home", "1800", phone=name, timeout=2400)
        if not w.ok:
            raise RuntimeError(f"x86sim {name}: home screen not reached: {(w.stderr or w.stdout)[-400:]}")
        # The same fixed status bar as the Xcode reference (simctl status_bar override) and isim (ISIM_STATUS_TIME).
        self.x("status_bar", "override", "--time", "9:41", "--dataNetwork", "wifi", "--wifiBars", "3",
               "--cellularBars", "4", "--batteryState", "charged", "--batteryLevel", "100", phone=name)
        self._phones[name] = spec.os
        return name

    def shutdown_all(self) -> None:
        for name in list(self._phones):
            self.x("stop", name, timeout=300)
        self._phones.clear()

    @staticmethod
    def _bundle_id(app: Path) -> str:
        with open(app / "Info.plist", "rb") as f:
            return plistlib.load(f)["CFBundleIdentifier"]

    def launch(self, app: str | Path, *, args: list[str] | None = None, device: DeviceSpec | None = None,
               appearance: str = "light", screenshots: list[tuple[float, str]] | None = None,
               timeout: float = 120, stop_when: str | None = None, script_extra: str = "") -> LaunchOutcome:
        device = device or self.device_spec or DeviceSpec()
        app = Path(app)
        phone = self.device(device)
        bid = self._bundle_id(app)
        self.x("terminate", bid, phone=phone, timeout=120)
        self.x("uninstall", bid, phone=phone, timeout=300)
        inst = self.x("install", str(app), phone=phone, timeout=900)
        if not inst.ok:
            return LaunchOutcome(False, inst.returncode, 0.0, False, False,
                                 [f"x86sim install failed: {(inst.stderr or inst.stdout)[-600:]}"])
        self.x("ui", "appearance", appearance, phone=phone, timeout=120)
        argv = self.cmd + ["--phone", phone, "launch", "--console", "--terminate-running-process", "--env", "TZ=UTC",
                           bid] + list(args or [])
        # Translated code is several times slower than native: allow more time than on a Mac.
        timeout = timeout * 4
        shots: list[str] = []
        if screenshots:
            start = time.monotonic()
            holder: dict[str, Any] = {}
            th = threading.Thread(target=lambda: holder.setdefault("m", monitor(argv, env=self.env, timeout=timeout)),
                                  daemon=True)
            th.start()
            for at, path in screenshots:
                delay = start + at * 3 - time.monotonic()   # same spacing, scaled for translation
                if delay > 0:
                    time.sleep(delay)
                self.x("screenshot", path, phone=phone, timeout=120)
                if Path(path).exists():
                    shots.append(path)
            self.x("terminate", bid, phone=phone, timeout=120)
            th.join(60)
            m = holder["m"]
        else:
            m = monitor(argv, env=self.env, timeout=timeout, stop_when=stop_when)
            self.x("terminate", bid, phone=phone, timeout=120)
        events = {}
        for t, line in m.lines:
            if "ORCHARD-" in line:
                key = line.split("{", 1)[0].strip().split("ORCHARD-", 1)[1]
                events.setdefault(key, round(t, 3))
        crashed = any(s in m.stdout for s in ("Fatal error:", "terminating due to uncaught exception", "Segmentation fault"))
        lines = [l for _, l in m.lines]
        return LaunchOutcome(not crashed and not m.timed_out, m.returncode, round(m.seconds, 3), m.timed_out, crashed,
                             lines, events, m.peak_rss_mb, m.cpu_seconds, shots)

    def test(self, workdir: Path, project: str, scheme: str, device: DeviceSpec | None = None,
             timeout: float = 3600) -> TestOutcome:
        msg = "x86sim: test runs are not wired into orchard yet (x86sim test runs xctest bundles built by Xcode)"
        return TestOutcome(False, 0.0, 2, {}, msg)

    def toolchain_env(self) -> dict[str, str]:
        return {}

    def info(self) -> str:
        return json.dumps(self.describe())
