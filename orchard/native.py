"""`ios native`: run an app on Apple's own iOS runtime through x86sim (opt-in, personal use).

The everyday counterpart of `--backend x86sim` in the benchmark: build the project on Linux with Apple's iOS SDK
(`x86sim tool xcodebuild`, the user's Xcode.xip) unless `--app` is given, start a phone on the newest installed runtime
of the iOS version asked (`orchard-<model>-<os>`), install and launch. Everything else goes straight to x86sim's own
command line, on that phone: `ios native x screenshot shot.png`, `ios native x logs <bundle id> --follow`, ...

Licence boundary (docs/x86sim.md): Apple's runtime and SDK are licensed for Apple hardware only; this is for the
user's own machine, never the default, and orchard publishes nothing from Apple.

GPU: the default for iOS 26 and later (`--cpu` to render on the CPU). x86sim's Metal server starts with the phone, so
the choice applies to a phone started with it. x86sim 0.18 and later need nothing from here: the data root's x86sim.env
names the Vulkan driver on WSL2 (scripts/x86sim-v020.sh builds x86Sim's own Dozen and writes the file), a Linux host
uses its own drivers, and x86sim picks the GPU.

With an older x86sim (0.11.0 with orchard's patches), Mesa's Dozen and the patched mtlvk must be installed. iOS 26.5's
wallpaper needs Dozen with patches/mesa/dzn-format-features2.patch (black without it). ORCHARD_X86SIM_GPU_ICD names a Vulkan ICD (on WSL2, Mesa's Dozen built with patches/mesa: its dzn_icd.x86_64.json),
and ORCHARD_X86SIM_MTLVK an mtlvk built with patches/x86sim/gpu-patches.diff and gpu-speed.diff (without the latter,
every frame waits ~40 ms for the GPU on WSL2: docs/x86sim.md, GPU on WSL2).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from .backends import DEVICES, DeviceSpec


def gpu_files() -> tuple[str, str | None] | None:
    """The Vulkan ICD and the patched mtlvk for GPU phones, or None. ORCHARD_X86SIM_GPU_ICD / ORCHARD_X86SIM_MTLVK, else
    the places orchard's recipe installs them (docs/x86sim.md): Mesa's Dozen in /opt/mesa-dzn, mtlvk beside the deployed
    launcher (~/x86sim/deploy/bin/mtlvk)."""
    icd = os.environ.get("ORCHARD_X86SIM_GPU_ICD") or "/opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json"
    if not Path(icd).is_file():
        return None
    mtlvk = os.environ.get("ORCHARD_X86SIM_MTLVK") or str(Path.home() / "x86sim/deploy/bin/mtlvk")
    return icd, (mtlvk if Path(mtlvk).is_file() else None)


def host_gpu(b) -> bool:
    """Whether an x86sim that needs none of orchard's GPU parts (0.18 and later) has a GPU to render on: the Vulkan
    driver its x86sim.env names (WSL2: Dozen), or the host's own render node (Linux)."""
    from .backends.x86sim import env_file
    drivers = env_file(b.data()).get("VK_ADD_DRIVER_FILES", "")
    return any("dzn" in Path(d).name and Path(d).is_file() for d in drivers.split(":") if d) \
        or any(Path("/dev/dri").glob("renderD*"))


def use_gpu(a, b=None) -> bool:
    """--gpu / --cpu decide; otherwise the GPU for iOS 26 and later when there is one for this x86sim: host_gpu() since
    0.18, before it Dozen and the patched mtlvk (gpu_files). Measured with 0.11.0 and orchard's patches: on iOS
    27.2 the GPU showed all 24 Screens shots, its materials and sheets closer to Apple's than lavapipe's, and scrolled
    smoother (44 vs 12 fps on screen). On iOS 26.5, with dzn-format-features2.patch, the GPU draws the wallpaper,
    MetalProbe is 9/9, and with the deployed x86sim at this host's ordinary load (x86sim-26-gpu-final, load 4-5) Screens
    showed 24 of 24 at 99.9 against Apple's; it scrolls smoother (52.8 vs 43.3 fps on screen) and answers a touch
    sooner (p95 22.8 vs 41.5 ms). Under heavier load (3.7-10.2 with other phones and builds), 5 of 24 Screens launches
    did not show their screen, against 0 of 24 on the CPU (docs/x86sim.md, "iOS 26.5 on the GPU"): --cpu then."""
    if getattr(a, "cpu", False):
        return False
    if getattr(a, "gpu", False):
        return True
    try:
        major = int(str(getattr(a, "os", "26")).split(".")[0])
    except ValueError:
        major = 26
    if major < 26:
        return False
    if b is not None and b.upstream_gpu():
        return host_gpu(b)
    files = gpu_files()
    return bool(files and files[1])


