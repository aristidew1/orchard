"""`ios native`: run an app on Apple's own iOS runtime through x86sim (opt-in, personal use).

The everyday counterpart of `--backend x86sim` in the benchmark: build the project on Linux with Apple's iOS SDK
(`x86sim tool xcodebuild`, the user's Xcode.xip) unless `--app` is given, start a phone on the newest installed runtime
of the iOS version asked (`orchard-<model>-<os>`), install and launch. Everything else goes straight to x86sim's own
command line, on that phone: `ios native x screenshot shot.png`, `ios native x logs <bundle id> --follow`, ...

Licence boundary (docs/x86sim.md): Apple's runtime and SDK are licensed for Apple hardware only; this is for the
user's own machine, never the default, and orchard publishes nothing from Apple.

GPU (`--gpu`): x86sim's Metal server starts with the phone, so the GPU applies to a phone started with it.
ORCHARD_X86SIM_GPU_ICD names a Vulkan ICD (on WSL2, Mesa's Dozen built with patches/mesa: its dzn_icd.x86_64.json),
and ORCHARD_X86SIM_MTLVK an mtlvk built with patches/x86sim/gpu-patches.diff and gpu-speed.diff (without the latter,
every frame waits ~40 ms for the GPU on WSL2: docs/x86sim.md, GPU on WSL2).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from .backends import DEVICES, DeviceSpec


def _backend(a):
    from .backends.x86sim import X86simBackend
    b = X86simBackend()
    if getattr(a, "gpu", False):
        icd = os.environ.get("ORCHARD_X86SIM_GPU_ICD")
        if not icd or not Path(icd).is_file():
            raise SystemExit("ios native --gpu: set ORCHARD_X86SIM_GPU_ICD to a Vulkan ICD JSON (on WSL2: Mesa's Dozen "
                             "built with patches/mesa, e.g. /opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json)")
        b.env.update({"VK_ADD_DRIVER_FILES": icd, "MESA_VK_IGNORE_CONFORMANCE_WARNING": "1"})
        if os.environ.get("ORCHARD_X86SIM_MTLVK"):
            b.env["X86SIM_MTLVK"] = os.environ["ORCHARD_X86SIM_MTLVK"]
    return b


def _spec(a) -> DeviceSpec:
    base = DEVICES.get(a.model)
    if base is None:
        raise SystemExit(f"unknown model {a.model!r}; one of: {', '.join(DEVICES)}")
    return DeviceSpec(base.key, base.apple_name, a.os, base.scale)


def phone_name(a) -> str:
    return f"orchard-{a.model}-{a.os}"


def cmd_native_run(a) -> int:
    b = _backend(a)
    app = a.app
    if not app:
        project = a.workspace or a.project
        if not project or not a.scheme:
            print("ios native run: give --app X.app, or -project/-workspace and -scheme to build on Linux", file=sys.stderr)
            return 2
        root = Path(project).resolve().parent
        out = Path(a.output).resolve() if a.output else root / "build" / "native"
        print(f"building {Path(project).name} ({a.scheme}, {a.configuration}) with Apple's iOS SDK on Linux ...", flush=True)
        o = b.build(root, Path(project).name, a.scheme, a.configuration, out_dir=out)
        if not o.ok:
            print(o.log_tail, file=sys.stderr)
            for e in o.errors[:20]:
                print("error:", e, file=sys.stderr)
            return 1
        app = o.app
        print(f"built {app} in {o.seconds:.1f} s")
    spec = _spec(a)
    name = phone_name(a)
    print(f"starting {name} ({spec.apple_name}, iOS {b.runtime_for(a.os) or a.os}"
          f"{', GPU' if a.gpu else ''}); a first boot takes minutes ...", flush=True)
    phone = b.device(spec, name=name, status_bar=False)
    bid = b._bundle_id(Path(app))
    inst = b.x("install", str(app), phone=phone, timeout=900)
    if not inst.ok:
        print(inst.stderr or inst.stdout, file=sys.stderr)
        return 1
    if a.appearance:
        b.x("ui", "appearance", a.appearance, phone=phone, timeout=120)
    argv = b.cmd + ["--phone", phone, "launch", "--terminate-running-process"] + (["--console"] if a.console else []) \
        + [bid] + list(a.args or [])
    print(f"launching {bid} on {phone}" + (" (console follows; Ctrl-C stops it)" if a.console else ""), flush=True)
    env = {**os.environ, **b.env}
    return subprocess.call(argv, env=env)


def cmd_native_stop(a) -> int:
    b = _backend(a)
    r = b.x("stop", phone_name(a), timeout=300)
    print((r.stdout or r.stderr).strip())
    return 0 if r.ok else 1


def cmd_native_x(a) -> int:
    """Any x86sim command on the phone (`--phone orchard-<model>-<os>` unless the arguments name one)."""
    b = _backend(a)
    args = list(a.rest or [])
    if args and args[0] == "--":
        args = args[1:]
    # x86sim's machine-wide commands take no phone
    phone = [] if not args or args[0] in ("device", "runtime", "check", "dev", "tool", "serve") \
        else ["--phone", a.phone or phone_name(a)]
    return subprocess.call(b.cmd + phone + args, env={**os.environ, **b.env})


def register(sub, project_args) -> None:
    n = sub.add_parser("native", help="Apple's own iOS runtime through x86sim (opt-in, personal use; docs/x86sim.md)")
    ns = n.add_subparsers(dest="native_cmd", required=True)

    def common(x):
        x.add_argument("--model", default="iphone16pro", help="device model key (default iphone16pro)")
        x.add_argument("--os", default="26", help="iOS major version: the newest installed runtime of it (default 26)")
        x.add_argument("--gpu", action="store_true", help="render on the GPU (ORCHARD_X86SIM_GPU_ICD; applies at phone start)")

    x = ns.add_parser("run", help="build on Linux with Apple's SDK (unless --app), start the phone, install, launch")
    project_args(x)
    common(x)
    x.add_argument("--app", help="an arm64 iOS-simulator .app built by Xcode or by a previous run")
    x.add_argument("--appearance", choices=["light", "dark"])
    x.add_argument("--console", action="store_true", help="follow the app's stdout/stderr until it exits")
    x.add_argument("args", nargs="*", help="arguments for the app")
    x.set_defaults(func=cmd_native_run)

    x = ns.add_parser("stop", help="stop the phone")
    common(x)
    x.set_defaults(func=cmd_native_stop)

    x = ns.add_parser("x", help="any x86sim command on the phone: screenshot, tap, logs, ui, status_bar, ...")
    common(x)
    x.add_argument("--phone", help="another x86sim phone than orchard-<model>-<os>")
    x.add_argument("rest", nargs=argparse.REMAINDER)
    x.set_defaults(func=cmd_native_x)
