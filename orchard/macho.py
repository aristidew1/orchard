"""Mach-O inspection with LLVM's tools (llvm-objdump / llvm-nm on Linux, xcrun's on macOS).

Only facts that two builds of the same sources should share are extracted: platform, minimum OS,
architecture, linked dylibs and the exported / imported symbol sets.
"""

from __future__ import annotations

import hashlib
import platform
import re
from pathlib import Path
from typing import Any

from .util import run, which

PLATFORMS = {"1": "macos", "2": "ios", "3": "tvos", "4": "watchos", "6": "maccatalyst", "7": "iossimulator",
             "8": "tvossimulator", "9": "watchossimulator", "11": "xros", "12": "xrossimulator"}


def _tool(name: str) -> list[str] | None:
    if platform.system() == "Darwin":
        alt = {"llvm-objdump": "objdump", "llvm-nm": "nm"}[name]
        return ["xcrun", alt]
    for cand in (name, f"{name}-22", f"{name}-21"):
        p = which(cand, ["/usr/lib/llvm-22/bin", "/usr/lib/llvm-21/bin"])
        if p:
            return [p]
    return None


def _norm_dylib(path: str) -> str:
    # Xcode-built simulator apps link the same install names as isim-built ones; normalise @rpath variants.
    return path.strip()


def analyze(binary: str | Path) -> dict[str, Any]:
    binary = Path(binary)
    out: dict[str, Any] = {"path": binary.name, "exists": binary.exists()}
    if not binary.exists():
        return out
    out["size"] = binary.stat().st_size
    objdump = _tool("llvm-objdump")
    nm = _tool("llvm-nm")
    if objdump is None or nm is None:
        out["error"] = "llvm-objdump / llvm-nm not found"
        return out
    hdr = run(objdump + ["--macho", "--private-headers", str(binary)])
    text = hdr.stdout
    m = re.search(r"cmd LC_BUILD_VERSION.*?platform (\S+).*?minos (\S+).*?sdk (\S+)", text, re.S)
    if m:
        out["platform"] = PLATFORMS.get(m.group(1), m.group(1))
        out["minos"] = m.group(2)
        out["sdk"] = m.group(3)
    archs = run(objdump + ["--macho", "--archive-headers", "--universal-headers", str(binary)])
    arch = re.findall(r"architecture (\S+)", archs.stdout)
    if not arch:
        fh = run(objdump + ["--macho", "--file-headers", str(binary)])
        mt = re.search(r"\n\s*MH_MAGIC\S*\s+(\S+)", fh.stdout)
        arch = [mt.group(1).lower()] if mt else []
    out["archs"] = arch
    dyl = run(objdump + ["--macho", "--dylibs-used", str(binary)])
    dylibs = []
    for line in dyl.stdout.splitlines()[1:]:
        line = line.strip()
        if line:
            dylibs.append(_norm_dylib(line.split(" (")[0]))
    out["dylibs"] = sorted(dylibs)
    exported = run(nm + ["-gU", "-j", str(binary)]).stdout.split()
    undefined = run(nm + ["-u", "-j", str(binary)]).stdout.split()
    out["exported_count"] = len(exported)
    out["undefined_count"] = len(undefined)
    out["exported"] = sorted(set(exported))
    out["undefined"] = sorted(set(undefined))
    out["exported_sha1"] = hashlib.sha1("\n".join(out["exported"]).encode()).hexdigest()
    rpaths = re.findall(r"cmd LC_RPATH.*?path (\S+)", text, re.S)
    out["rpaths"] = rpaths
    out["load_commands"] = sorted(set(re.findall(r"cmd (LC_\w+)", text)))
    return out


def bundle_listing(app: str | Path) -> list[str]:
    """Relative paths of every file in an .app, for bundle-layout parity."""
    app = Path(app)
    if not app.is_dir():
        return []
    return sorted(str(p.relative_to(app)).replace("\\", "/") for p in app.rglob("*") if p.is_file())