def _backend(a):
    from .backends.x86sim import X86simBackend
    b = X86simBackend()
    if b.upstream_gpu():
        # nothing of orchard's: its Dozen and mtlvk are for 0.11.0, and either would replace what x86sim.env names
        b.gpu = a.gpu = use_gpu(a, b)
        if os.environ.get("ORCHARD_X86SIM_GPU_ICD") and a.gpu:
            b.env["VK_ADD_DRIVER_FILES"] = os.environ["ORCHARD_X86SIM_GPU_ICD"]
        return b
    if use_gpu(a, b):
        files = gpu_files()
        if not files:
            raise SystemExit("ios native --gpu: no Vulkan ICD: set ORCHARD_X86SIM_GPU_ICD (on WSL2: Mesa's Dozen built with "
                             "patches/mesa, e.g. /opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json)")
        icd, mtlvk = files
        b.env.update({"VK_ADD_DRIVER_FILES": icd, "MESA_VK_IGNORE_CONFORMANCE_WARNING": "1"})
        if mtlvk:
            b.env["X86SIM_MTLVK"] = mtlvk
        a.gpu = True
    else:
        a.gpu = False
    return b


def renders_on(b, phone: str) -> str | None:
    """What a running phone renders on (`x86sim gpu --json`: its GPU helper's device, e.g. "Microsoft Direct3D12
    (NVIDIA GeForce RTX 5070 Ti Laptop GPU) · discrete" or "CPU (llvmpipe)"), None when x86sim does not say."""
    import json
    r = b.x("gpu", "--json", phone=phone, timeout=120)
    try:
        return json.loads(r.stdout or "{}").get("renders_on") or None
    except ValueError:
        return None


def on_cpu(label: str | None) -> bool:
    return bool(label) and ("CPU" in label or "llvmpipe" in label.lower() or "lavapipe" in label.lower())


def ensure_renderer(b, a, name: str) -> str | None:
    """A running phone keeps the renderer it started with: `ios native run` uses a phone already at its home screen as
    it is, and a phone (re)started elsewhere (x86sim serve's hub, whose environment names no Vulkan driver for the GPU
    and the unpatched mtlvk) renders on the CPU. When the GPU is wanted and the phone renders on the CPU (or --cpu and
    it renders on a GPU), it is restarted with this command's environment, and what it renders on is said."""
    label = renders_on(b, name)
    if label is not None and on_cpu(label) == bool(a.gpu):
        want = "the GPU" if a.gpu else "the CPU (--cpu)"
        print(f"{name} renders on {label}; restarting it on {want} ...", flush=True)
        b.x("stop", name, timeout=300)          # `start` alone: `wait home` does not see the home screen (x86sim 0.20)
        r = b.x("start", name, "--wait", "1800", timeout=2400)
        if not r.ok:
            print((r.stderr or r.stdout).strip()[-400:], file=sys.stderr)
        b.x("wait", "home", "1800", phone=name, timeout=2400)
        # the new helper writes the device it opened a few seconds after the boot (Dozen enumerates the adapters
        # first), and the restart keeps the old helper running for a while: read again until it says what was asked
        for _ in range(30):
            label = renders_on(b, name)
            if label is None or on_cpu(label) != bool(a.gpu):
                break
            time.sleep(2)
    if label:
        print(f"{name} renders on {label}", flush=True)
        if a.gpu and on_cpu(label):
            # never hidden: the GPU helper fell back (no Dozen ICD in its environment, an mtlvk without
            # gpu-patches.diff, or no adapter within the launcher's wait); its log says which
            print(f"warning: {name} asked for the GPU but renders on the CPU; see its mtlvk log (since x86sim 0.18 "
                  f"/run/user/<uid>/x86sim-st-*/mtlvk-*.log, before it x86sim device path {name}, then "
                  f"../run-*/mtlvk.log)", file=sys.stderr)
    return label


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
        if a.x86sim_sdk is not None:
            b.sdk = a.x86sim_sdk           # else ORCHARD_X86SIM_SDK, else auto (X86simBackend)
            b.sdk_defaulted = False        # a choice given here is taken as given
        b.device_spec = _spec(a)           # --sdk auto: the SDK of the phone's iOS version
        sdk = b.describe_sdk()
        print(f"building {Path(project).name} ({a.scheme}, {a.configuration}) with Apple's iOS "
              f"{sdk.get('ios_sdk') or '?'} SDK on Linux ...", flush=True)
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
    ensure_renderer(b, a, phone)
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
    boost = _priority_booster(b, phone, Path(app).name)
    if a.console:
        threading.Thread(target=boost, daemon=True).start()   # once the app's process is up, while its console runs
        return subprocess.call(argv, env=env)
    rc = subprocess.call(argv, env=env)
    boost()
    return rc


