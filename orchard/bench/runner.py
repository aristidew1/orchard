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
from ..util import copy_tree, host_info, now_iso, run, write_json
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


class Runner:
    def __init__(self, backend_name: str, out: Path, corpus: Corpus | None = None, device: str | None = None,
                 os_version: str | None = None, repeats: int | None = None, log=print):
        self.corpus = corpus or load()
        d = self.corpus.defaults
        self.backend = get_backend(backend_name)
        spec = DEVICES.get(device or d.get("device", "iphone16pro"), DeviceSpec())
        self.device = DeviceSpec(spec.key, spec.apple_name, os_version or str(d.get("os", spec.os)), spec.scale)
        self.repeats = repeats if repeats is not None else int(d.get("repeats", 2))
        self.locale_args = list(d.get("locale_args", []))
        if hasattr(self.backend, "device_spec"):
            self.backend.device_spec = self.device
        self.out = out
        self.log = log
        self.scratch = Path(os.environ.get("ORCHARD_SCRATCH") or tempfile.gettempdir()) / "orchard-work"

    def describe(self) -> dict[str, Any]:
        return {"orchard": __version__, "backend": self.backend.describe(), "host": host_info(), "started": now_iso(),
                "device": self.device.__dict__, "repeats": self.repeats, "locale_args": self.locale_args}

    # ------------------------------------------------------------------------------------------
    def run(self, app_ids: list[str] | None = None, compile_probes: bool = True, tests: bool = True) -> Path:
        self.out.mkdir(parents=True, exist_ok=True)
        meta = self.describe()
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
        meta["finished"] = now_iso()
        write_json(self.out / "run.json", meta)
        return self.out

    def run_app(self, app: CorpusApp, tests: bool = True) -> None:
        out = self.out / app.id
        out.mkdir(parents=True, exist_ok=True)
        work = self.scratch / f"{app.id}-{self.backend.name}"
        copy_tree(app.path, work)
        build_out = work / "build"
        b = self.backend.build(work, app.project, app.scheme, app.configuration, build_out)
        build: dict[str, Any] = {"clean": b.to_dict()}
        self.log(f"   build: {'ok' if b.ok else 'FAILED'} in {b.seconds:.1f}s, {len(b.errors)} errors, {len(b.warnings)} warnings")
        if b.ok and app.touch and (work / app.touch).exists():
            f = work / app.touch
            f.write_text(f.read_text(encoding="utf-8") + "\n// orchard incremental build probe\n", encoding="utf-8")
            inc = self.backend.build(work, app.project, app.scheme, app.configuration, build_out)
            build["incremental"] = {"ok": inc.ok, "seconds": inc.seconds}
            self.log(f"   incremental build: {inc.seconds:.1f}s")
        write_json(out / "build.json", build)
        if not b.ok or not b.app:
            return
        app_path = Path(b.app)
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
        elif app.kind == "screens":
            self.run_screens(app, app_path, out)
        if tests and app.tests:
            t = self.backend.test(work, app.project, app.scheme, self.device)
            write_json(out / "tests.json", t.to_dict())
            passed = sum(1 for v in t.cases.values() if v == "passed")
            self.log(f"   tests: exit {t.returncode}, {passed}/{len(t.cases)} passed, {t.seconds:.0f}s")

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
        jobs = [(s, "light") for s in app.screens] + [(s, "dark") for s in app.dark]
        for screen, appearance in jobs:
            name = f"{screen}-{appearance}"
            paths = [(t, str(shots_dir / f"{name}.{i}.png")) for i, t in enumerate(app.shot_at)]
            l = self.backend.launch(app_path, args=self.locale_args + app.args + ["-OrchardScreen", screen],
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

    def compile_probes(self) -> None:
        root = BENCH_DIR / "compile-probes"
        results = {}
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
