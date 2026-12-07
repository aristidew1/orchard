"""Binary parity of two Kotlin/Native frameworks (a Mac's and Linux's): what two builds of the same sources should share.

Measured, never interpreted away: the exported and undefined symbol sets (llvm-nm), the Objective-C classes the
framework exports, the generated header, module map and Info.plist, the Mach-O build versions (platform, minimum OS,
SDK) of the binary or of each archive member, the archive members, and the sizes of the code and data.
"""

from __future__ import annotations

import collections
import difflib
import plistlib
import re
import shutil
from pathlib import Path
from typing import Any

from ..util import run

PLATFORMS = {"1": "macos", "2": "ios", "3": "tvos", "4": "watchos", "6": "maccatalyst", "7": "iossimulator",
             "8": "tvossimulator", "9": "watchossimulator", "11": "xros", "12": "xrossimulator"}


def _tool(name: str) -> str:
    for d in ("/usr/lib/llvm-22/bin", "/usr/lib/llvm-21/bin", "/usr/local/bin", "/usr/bin"):
        p = Path(d) / name
        if p.exists():
            return str(p)
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} not found (LLVM's tools are needed to read Mach-O)")
    return found


# -- parsers (unit-tested on the tools' output) ------------------------------------------------------------------------
def parse_nm_names(text: str) -> set[str]:
    """Symbol names from `llvm-nm -j` output; archive member headers ("lib.a(x.o):") and blank lines skipped."""
    out = set()
    for line in text.splitlines():
        s = line.strip()
        if not s or s.endswith(":") and ("(" in s or "/" in s or s.endswith(".o:")):
            continue
        out.add(s)
    return out


def parse_build_versions(text: str) -> list[dict[str, str]]:
    """LC_BUILD_VERSION (platform, minos, sdk) and LC_VERSION_MIN_* entries from `llvm-objdump --macho --private-headers`."""
    found: list[dict[str, str]] = []
    cur: dict[str, str] | None = None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"cmd (LC_BUILD_VERSION|LC_VERSION_MIN_\w+)$", s)
        if m:
            cur = {"cmd": m.group(1)}
            found.append(cur)
            continue
        if s.startswith("cmd "):
            cur = None
            continue
        if cur is None:
            continue
        m = re.match(r"(platform|minos|sdk|version|tool)\s+(\S+)", s)
        if m:
            key, val = m.groups()
            if key == "platform":
                val = PLATFORMS.get(val, val)
            if key == "tool":                       # LC_BUILD_VERSION's tool entries: the linker that made the image
                cur["tool"] = val
                continue
            if key == "version":
                if cur["cmd"] == "LC_BUILD_VERSION":    # a tool's version, not the minimum OS
                    cur["tool"] = f"{cur.get('tool', '?')} {val}"
                    continue
                key = "minos"
            cur[key] = val
    return found


def parse_load_commands(text: str) -> list[str]:
    """The load commands of one Mach-O image, in order (`llvm-objdump --macho --private-headers`)."""
    return [m.group(1) for m in re.finditer(r"^\s*cmd (LC_\w+)\s*$", text, re.M)]


def parse_dylibs(text: str) -> tuple[str | None, list[str]]:
    """The install name (LC_ID_DYLIB) and linked dylibs (LC_LOAD_DYLIB and kin) from --private-headers output."""
    ident, deps = None, []
    cmd = None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"cmd (LC_\w+)$", s)
        if m:
            cmd = m.group(1)
            continue
        m = re.match(r"name (\S+)", s)
        if m and cmd:
            if cmd == "LC_ID_DYLIB":
                ident = m.group(1)
            elif cmd in ("LC_LOAD_DYLIB", "LC_LOAD_WEAK_DYLIB", "LC_REEXPORT_DYLIB", "LC_LAZY_LOAD_DYLIB"):
                deps.append(m.group(1))
    return ident, deps


def parse_size_totals(text: str) -> dict[str, int]:
    """Sums of llvm-size's Berkeley columns (text, data, bss) over every member or the binary."""
    tot = {"text": 0, "data": 0, "bss": 0}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and all(p.isdigit() for p in parts[:3]):
            tot["text"] += int(parts[0])
            tot["data"] += int(parts[1])
            tot["bss"] += int(parts[2])
    return tot


