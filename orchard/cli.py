"""`ios`: the unified command line.

Commands that wrap an existing tool say which one they call; nothing pretends to do what it cannot.
Unimplemented commands exit with status 2 and say why (see ROADMAP.md), they never fake success.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__


def _bench_run(a: argparse.Namespace) -> int:
    from .bench.runner import Runner
    from .bench import BENCH_DIR
    run_id = a.run_id or f"{time.strftime('%Y%m%d-%H%M%S')}-{a.backend}"
    out = Path(a.out or BENCH_DIR / "results" / run_id)
    r = Runner(a.backend, out, device=a.device, os_version=a.os, repeats=a.repeats, keep_apps=a.keep_apps,
               prebuilt=Path(a.prebuilt) if a.prebuilt else None)
    r.run(a.apps or None, compile_probes=not a.no_compile_probes, tests=not a.no_tests)
    print(f"results: {out}")
    return 0


def _bench_compare(a: argparse.Namespace) -> int:
    from .bench.compare import compare_runs
    res = compare_runs(Path(a.candidate), Path(a.reference) if a.reference else None, Path(a.out) if a.out else None)
    print(json.dumps(res["scores"], indent=2))
    return 0


def _bench_dashboard(a: argparse.Namespace) -> int:
    from .bench.dashboard import render
    path = render(Path(a.comparison), Path(a.out) if a.out else None, embed=a.embed)
    print(f"dashboard: {path}")
    return 0


def _doctor(a: argparse.Namespace) -> int:
    from .doctor import doctor
    return doctor(json_out=a.json)


def _not_yet(name: str, why: str):
    def f(a: argparse.Namespace) -> int:
        print(f"ios {name}: not implemented yet — {why} (see ROADMAP.md)", file=sys.stderr)
        return 2
    return f


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ios", description="Open-source iOS build + simulation toolchain for Linux (orchard).")
    p.add_argument("--version", action="version", version=f"orchard {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("doctor", help="check the host, toolchains and what each capability needs")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=_doctor)

    b = sub.add_parser("bench", help="parity benchmark against Xcode + iOS Simulator")
    bs = b.add_subparsers(dest="bench_cmd", required=True)
    r = bs.add_parser("run", help="run the corpus on a backend")
    r.add_argument("--backend", default="isim", choices=["isim", "xcode", "x86sim"])
    r.add_argument("--apps", nargs="*")
    r.add_argument("--device")
    r.add_argument("--os")
    r.add_argument("--repeats", type=int)
    r.add_argument("--run-id")
    r.add_argument("--out")
    r.add_argument("--no-tests", action="store_true")
    r.add_argument("--no-compile-probes", action="store_true")
    r.add_argument("--keep-apps", action="store_true", help="save each built .app as <app>/app.tar.gz in the results")
    r.add_argument("--prebuilt", help="a results directory made with --keep-apps: run its apps instead of building")
    r.set_defaults(func=_bench_run)
    c = bs.add_parser("compare", help="compare a run with a reference run and score it")
    c.add_argument("candidate")
    c.add_argument("--reference")
    c.add_argument("--out")
    c.set_defaults(func=_bench_compare)
    h = bs.add_parser("dashboard", help="render the HTML dashboard from a comparison")
    h.add_argument("comparison")
    h.add_argument("--out")
    h.add_argument("--embed", action="store_true", help="inline screenshot thumbnails: one self-contained HTML file")
    h.set_defaults(func=_bench_dashboard)

    try:
        from .commands import register
        register(sub)
    except ImportError:
        pass
    return p


def main(argv: list[str] | None = None) -> int:
    p = build_parser()
    a = p.parse_args(argv)
    return int(a.func(a) or 0)


if __name__ == "__main__":
    sys.exit(main())
