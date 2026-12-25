"""Runs the corpus on one backend and writes a self-describing result directory:

results/<run>/run.json                 backend, host, toolchain versions, settings
results/<run>/<app>/build.json         clean + incremental build: success, time, diagnostics
results/<run>/<app>/binary.json        Mach-O facts of the main executable
results/<run>/<app>/bundle.json        files in the .app, Info.plist keys and selected values
results/<run>/<app>/launch.json        launch outcome, marker times, peak RSS, CPU (per repeat)
results/<run>/<app>/probes.json        probe key -> value (probe apps), plus stability
results/<run>/<app>/screens/*.png      screenshots (screens apps) + screens.json
results/<run>/<app>/tests.json         per-test outcome
results/<run>/compile_probes.json      per-snippet compile result

Nothing here interprets results: comparison and scoring live in `compare` and `scores`.
"""

from __future__ import annotations

import hashlib
import json
import os
import plistlib
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from .. import __version__
from ..backends import DEVICES, DeviceSpec, get_backend
from ..macho import analyze, bundle_listing
from ..util import copy_tree, host_info, now_iso, run, which, write_json
from . import BENCH_DIR
from .corpus import Corpus, CorpusApp, load

INFO_VALUE_KEYS = ["CFBundleIdentifier", "CFBundleExecutable", "CFBundleName", "CFBundleDisplayName", "CFBundlePackageType",
                   "CFBundleShortVersionString", "CFBundleVersion", "CFBundleSupportedPlatforms", "MinimumOSVersion",
                   "UIDeviceFamily", "UIRequiredDeviceCapabilities", "UILaunchScreen", "UIApplicationSceneManifest",
                   "UISupportedInterfaceOrientations", "DTPlatformName", "CFBundleDevelopmentRegion", "LSRequiresIPhoneOS"]


