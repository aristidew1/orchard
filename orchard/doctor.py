"""`ios doctor`: what this host has, and which capabilities that enables. Every line is a measured fact."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import sys
from pathlib import Path
from typing import Any

from .util import host_info, run, which

OK, WARN, FAIL, INFO = "ok", "warn", "missing", "info"


def _ver(argv: list[str], rx: str = r"(\d+\.\d+(?:\.\d+)?)") -> str | None:
    r = run(argv, timeout=30)
    m = re.search(rx, r.stdout + r.stderr) if r.returncode in (0, 1) else None
    return m.group(1) if m else None


def checks() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(area: str, name: str, status: str, detail: str, fix: str = "") -> None:
        out.append({"area": area, "check": name, "status": status, "detail": detail, "fix": fix})

    h = host_info()
    add("host", "system", INFO, f"{h.get('distro', h['system'])} {h['release']} {h['machine']}, {h.get('cpu', '?')}, "
        f"{h.get('cpus')} threads, {h.get('mem_gb', '?')} GB" + (" (WSL2)" if h.get("wsl") else ""))
    if h["system"] != "Linux":
        add("host", "linux", WARN, "the simulator backend runs on Linux (or WSL2); this host can only run reference "
            "measurements (macOS) or the harness itself")
    free = shutil.disk_usage(os.path.expanduser("~")).free / 1e9
    add("host", "disk", OK if free > 20 else WARN, f"{free:.0f} GB free in $HOME", "isim + toolchains need ~10 GB")
    add("host", "python", OK if sys.version_info >= (3, 11) else FAIL, sys.version.split()[0], "Python 3.11+")
    for mod, why in (("numpy", "image metrics"), ("PIL", "screenshots"), ("skimage", "SSIM (optional: fallback built in)")):
        try:
            __import__(mod)
            add("host", f"python:{mod}", OK, why)
        except ImportError:
            add("host", f"python:{mod}", WARN if mod == "skimage" else FAIL, f"{why}: not installed", f"pip install {mod}")

    isim = os.environ.get("ORCHARD_ISIM") or which("isim", ["/opt/orchard/bin"])
    if isim:
        v = run([isim, "version"], timeout=30)
        add("simulator", "isim", OK if v.ok else FAIL, (v.stdout.strip().splitlines() or ["?"])[0] + f" ({isim})")
        tc = run([isim, "toolchain", "status"], timeout=60)
        good = tc.ok and "6.2.4" in tc.stdout
        add("simulator", "swift toolchain for isim", OK if good else FAIL,
            (tc.stdout.strip().splitlines() or ["?"])[0][:160], "isim toolchain install  (Swift 6.2.4 exactly)")
    else:
        add("simulator", "isim", FAIL, "not found", "scripts/install.sh, or the isim installer")
    clang = which("clang", ["/usr/lib/llvm-22/bin", "/usr/lib/llvm-21/bin"])
    cv = _ver([clang, "--version"]) if clang else None
    swifty = clang and ("swift" in os.path.realpath(clang))
    add("simulator", "clang (LLVM's)", OK if cv and int(cv.split(".")[0]) >= 21 and not swifty else FAIL,
        f"{clang} {cv}" if clang else "not found", "clang/lld 21+ from apt.llvm.org (not a Swift toolchain's)")
    lld = which("ld64.lld", ["/usr/lib/llvm-22/bin", "/usr/lib/llvm-21/bin"])
    add("simulator", "ld64.lld", OK if lld else FAIL, lld or "not found", "lld 21+")
    for lib, pc in (("SDL3", "sdl3"), ("cairo", "cairo"), ("pango", "pango"), ("fontconfig", "fontconfig")):
        r = run(["pkg-config", "--modversion", pc], timeout=10)
        add("simulator", lib, OK if r.ok else WARN, r.stdout.strip() if r.ok else "pkg-config cannot find it",
            "needed to build isim from source; releases bundle what they need")
    xg = which("xcodegen")
    add("build", "xcodegen", OK if xg else INFO, xg or "not installed (only needed to regenerate corpus projects)")
    for tool, why in (("ffmpeg", "ios record"), ("Xvfb", "window tests on headless hosts")):
        add("tools", tool, OK if which(tool) else INFO, which(tool) or f"not installed ({why})")

    # GPU / graphics
    smi = which("nvidia-smi", ["/usr/lib/wsl/lib"])
    if smi:
        r = run([smi, "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"], timeout=20)
        add("gpu", "nvidia", OK if r.ok else WARN, r.stdout.strip() or r.stderr.strip()[:120])
    vk = which("vulkaninfo")
    if vk:
        r = run([vk, "--summary"], timeout=30)
        devs = re.findall(r"deviceName\s*=\s*(.+)", r.stdout)
        add("gpu", "vulkan", OK if devs else WARN, ", ".join(d.strip() for d in devs) or "no Vulkan device")
    else:
        add("gpu", "vulkan", WARN, "vulkaninfo not installed; no Vulkan path verified",
            "apt install vulkan-tools mesa-vulkan-drivers (WSL2: Mesa's dzn driver)")
    add("gpu", "isim rendering", INFO, "isim draws with cairo/pango on the CPU and runs Metal on the CPU (LIMITATIONS.md)")

    # Devices
    for tool in ("idevice_id", "pymobiledevice3", "go-ios"):
        add("device", tool, OK if which(tool) else INFO, which(tool) or "not installed (physical devices)")
    add("device", "device builds (arm64, Apple SDK)", INFO,
        "not done on Linux: Apple's SDK is licensed for Apple hardware only; use Xcode on a macOS runner (docs/DEVICE.md)")
    add("reference", "Xcode reference runs", INFO, "on macOS: .github/workflows/reference-macos.yml (GitHub macOS runners)")

    # Debugging: Swift 6.2.4's LLDB through isim debug (needs libpython3.12 and libxml2.so.2)
    tc = Path(os.environ.get("ISIM_SWIFT_TOOLCHAIN", "/opt/swift-6.2.4"))
    lldb = tc / "usr/bin/lldb"
    if lldb.exists():
        from .commands import lldb_env
        env = lldb_env()
        r = run([str(lldb), "--version"], env={"LD_LIBRARY_PATH": env.get("ISIM_LLDB_LIBRARY_PATH"),
                                               "PYTHONHOME": env.get("ISIM_LLDB_PYTHONHOME")}, timeout=60)
        add("debug", "LLDB (Swift 6.2.4)", OK if r.ok else FAIL, (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr) else "",
            "" if r.ok else "scripts/install.sh installs libpython3.12 under the orchard prefix")
    else:
        add("debug", "LLDB (Swift 6.2.4)", FAIL, f"{lldb} not found", "isim toolchain install")

    # x86sim (opt-in, personal use: Apple's own simulator runtime on Linux; see orchard/backends/x86sim.py)
    from .backends.x86sim import _find_x86sim
    x86 = _find_x86sim()[0]
    if Path(x86).exists():
        rt = Path.home() / ".local/share/x86sim/runtimes"
        runtimes = sorted(d.name for d in rt.iterdir() if d.name.split("-")[0] in ("ios", "tvos", "watchos", "xros")) if rt.is_dir() else []
        add("x86sim", "x86sim (opt-in)", OK if runtimes else WARN, f"{x86}; runtimes: {', '.join(runtimes) or 'none'}",
            "" if runtimes else "x86sim runtime fetch <build>")
    else:
        add("x86sim", "x86sim (opt-in)", INFO, "not installed (optional; Apple's runtime on non-Apple hardware: personal use only)")
    return out


def doctor(json_out: bool = False) -> int:
    rows = checks()
    if json_out:
        print(json.dumps(rows, indent=2))
    else:
        mark = {OK: "✔", WARN: "!", FAIL: "✘", INFO: "·"}
        area = None
        for r in rows:
            if r["area"] != area:
                area = r["area"]
                print(f"\n[{area}]")
            line = f"  {mark[r['status']]} {r['check']}: {r['detail']}"
            if r["status"] in (FAIL, WARN) and r["fix"]:
                line += f"\n      → {r['fix']}"
            print(line)
        caps = capabilities(rows)
        print("\n[capabilities]")
        for k, v in caps.items():
            print(f"  {mark[v[0]]} {k}: {v[1]}")
    return 1 if any(r["status"] == FAIL for r in rows if r["area"] in ("simulator", "host")) else 0


def capabilities(rows: list[dict[str, Any]]) -> dict[str, tuple[str, str]]:
    st = {r["check"]: r["status"] for r in rows}
    sim_ok = st.get("isim") == OK
    swift_ok = st.get("swift toolchain for isim") == OK
    clang_ok = st.get("clang (LLVM's)") == OK and st.get("ld64.lld") == OK
    return {
        "run prebuilt simulator apps": (OK if sim_ok else FAIL, "isim run"),
        "build Swift apps for the simulator": (OK if sim_ok and swift_ok else FAIL, "isim build + Swift 6.2.4"),
        "build Objective-C/C/C++ for the simulator": (OK if sim_ok and clang_ok else FAIL, "isim build + LLVM clang/lld"),
        "debug with LLDB (ios debug)": (OK if sim_ok and st.get("LLDB (Swift 6.2.4)") == OK else FAIL,
                                         "isim debug: source breakpoints, bt, frame variable, Swift expr"),
        "Apple's own runtime (x86sim, opt-in)": (OK if st.get("x86sim (opt-in)") == OK else INFO,
                                                 "personal use only; needs the user's Xcode.xip for app installs"),
        "GPU-accelerated rendering": (WARN, "not available: CPU rendering (ROADMAP.md, graphics)"),
        "device builds / archives / IPA": (INFO, "macOS runner with Xcode (licence)"),
    }
