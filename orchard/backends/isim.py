"""isim backend (Linux): build with `isim build`, run headless with `isim run`, test with `isim test`.

Every launch gets fresh device data (`ISIM_DATA`), so runs never touch the user's device and never
depend on each other. Settings go through isim's environment variables, never through argument order.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from ..procmon import monitor
from ..util import run, which
from . import BuildOutcome, DeviceSpec, LaunchOutcome, TestOutcome
from .common import diagnostics, parse_test_cases


class IsimBackend:
    name = "isim"

    def __init__(self, isim: str | None = None, scratch: str | None = None):
        self.isim = isim or os.environ.get("ORCHARD_ISIM") or which("isim", ["/opt/orchard/bin"]) or "isim"
        self.scratch = Path(scratch or os.environ.get("ORCHARD_SCRATCH") or tempfile.gettempdir()) / "orchard-isim"
        self.scratch.mkdir(parents=True, exist_ok=True)

    # -- description -------------------------------------------------------------------------
    def describe(self) -> dict[str, Any]:
        v = run([self.isim, "version"], timeout=30)
        tc = run([self.isim, "toolchain", "status"], timeout=60)
        real = shutil.which(self.isim) or self.isim
        return {"backend": self.name, "isim": real, "version": v.stdout.strip().splitlines()[0] if v.ok else None,
                "version_full": v.stdout.strip(), "toolchain": tc.stdout.strip()[-800:]}

    # -- build -------------------------------------------------------------------------------
    @staticmethod
    def toolchain_env() -> dict[str, str]:
        """Swift 6.2.4's swift-package links libxml2.so.2, which some distributions (Kali, Debian testing) no longer
        ship. A compatible copy is put on LD_LIBRARY_PATH for build steps only, never for running apps: their
        XMLParser loads the host's libxml2 and must get the system one."""
        lib = os.environ.get("ORCHARD_TOOLCHAIN_LIBXML2", "/opt/libxml2/lib")
        system = any(Path(d, "libxml2.so.2").exists() for d in ("/usr/lib/x86_64-linux-gnu", "/usr/lib64", "/usr/lib"))
        if system or not Path(lib, "libxml2.so.2").exists():
            return {}
        cur = os.environ.get("LD_LIBRARY_PATH")
        return {"LD_LIBRARY_PATH": lib + (":" + cur if cur else "")}

    def build(self, workdir: Path, project: str, scheme: str, configuration: str = "Debug",
              out_dir: Path | None = None, timeout: float = 3600) -> BuildOutcome:
        kind = "-workspace" if project.endswith(".xcworkspace") else "-project"
        argv = [self.isim, "build", kind, project, "-scheme", scheme, "-configuration", configuration]
        if out_dir:
            argv += ["-o", str(out_dir)]
        r = run(argv, cwd=workdir, timeout=timeout, env=self.toolchain_env())
        log = r.stdout + "\n" + r.stderr
        errors, warnings = diagnostics(log)
        app = None
        for line in reversed(log.splitlines()):
            if "done:" in line:
                app = line.split("done:", 1)[1].strip()
                break
        ok = r.ok and app is not None
        if not ok and not errors:
            errors = [l.strip() for l in log.splitlines() if "error" in l.lower()][-5:]
        return BuildOutcome(ok, round(r.seconds, 2), r.returncode, app, errors, warnings, r.tail(60), argv)

    # -- launch ------------------------------------------------------------------------------
    def _env(self, device: DeviceSpec, data: Path, script: str | None, appearance: str) -> dict[str, str | None]:
        return {
            "ISIM_DATA": str(data),
            "ISIM_HEADLESS": "1",
            "ISIM_SCRIPT": script,
            "ISIM_DEVICE": device.key,
            "ISIM_OS_VERSION": device.os,
            "ISIM_APPEARANCE": "dark" if appearance == "dark" else None,
            "ISIM_SHOT_SCALE": str(device.scale),
            "ISIM_SKIP_LAUNCH_SCREEN": "1",
            "ISIM_ANIMATIONS": "0",
            "ISIM_LANGUAGES": os.environ.get("ORCHARD_LANGUAGES", "en"),
            "ISIM_LOCALE": os.environ.get("ORCHARD_LOCALE", "en_US"),
            "ISIM_LOCK_TIME": "9:41",
            # same fixed status bar as the reference's `simctl status_bar override --time 9:41` (isim patch; older isim
            # releases ignore it and the status bar is masked by the content score anyway)
            "ISIM_STATUS_TIME": "9:41",
            "TZ": "UTC",
        }

    def launch(self, app: str | Path, *, args: list[str] | None = None, device: DeviceSpec | None = None,
               appearance: str = "light", screenshots: list[tuple[float, str]] | None = None,
               timeout: float = 120, stop_when: str | None = None, script_extra: str = "",
               on_line=None) -> LaunchOutcome:
        """Launch an app headless. `screenshots`: list of (seconds after launch, png path)."""
        device = device or DeviceSpec()
        data = Path(tempfile.mkdtemp(prefix="data-", dir=self.scratch))
        script = None
        if screenshots:
            parts, t = [], 0.0
            for at, path in screenshots:
                parts.append(f"wait {max(0.0, at - t):.2f}")
                parts.append(f"shot {path}")
                t = at
            if script_extra:
                parts.append(script_extra)
            parts.append("quit")
            script = "; ".join(parts)
        elif script_extra:
            script = script_extra + "; quit"
        env = self._env(device, data, script, appearance)
        argv = [self.isim, "run", str(app)] + list(args or [])
        m = monitor(argv, env=env, timeout=timeout, stop_when=stop_when, on_line=on_line)
        shutil.rmtree(data, ignore_errors=True)
        lines = [l for _, l in m.lines]
        events = {}
        for t, line in m.lines:
            if line.startswith("ORCHARD-") or "ORCHARD-EVENT" in line:
                key = line.split("{", 1)[0].strip().split("ORCHARD-", 1)[1]
                events.setdefault(key, round(t, 3))
        crashed = any(s in m.stdout for s in ("Thread 0 Crashed", "Fatal error:", "terminating due to uncaught exception",
                                              "Segmentation fault", "isim: crash", "SIGSEGV", "SIGABRT"))
        shots = [p for _, p in (screenshots or []) if Path(p).exists()]
        ok = not crashed and (m.returncode == 0 or (stop_when is not None and not m.timed_out))
        return LaunchOutcome(ok, m.returncode, round(m.seconds, 3), m.timed_out, crashed, lines, events,
                             m.peak_rss_mb, m.cpu_seconds, shots)

    # -- tests -------------------------------------------------------------------------------
    def test(self, workdir: Path, project: str, scheme: str, device: DeviceSpec | None = None,
             timeout: float = 3600) -> TestOutcome:
        device = device or DeviceSpec()
        kind = "-workspace" if project.endswith(".xcworkspace") else "-project"
        data = Path(tempfile.mkdtemp(prefix="test-", dir=self.scratch))
        argv = [self.isim, "test", kind, project, "-scheme", scheme, "--device", device.key, "--os", device.os]
        r = run(argv, cwd=workdir, timeout=timeout,
                env={**self.toolchain_env(), "ISIM_DATA": str(data), "ISIM_ANIMATIONS": "0", "ISIM_SKIP_LAUNCH_SCREEN": "1",
                     "TZ": "UTC"})
        shutil.rmtree(data, ignore_errors=True)
        log = r.stdout + "\n" + r.stderr
        return TestOutcome(r.returncode == 0, round(r.seconds, 2), r.returncode, parse_test_cases(log), r.tail(80))