def set_overlap(a: set[str], b: set[str], show: int = 40) -> dict[str, Any]:
    common = a & b
    union = a | b
    return {"a": len(a), "b": len(b), "common": len(common),
            "jaccard": round(len(common) / len(union), 4) if union else 1.0,
            "only_a": sorted(a - b)[:show], "only_b": sorted(b - a)[:show],
            "only_a_count": len(a - b), "only_b_count": len(b - a)}


def text_diff(a: str, b: str, name: str, context: int = 1, limit: int = 200) -> dict[str, Any]:
    al, bl = a.splitlines(), b.splitlines()
    diff = list(difflib.unified_diff(al, bl, f"a/{name}", f"b/{name}", n=context, lineterm=""))
    changed_a = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))
    changed_b = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
    return {"identical": al == bl, "lines_a": len(al), "lines_b": len(bl), "removed": changed_a, "added": changed_b,
            "diff": diff[:limit]}


# -- framework facts ---------------------------------------------------------------------------------------------------
def framework_binary(fw: Path) -> Path:
    info = fw / "Info.plist"
    name = fw.stem
    if info.is_file():
        try:
            name = plistlib.loads(info.read_bytes()).get("CFBundleExecutable", name)
        except Exception:  # noqa: BLE001 - a broken plist still has the binary named after the bundle
            pass
    return fw / name