def parse_probes(lines: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    probes: dict[str, Any] = {}
    meta: dict[str, Any] = {"begin": False, "done": None, "bad_lines": 0}
    for line in lines:
        if "ORCHARD-PROBE-BEGIN" in line:
            meta["begin"] = True
        elif "ORCHARD-PROBE-DONE" in line:
            try:
                meta["done"] = json.loads(line.split("ORCHARD-PROBE-DONE", 1)[1])["count"]
            except (ValueError, KeyError):
                meta["done"] = -1
        elif "ORCHARD-PROBE " in line:
            try:
                rec = json.loads(line.split("ORCHARD-PROBE ", 1)[1])
                probes[rec["k"]] = rec["v"]
            except (ValueError, KeyError):
                meta["bad_lines"] += 1
    return probes, meta


def info_plist(app: Path) -> dict[str, Any]:
    p = app / "Info.plist"
    if not p.exists():
        return {"present": False}
    with open(p, "rb") as f:
        d = plistlib.load(f)
    return {"present": True, "keys": sorted(d.keys()),
            "values": {k: d[k] for k in INFO_VALUE_KEYS if k in d}}


def _loadavg() -> list[float] | None:
    try:
        return [round(x, 2) for x in os.getloadavg()]
    except (AttributeError, OSError):
        return None


class Runner:
    def __init__(self, backend_name: str, out: Path, corpus: Corpus | None = None, device: str | None = None,
                 os_version: str | None = None, repeats: int | None = None, log=print, keep_apps: bool = False,
                 prebuilt: Path | None = None):
        self.corpus = corpus or load()
        d = self.corpus.defaults
        self.backend = get_backend(backend_name)
        spec = DEVICES.get(device or d.get("device", "iphone16pro"), DeviceSpec())
        self.device = DeviceSpec(spec.key, spec.apple_name, os_version or str(d.get("os", spec.os)), spec.scale)
        self.repeats = repeats if repeats is not None else int(d.get("repeats", 2))
        self.repeats_given = repeats is not None   # --repeats wins over an app's own count (fluidity)
        self.locale_args = list(d.get("locale_args", []))
        if hasattr(self.backend, "device_spec"):
            self.backend.device_spec = self.device
        if hasattr(self.backend, "run_os"):
            # the iOS the run is for, kept while build-only apps are built without a device: x86sim picks the SDK
            # (and so the Swift) by it, as the reference builds them with the Xcode of that iOS
            self.backend.run_os = self.device.os
        self.out = out
        self.log = log
        self.scratch = Path(os.environ.get("ORCHARD_SCRATCH") or tempfile.gettempdir()) / "orchard-work"
        self.keep_apps = keep_apps      # save each built .app (the Xcode reference keeps them for the x86sim lane)
        self.prebuilt = prebuilt        # run the apps of a --keep-apps results directory instead of building

    def describe(self) -> dict[str, Any]:
        return {"orchard": __version__, "backend": self.backend.describe(), "host": host_info(), "started": now_iso(),
                "device": self.device.__dict__, "repeats": self.repeats, "locale_args": self.locale_args,
                "load_start": _loadavg()}

    def calibrate(self, n: int = 3) -> dict[str, Any]:
        """Host speed: the median time this host takes to type-check bench/perf/calibrate.swift with its own Swift
        compiler (Swift 6.2.4 on both benchmark hosts). Timings are normalised by it in the comparison, because the
        reference (virtual Macs) and the candidate (any Linux machine) run on very different hardware."""
        f = BENCH_DIR / "perf" / "calibrate.swift"
        if os.environ.get("ORCHARD_CALIBRATE_SWIFTC"):
            # the reference's compiler version on this host (e.g. Swift 6.3.3 for Xcode 26.6): same compiler, same file
            swiftc = [os.environ["ORCHARD_CALIBRATE_SWIFTC"]]
        elif self.backend.name == "xcode":
            swiftc = ["xcrun", "swiftc"]
        else:
            tc = os.environ.get("ISIM_SWIFT_TOOLCHAIN")
            swiftc = [str(Path(tc) / "usr/bin/swiftc") if tc else (which("swiftc", ["/opt/swift-6.2.4/usr/bin"]) or "swiftc")]
        env = self.backend.toolchain_env() if hasattr(self.backend, "toolchain_env") else None
        version = run(swiftc + ["--version"], env=env, timeout=120)
        times = []
        for _ in range(n):
            r = run(swiftc + ["-typecheck", str(f)], env=env, timeout=900)
            if not r.ok:
                return {"ok": False, "error": (r.stderr or r.stdout)[-400:]}
            times.append(round(r.seconds, 3))
        first = (version.stdout or version.stderr).strip().splitlines()
        return {"ok": True, "seconds": sorted(times)[len(times) // 2], "runs": times,
                "swiftc": first[0] if first else None, "load": _loadavg()}

    # ------------------------------------------------------------------------------------------
    def run(self, app_ids: list[str] | None = None, compile_probes: bool = True, tests: bool = True) -> Path:
        self.out.mkdir(parents=True, exist_ok=True)
        meta = self.describe()
        if self.prebuilt:
            meta["prebuilt_from"] = str(self.prebuilt)
        write_json(self.out / "run.json", meta)
        for app in self.corpus.select(app_ids):
            self.log(f"== {app.id}")
            try:
                self.run_app(app, tests=tests)
            except Exception as e:  # a harness bug must not hide the other apps' results
                write_json(self.out / app.id / "harness_error.json", {"error": repr(e)})
                self.log(f"   harness error: {e!r}")
        if compile_probes:
            self.compile_probes()
        meta["calibration"] = self.calibrate()
        meta["load_end"] = _loadavg()
        meta["finished"] = now_iso()
        write_json(self.out / "run.json", meta)
        return self.out

    def run_app(self, app: CorpusApp, tests: bool = True) -> None:
        out = self.out / app.id
        out.mkdir(parents=True, exist_ok=True)
        work = self.scratch / f"{app.id}-{self.backend.name}"
        if self.prebuilt:
            b = self._prebuilt_app(app, work)
            write_json(out / "build.json", {"clean": b.to_dict(), "prebuilt": str(self.prebuilt / app.id)})
            if not b.ok or not b.app:
                return
            return self._after_build(app, Path(b.app), out, work, tests=False)
        src = self.source(app)
        if app.git:
            write_json(out / "source.json", {"git": app.git, "commit": app.commit, "subdir": app.subdir,
                                             "license": app.license, "homepage": app.homepage})
        copy_tree(src, work)
        build_out = work / "build"
        # Build-only apps are built for the generic simulator destination: they are not run, and their deployment
        # target may be newer than the benchmark device's iOS (Xcode then has no matching destination).
        spec = getattr(self.backend, "device_spec", None)
        if app.kind == "build" and spec is not None:
            self.backend.device_spec = None
        try:
            b = self.backend.build(work, app.project, app.scheme, app.configuration, build_out)
        finally:
            if spec is not None:
                self.backend.device_spec = spec
        build: dict[str, Any] = {"clean": b.to_dict()}
        self.log(f"   build: {'ok' if b.ok else 'FAILED'} in {b.seconds:.1f}s, {len(b.errors)} errors, {len(b.warnings)} warnings")
        if b.ok and app.touch and (work / app.touch).exists():
            f = work / app.touch
            f.write_text(f.read_text(encoding="utf-8") + "\n// orchard incremental build probe\n", encoding="utf-8")
            if app.kind == "build" and spec is not None:
                self.backend.device_spec = None
            try:
                inc = self.backend.build(work, app.project, app.scheme, app.configuration, build_out)
            finally:
                if spec is not None:
                    self.backend.device_spec = spec
            build["incremental"] = {"ok": inc.ok, "seconds": inc.seconds}
            self.log(f"   incremental build: {inc.seconds:.1f}s")
        write_json(out / "build.json", build)
        if not b.ok or not b.app:
            return
        if self.keep_apps:
            import tarfile
            with tarfile.open(out / "app.tar.gz", "w:gz") as t:
                t.add(b.app, arcname=Path(b.app).name)
        self._after_build(app, Path(b.app), out, work, tests=tests)

    def _prebuilt_app(self, app: CorpusApp, work: Path) -> "BuildOutcome":
        from ..backends import BuildOutcome
        import tarfile
        archive = self.prebuilt / app.id / "app.tar.gz"
        if not archive.exists():
            msg = f"no prebuilt app: {archive} (make the reference run with --keep-apps)"
            return BuildOutcome(False, 0.0, 2, None, [msg], [], msg, [])
        dest = work / "prebuilt"
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="tar")
        apps = sorted(dest.glob("*.app"))
        return BuildOutcome(bool(apps), 0.0, 0 if apps else 2, str(apps[0]) if apps else None)

    def _after_build(self, app: CorpusApp, app_path: Path, out: Path, work: Path, tests: bool) -> None:
        exe = app_path / plistlib.loads((app_path / "Info.plist").read_bytes()).get("CFBundleExecutable", app_path.stem)
        # Xcode 16+ Debug builds (ENABLE_DEBUG_DYLIB) put the app's code in <exe>.debug.dylib behind a stub executable
        debug_dylib = exe.with_name(exe.name + ".debug.dylib")
        binary = analyze(debug_dylib if debug_dylib.exists() else exe)
        binary["debug_dylib"] = debug_dylib.exists()
        if debug_dylib.exists():
            binary["stub_executable"] = {k: v for k, v in analyze(exe).items() if k in ("platform", "minos", "dylibs", "size")}
        write_json(out / "binary.json", binary)
        write_json(out / "bundle.json", {"files": bundle_listing(app_path), "info_plist": info_plist(app_path)})

        if app.kind == "probe":
            self.run_probes(app, app_path, out)
        elif app.kind in ("screens", "launch"):
            self.run_screens(app, app_path, out)
        elif app.kind == "fluidity":
            self.run_fluidity(app, app_path, out)
        if tests and app.tests:
            t = self.backend.test(work, app.project, app.scheme, self.device)
            write_json(out / "tests.json", t.to_dict())
            passed = sum(1 for v in t.cases.values() if v == "passed")
            self.log(f"   tests: exit {t.returncode}, {passed}/{len(t.cases)} passed, {t.seconds:.0f}s")

    def source(self, app: CorpusApp) -> Path:
        """The app's project directory: its corpus path, or a checkout of its pinned commit (cached in the scratch
        directory; real-world apps are fetched, never vendored into this repository)."""
        if not app.git:
            return app.path
        dest = self.scratch / "sources" / f"{app.id}-{app.commit[:12]}"
        stamp = dest / ".orchard-fetched"
        if not stamp.exists():
            if dest.exists():
                shutil.rmtree(dest)
            dest.mkdir(parents=True)
            steps = [["git", "init", "-q"], ["git", "remote", "add", "origin", app.git],
                     ["git", "fetch", "-q", "--depth", "1", "origin", app.commit], ["git", "checkout", "-q", "FETCH_HEAD"]]
            for argv in steps:
                r = run(argv, cwd=dest, timeout=1800)
                if not r.ok:
                    raise RuntimeError(f"{' '.join(argv)} failed: {(r.stderr or r.stdout)[-600:]}")
            if (dest / ".gitmodules").exists():
                r = run(["git", "submodule", "update", "--init", "--recursive", "--depth", "1"], cwd=dest, timeout=1800)
                if not r.ok:
                    raise RuntimeError(f"git submodule update failed: {(r.stderr or r.stdout)[-600:]}")
            head = run(["git", "rev-parse", "HEAD"], cwd=dest).stdout.strip()
            if head != app.commit:
                raise RuntimeError(f"{app.id}: checked out {head}, expected {app.commit}")
            stamp.write_text(app.commit + "\n", encoding="utf-8")
        return dest / app.subdir

    def run_probes(self, app: CorpusApp, app_path: Path, out: Path) -> None:
        runs, outputs = [], []
        for i in range(max(1, self.repeats)):
            l = self.backend.launch(app_path, args=self.locale_args + app.args, device=self.device, timeout=app.timeout,
                                    stop_when="ORCHARD-PROBE-DONE")
            probes, meta = parse_probes(l.lines)
            d = l.to_dict()
            d["probe_meta"] = meta
            runs.append(d)
            outputs.append(probes)
            self.log(f"   probes run {i + 1}: {len(probes)} probes, done={meta['done']}, crashed={l.crashed}, "
                     f"timed_out={l.timed_out}, {l.seconds:.1f}s, rss={l.peak_rss_mb}MB")
        write_json(out / "launch.json", {"runs": runs})
        hashes = [hashlib.sha1(json.dumps(p, sort_keys=True).encode()).hexdigest() for p in outputs]
        unstable = sorted({k for p in outputs for k in p if len({json.dumps(q.get(k), sort_keys=True) for q in outputs}) > 1})
        write_json(out / "probes.json", {"probes": outputs[0] if outputs else {}, "stable": len(set(hashes)) <= 1,
                                         "unstable_keys": unstable, "runs": len(outputs)})

    def run_screens(self, app: CorpusApp, app_path: Path, out: Path) -> None:
        shots_dir = out / "screens"
        shots_dir.mkdir(parents=True, exist_ok=True)
        results = {}
        # "launch" apps (real-world apps) are shown as they start, without any orchard launch argument
        screens = app.screens or (["launch"] if app.kind == "launch" else [])
        jobs = [(s, "light") for s in screens] + [(s, "dark") for s in app.dark]
        for screen, appearance in jobs:
            name = f"{screen}-{appearance}"
            paths = [(t, str(shots_dir / f"{name}.{i}.png")) for i, t in enumerate(app.shot_at)]
            extra = [] if app.kind == "launch" else ["-OrchardScreen", screen]
            l = self.backend.launch(app_path, args=self.locale_args + app.args + extra,
                                    device=DeviceSpec(self.device.key, self.device.apple_name, self.device.os,
                                                      self.device.scale, appearance),
                                    appearance=appearance, screenshots=paths, timeout=app.timeout)
            files = [p for _, p in paths if Path(p).exists()]
            still = None
            if len(files) >= 2:
                still = Path(files[-1]).read_bytes() == Path(files[-2]).read_bytes()
            final = shots_dir / f"{name}.png"
            if files:
                shutil.copyfile(files[-1], final)
                for f in files:
                    Path(f).unlink()
            results[name] = {"screen": screen, "appearance": appearance, "ok": final.exists(), "still": still,
                             "crashed": l.crashed, "timed_out": l.timed_out, "events": l.events,
                             "peak_rss_mb": l.peak_rss_mb, "seconds": l.seconds}
            self.log(f"   screen {name}: {'ok' if final.exists() else 'NO SHOT'} still={still} crashed={l.crashed}")
        write_json(out / "screens.json", results)

    def run_fluidity(self, app: CorpusApp, app_path: Path, out: Path) -> None:
        """Frame pacing and input latency (orchard/bench/fluidity.py). One launch per scenario and repeat; animations
        stay enabled. The input scenario needs a backend that can tap (`tap()`); without one it is recorded as not
        driven, never estimated."""
        from . import fluidity
        runs: list[dict[str, Any]] = []
        n = max(1, self.repeats if getattr(self, "repeats_given", False) else (app.repeats or self.repeats))
        for scenario in app.scenarios or [*fluidity.FRAME_SCENARIOS, "input"]:
            if scenario == "input" and not hasattr(self.backend, "tap"):
                why = f"the {self.backend.name} backend cannot send taps"
                runs.append({"scenario": "input", "skipped": why, "driver": None, "taps": [], "harness_taps": []})
                self.log(f"   fluidity input: skipped ({why})")
                continue
            for i in range(n):
                r = self._fluidity_run(app, app_path, scenario)
                runs.append(r)
                if scenario == "input":
                    self.log(f"   fluidity input run {i + 1}: {len(r['taps'])} touches from {len(r['harness_taps'])} taps, "
                             f"done={r['done']}, {r['seconds']:.1f}s")
                    if not r["taps"]:
                        break   # the taps do not reach the app here: do not wait out every run's timeout
                else:
                    m = r["metrics"]
                    disp = f", display {r['display'].get('fps')} fps" if r.get("display") else ""
                    self.log(f"   fluidity {scenario} run {i + 1}: {m.get('fps')} fps, p95 {m.get('frame_ms_p95')} ms, "
                             f"{m.get('hitches')} hitches{disp}, done={r['done']}, {r['seconds']:.1f}s")
        write_json(out / "fluidity.json", {"runs": runs, "summary": fluidity.summarize(runs), "host": host_info(),
                                           "device": self.device.__dict__})

    def _fluidity_run(self, app: CorpusApp, app_path: Path, scenario: str) -> dict[str, Any]:
        import threading
        from . import fluidity
        marks: dict[str, Any] = {}
        ready, measure, finished = threading.Event(), threading.Event(), threading.Event()

        def on_line(line: str) -> None:
            if "ORCHARD-FLUIDITY-READY" in line:
                marks["ready"] = fluidity.parse_lines([line])["ready"]
                ready.set()
            elif "ORCHARD-FLUIDITY-MEASURE" in line:
                marks["measure"] = fluidity.parse_lines([line])["measure"]
                measure.set()

        def wait(ev: threading.Event) -> bool:
            while not ev.wait(0.1):
                if finished.is_set():
                    return False
            return True

        def worker() -> None:
            if scenario == "input":
                if wait(ready):
                    rd = marks.get("ready") or {}
                    if hasattr(self.backend, "ring_sampler"):
                        # the display's frames while the harness taps: one pixel of the pad per frame (its colour flips
                        # at every touch), away from the counter in the middle
                        x0, y0, w, h = rd.get("pad_pt") or [0, 0, 402, 874]
                        sc = self.device.scale or 1
                        try:
                            marks["ring"] = self.backend.ring_sampler(
                                self.device, pixel=(round((x0 + w / 2) * sc), round((y0 + h * 0.8) * sc)))
                        except Exception as e:   # the display's side is extra; the app's numbers stand without it
                            marks["ring_error"] = f"{type(e).__name__}: {e}"
                    marks["harness_taps"] = self._send_taps(rd, finished)
            elif hasattr(self.backend, "display_fps") and wait(measure):
                secs = float((marks.get("measure") or {}).get("seconds") or 5)
                marks["display"] = self.backend.display_fps(secs, self.device)

        driver = None
        if scenario == "input" and hasattr(self.backend, "prepare_input"):
            driver = self.backend.prepare_input(self.device)
        th = threading.Thread(target=worker, daemon=True)
        th.start()
        try:
            l = self.backend.launch(app_path, args=self.locale_args + app.args + ["-OrchardFluidity", scenario],
                                    device=self.device, timeout=app.timeout, stop_when="ORCHARD-FLUIDITY-DONE",
                                    on_line=on_line)
        finally:
            finished.set()
        th.join(120)
        parsed = fluidity.parse_lines(l.lines)
        appear = next((t for k, t in l.events.items() if k.startswith("EVENT appear")), None)
        run: dict[str, Any] = {"scenario": scenario, "ok": l.ok, "done": parsed["done"], "crashed": l.crashed,
                               "timed_out": l.timed_out, "seconds": l.seconds, "launch_to_appear_s": appear,
                               "peak_rss_mb": l.peak_rss_mb, "cpu_seconds": l.cpu_seconds, "load": _loadavg()}
        if scenario == "input":
            harness_taps = marks.get("harness_taps") or []
            frames = None
            if marks.get("ring") is not None:
                frames = marks["ring"].stop()
                run["display"] = {"frames": len(frames), "error": marks["ring"].error,
                                  "pixels_read": sum(1 for f in frames if f.get("px"))}
            elif marks.get("ring_error"):
                run["display"] = {"error": marks["ring_error"]}
            run.update({"driver": driver, "taps": fluidity.match_taps(parsed["taps"], harness_taps, frames),
                        "harness_taps": harness_taps,
                        "app_result": {k: v for k, v in (parsed["result"] or {}).items() if k != "taps"}})
        else:
            run.update({"metrics": fluidity.frame_metrics(parsed["result"] or {}), "display": marks.get("display"),
                        "raw": parsed["result"],
                        # the measured window on the host's clock (the app's MEASURE line), to line up other traces
                        "measure_wall": (marks.get("measure") or {}).get("wall")})
        if not parsed["done"]:
            run["lines_tail"] = l.lines[-30:]
        return run

    def _send_taps(self, ready: dict[str, Any], finished, spacing: float = 0.8) -> list[dict[str, Any]]:
        """Tap the centre of the app's pad until the app has its touches (it prints DONE and the launch ends), at most
        three more than it asked for (a tap that does not arrive is retried once the app's own count is short)."""
        x0, y0, w, h = ready.get("pad_pt") or [0, 0, 402, 874]
        x, y = x0 + w / 2, y0 + h / 2
        want = int(ready.get("taps") or 10) + 3
        sent: list[dict[str, Any]] = []
        while len(sent) < want and not finished.is_set():
            t0 = time.time()
            r = self.backend.tap(x, y, self.device) or {}
            t1 = time.time()
            sent.append({"start": t0, "seconds": round(t1 - t0, 4), **r})
            finished.wait(max(0.0, spacing - (t1 - t0)))
        return sent

    def compile_probes(self) -> None:
        root = BENCH_DIR / "compile-probes"
        results = {}
        if self.backend.name == "x86sim" or self.prebuilt:
            return  # no compiler in this run (x86sim runs apps built with Apple's SDK elsewhere)
        for f in sorted(root.rglob("*.swift")):
            rel = str(f.relative_to(root)).replace("\\", "/")
            if self.backend.name == "isim":
                argv = [self.backend.isim, "swiftc", "-typecheck", str(f)]
            else:
                argv = ["xcrun", "--sdk", "iphonesimulator", "swiftc", "-typecheck", "-target", "arm64-apple-ios17.0-simulator", str(f)]
            r = run(argv, timeout=300)
            from ..backends.common import diagnostics
            errors, warnings = diagnostics(r.stdout + "\n" + r.stderr)
            expect = f.read_text(encoding="utf-8").splitlines()[0]
            results[rel] = {"ok": r.returncode == 0, "errors": errors, "warnings": warnings, "expect": expect}
            self.log(f"   compile-probe {rel}: {'ok' if r.returncode == 0 else 'FAIL'}")
        write_json(self.out / "compile_probes.json", results)