def _priority_booster(b, phone: str, app_name: str):
    """The phone's display path (darlingserver, mtlvk, metalhostd, backboardd, SpringBoard) and, once its process is up,
    the app, at nice ORCHARD_X86SIM_NICE (default -5; orchard/backends/x86sim_prio.py has the measurement)."""
    from .backends import x86sim_prio as prio
    nice = prio.nice_setting()
    r = b.x("device", "path", phone, timeout=60)
    dev = (r.stdout or "").strip().splitlines()[-1].strip() if r.ok and (r.stdout or "").strip() else ""
    if nice is None or not dev:
        return lambda: None
    print(prio.describe(prio.boost(dev, nice=nice), nice), flush=True)

    def boost_app():
        res = prio.boost_app_when_up(dev, f"{app_name}/", nice)
        if f"{app_name}/" in res:
            print(f"{app_name}: {prio.describe({app_name: res[app_name + '/']}, nice)}", flush=True)
    return boost_app


def cmd_native_stop(a) -> int:
    b = _backend(a)
    r = b.x("stop", phone_name(a), timeout=300)
    print((r.stdout or r.stderr).strip())
    return 0 if r.ok else 1


def cmd_native_prio(a) -> int:
    """Every running phone's display path and installed apps at nice ORCHARD_X86SIM_NICE (default -5), however the
    phone was started: once, or with --watch every --interval seconds until interrupted (phones started from x86sim
    serve's hub, apps started from the home screen)."""
    from .backends import x86sim_prio as prio
    try:
        last = prio.keep(interval=a.interval, once=not a.watch, log=lambda s: print(s, flush=True))
    except KeyboardInterrupt:
        return 0
    if not a.watch:
        nice = prio.nice_setting()
        for d, res in last.items():
            print(f"{os.path.basename(d)}: {prio.describe(res, nice)}")
        if not last:
            print("no running phone")
    return 0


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
        x.add_argument("--gpu", action="store_true", help="render on the GPU (the default when x86sim has one to use; "
                                                          "applies at phone start)")
        x.add_argument("--cpu", action="store_true", help="render on the CPU (lavapipe; also when there is no usable GPU)")

    x = ns.add_parser("run", help="build on Linux with Apple's SDK (unless --app), start the phone, install, launch")
    project_args(x)
    common(x)
    x.add_argument("--app", help="an arm64 iOS-simulator .app built by Xcode or by a previous run")
    x.add_argument("--sdk", dest="x86sim_sdk",
                   help="the Darwin SDK for the Linux build: an iOS SDK version (26.5), a bundle path, 'auto' (the SDK of "
                        "--os's iOS version) or 'default'; default ORCHARD_X86SIM_SDK, else auto with a fitting Swift (docs/x86sim.md)")
    x.add_argument("--appearance", choices=["light", "dark"])
    x.add_argument("--console", action="store_true", help="follow the app's stdout/stderr until it exits")
    x.add_argument("args", nargs="*", help="arguments for the app")
    x.set_defaults(func=cmd_native_run)

    x = ns.add_parser("stop", help="stop the phone")
    common(x)
    x.set_defaults(func=cmd_native_stop)

    x = ns.add_parser("prio", help="every running phone's display path and apps at nice ORCHARD_X86SIM_NICE (default -5), "
                                   "also phones started from x86sim serve's hub")
    x.add_argument("--watch", action="store_true", help="keep doing it (new phones, apps started from the home screen)")
    x.add_argument("--interval", type=float, default=2.0, help="seconds between passes with --watch (default 2)")
    x.set_defaults(func=cmd_native_prio)

    x = ns.add_parser("x", help="any x86sim command on the phone: screenshot, tap, logs, ui, status_bar, ...")
    common(x)
    x.add_argument("--phone", help="another x86sim phone than orchard-<model>-<os>")
    x.add_argument("rest", nargs=argparse.REMAINDER)
    x.set_defaults(func=cmd_native_x)