def binary_kind(path: Path) -> str:
    with open(path, "rb") as f:
        head = f.read(16)
    if head.startswith(b"!<arch>\n"):
        return "static"
    if head[:4] in (b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe"):
        filetype = int.from_bytes(head[12:16], "little")
        return {1: "object", 2: "executable", 6: "dynamic"}.get(filetype, f"mach-o-{filetype}")
    if head[:4] in (b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca"):
        return "universal"
    return "unknown"


def describe(fw: Path) -> dict[str, Any]:
    fw = Path(fw)
    binary = framework_binary(fw) if fw.is_dir() else fw
    kind = binary_kind(binary)
    nm, objdump, size = _tool("llvm-nm"), _tool("llvm-objdump"), _tool("llvm-size")
    defined = parse_nm_names(run([nm, "-g", "-j", "--defined-only", str(binary)], timeout=600).stdout)
    undefined = parse_nm_names(run([nm, "-g", "-j", "--undefined-only", str(binary)], timeout=600).stdout)
    headers = run([objdump, "--macho", "--private-headers", str(binary)], timeout=600).stdout
    versions = parse_build_versions(headers)
    ident, deps = parse_dylibs(headers)
    d: dict[str, Any] = {
        "path": str(fw), "binary": binary.name, "kind": kind, "bytes": binary.stat().st_size,
        "sizes": parse_size_totals(run([size, str(binary)], timeout=600).stdout),
        "build_versions": dict(collections.Counter(
            f"{v.get('platform', '?')} minos {v.get('minos', '?')} sdk {v.get('sdk', '-')}" for v in versions)),
        "linkers": sorted({v["tool"] for v in versions if "tool" in v}),
        "load_commands": parse_load_commands(headers) if kind == "dynamic" else None,
        "defined": defined, "undefined": undefined,
    }
    if kind == "static":
        members = run([_tool("llvm-ar"), "t", str(binary)], timeout=600).stdout.split()
        d["members"] = len(members)
        d["member_names"] = members
    if kind == "dynamic":
        d["install_name"] = ident
        d["dylibs"] = deps
    if fw.is_dir():
        hdrs = {p.name: p.read_text(encoding="utf-8", errors="replace") for p in sorted((fw / "Headers").glob("*.h"))}
        d["headers"] = hdrs
        mm = fw / "Modules/module.modulemap"
        d["modulemap"] = mm.read_text() if mm.exists() else None
        info = fw / "Info.plist"
        d["info_plist"] = plistlib.loads(info.read_bytes()) if info.exists() else None
        d["files"] = sorted(str(p.relative_to(fw)) for p in fw.rglob("*") if p.is_file())
    return d


def objc_classes(symbols: set[str]) -> set[str]:
    return {s.split("_OBJC_CLASS_$_", 1)[1] for s in symbols if "_OBJC_CLASS_$_" in s}


def kotlin_functions(symbols: set[str]) -> set[str]:
    return {s for s in symbols if s.startswith("_kfun:") or s.startswith("kfun:")}


FACTS = ("path", "binary", "kind", "bytes", "sizes", "build_versions", "linkers", "members", "install_name", "dylibs",
         "load_commands")


def compare_descriptions(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    res: dict[str, Any] = {
        "a": {k: a.get(k) for k in FACTS},
        "b": {k: b.get(k) for k in FACTS},
        "same_kind": a["kind"] == b["kind"],
        "defined_symbols": set_overlap(a["defined"], b["defined"]),
        "undefined_symbols": set_overlap(a["undefined"], b["undefined"]),
        "objc_classes": set_overlap(objc_classes(a["defined"]), objc_classes(b["defined"])),
        "kotlin_functions": set_overlap(kotlin_functions(a["defined"]), kotlin_functions(b["defined"])),
        "build_versions_equal": a["build_versions"] == b["build_versions"],
        "size_ratio": round(b["bytes"] / a["bytes"], 4) if a.get("bytes") else None,
        "text_ratio": round(b["sizes"]["text"] / a["sizes"]["text"], 4) if a["sizes"]["text"] else None,
    }
    if "member_names" in a and "member_names" in b:
        res["archive_members"] = set_overlap(set(a["member_names"]), set(b["member_names"]))
    if "dylibs" in a and "dylibs" in b:
        res["dylibs_equal"] = a["dylibs"] == b["dylibs"]
        res["dylibs_same_set"] = set(a["dylibs"]) == set(b["dylibs"])
    if a.get("load_commands") and b.get("load_commands"):
        res["load_commands"] = set_overlap(set(a["load_commands"]), set(b["load_commands"]))
    if "headers" in a and "headers" in b:
        names = sorted(set(a["headers"]) | set(b["headers"]))
        res["headers"] = {n: text_diff(a["headers"].get(n, ""), b["headers"].get(n, ""), f"Headers/{n}") for n in names}
        res["modulemap"] = text_diff(a.get("modulemap") or "", b.get("modulemap") or "", "Modules/module.modulemap")
        ia, ib = a.get("info_plist") or {}, b.get("info_plist") or {}
        res["info_plist"] = {k: {"a": ia.get(k), "b": ib.get(k)} for k in sorted(set(ia) | set(ib)) if ia.get(k) != ib.get(k)}
        res["files"] = set_overlap(set(a["files"]), set(b["files"]))
    return res


def compare_frameworks(a: Path, b: Path) -> dict[str, Any]:
    return compare_descriptions(describe(a), describe(b))


# -- compiler arguments ------------------------------------------------------------------------------------------------
def normalize_konanc_args(lines: list[str]) -> list[str]:
    """A KGP argument file (kotlinc-native-args*.lst, one quoted argument per line) with host paths reduced to what
    two hosts can share: libraries by their file name, outputs and temporary files by their role."""
    out = []
    prev = ""
    for raw in lines:
        a = raw.strip().strip('"')
        if not a:
            continue
        if prev in ("-library", "-l", "-output", "-o") or a.startswith("/"):
            if prev in ("-output", "-o"):
                a = "<output>/" + Path(a).name
            else:
                a = "<lib>/" + Path(a).name
        elif a.startswith("-Xinclude="):
            a = "-Xinclude=<klib>/" + Path(a.split("=", 1)[1]).name
        elif a.startswith(("-Xexternal-dependencies=", "-Xdump-perf=", "-Xauto-cache-from=", "-Xic-cache-dir=")):
            a = a.split("=", 1)[0] + "=<path>"
        elif a.startswith("-Xexport-library="):
            a = "-Xexport-library=<lib>/" + Path(a.split("=", 1)[1]).name
        out.append(a)
        prev = raw.strip().strip('"')
    return out


def compare_args(a: list[str], b: list[str]) -> dict[str, Any]:
    na, nb = normalize_konanc_args(a), normalize_konanc_args(b)
    return {"identical": na == nb, "a": len(na), "b": len(nb),
            "only_a": [x for x in na if x not in nb], "only_b": [x for x in nb if x not in na],
            "same_order": [x for x in na if x in nb] == [x for x in nb if x in na]}
