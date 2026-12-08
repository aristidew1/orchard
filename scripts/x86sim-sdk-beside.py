#!/usr/bin/env python3
"""Install another Xcode's Darwin SDK BESIDE the one `x86sim dev setup sdk --xip` registered, for Linux builds with
`x86sim tool xcodebuild` (orchard's x86sim backend picks it with ORCHARD_X86SIM_SDK, `ios native run --sdk`).

The registered SDK (SwiftPM's ~/.swiftpm/swift-sdks/darwin.artifactbundle) and x86sim's cache (~/.cache/xtool) are
never written; neither are the parts phones use (Apple's simulator parts, xcresulttool). In DIR (default
~/x86sim/sdk<Xcode version without dots>, e.g. ~/x86sim/sdk266 for Xcode 26.6):

  darwin-iPhoneOS<v>.xtoolsdk                       the portable SDK xtool builds from the .xip, as x86sim's cache copy
  darwin-iPhoneOS<v>.xtoolsdk.version.plist         Xcode's version.plist          (x86sim keeps both beside its cache;
  darwin-iPhoneOS<v>.xtoolsdk.SiriSSUKitModel       Xcode's App Shortcuts phrases   orchard passes SSU_RESOURCES)
  swiftpm/swift-sdks/darwin.artifactbundle          the bundle builds use: `xtool sdk install` with XDG_CONFIG_HOME=DIR,
                                                    then completed as x86sim completes the registered one

Steps, as x86sim 0387084b's `dev setup sdk` (tools/launcher/core/src/dev/setup: sdk::build_and_register, sdk::complete,
swiftbuild::complete_bundle): verify the .xip (`x86sim account verify-xip`), `xtool sdk build` (slim), `xtool sdk
install`, then the bundle's tools (actool, the `x86sim tool` wrappers, sweetpad's link, xcodebuild / xcode-select), the
settings Swift Build needs on Linux (strings encodings, no text-based stubs, cross-import overlays) and x86sim's
OpenAppleMacros server. The SDK-independent files are copied from the registered bundle, which must exist.

  scripts/x86sim-sdk-beside.py Xcode_26.6.xip [DIR]

Environment: X86SIM (the x86sim command, default ~/x86sim/deploy/x86sim, else x86sim on PATH), XTOOL
(~/.local/bin/xtool), X86SIM_SWIFT (x86sim's Swift, ~/.local/share/x86sim-dev/swift/usr/bin). Apple's files stay on
this machine: nothing here is published (docs/x86sim.md, licence boundary).
"""
from __future__ import annotations

import json
import lzma
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

HOME = Path.home()
PLATFORMS = ["iPhoneOS", "iPhoneSimulator", "MacOSX", "AppleTVOS", "AppleTVSimulator", "WatchOS", "WatchSimulator",
             "XROS", "XRSimulator"]
SSU = "Contents/Frameworks/SiriSSUKitModel.framework/Versions/A/Resources"


def say(*a) -> None:
    print("[x86sim-sdk-beside]", *a, flush=True)


# -- reading members of a .xip (xar, then pbzx, then a cpio "odc" archive) -------------------------------------------
def _content_range(f) -> tuple[int, int]:
    magic, hsize, _ver, toc_c, _toc_u, _alg = struct.unpack(">4sHHQQI", f.read(28))
    if magic != b"xar!":
        raise SystemExit("not a .xip (xar) file")
    f.seek(hsize)
    toc = ET.fromstring(zlib.decompress(f.read(toc_c)))
    for fe in toc.iter("file"):
        if fe.findtext("name") == "Content":
            d = fe.find("data")
            return hsize + toc_c + int(d.findtext("offset")), int(d.findtext("length"))
    raise SystemExit("no Content in the .xip")


def _pbzx(f, start: int, length: int):
    f.seek(start)
    if f.read(4) != b"pbzx":
        raise SystemExit("the .xip's Content is not pbzx")
    f.read(8)
    while f.tell() < start + length:
        usize, csize = struct.unpack(">QQ", f.read(16))
        data = f.read(csize)
        yield data if csize == usize else lzma.decompress(data)


class _Stream:
    def __init__(self, chunks):
        self.chunks, self.buf = chunks, bytearray()

    def _fill(self, n: int) -> None:
        while len(self.buf) < n:
            try:
                self.buf += next(self.chunks)
            except StopIteration:
                return

    def read(self, n: int) -> bytes:
        self._fill(n)
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def skip(self, n: int) -> None:
        while n > 0:
            self._fill(1)
            if not self.buf:
                return
            k = min(n, len(self.buf))
            del self.buf[:k]
            n -= k


def xip_extract(xip: Path, out: Path, prefixes: list[str]) -> int:
    """The regular files of Xcode.app under `prefixes` (paths inside the .app, e.g. Contents/version.plist) into OUT."""
    n = 0
    with open(xip, "rb") as f:
        s = _Stream(_pbzx(f, *_content_range(f)))
        while True:
            h = s.read(76)
            if len(h) < 76 or h[:6] != b"070707":
                break
            mode, namesize, fsize = int(h[18:24], 8), int(h[59:65], 8), int(h[65:76], 8)
            name = s.read(namesize)[:-1].decode("utf-8", "surrogateescape")
            if name == "TRAILER!!!":
                break
            rel = name[2:] if name.startswith("./") else name
            parts = rel.split("/", 1)
            inner = parts[1] if len(parts) == 2 and parts[0].endswith(".app") else rel
            if (mode & 0o170000) == 0o100000 and any(inner == p or inner.startswith(p + "/") for p in prefixes):
                dst = out / inner
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(s.read(fsize))
                n += 1
            else:
                s.skip(fsize)
    return n


# -- completing the bundle as x86sim completes the registered one -----------------------------------------------------
def _sdk_dirs(bundle: Path) -> list[Path]:
    out = []
    for p in PLATFORMS:
        d = bundle / f"Developer/Platforms/{p}.platform/Developer/SDKs"
        out += sorted(q for q in d.iterdir() if q.is_dir() and not q.is_symlink()) if d.is_dir() else []
    return out


def _write_plist(path: Path, d: dict, binary: bool) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        plistlib.dump(d, f, fmt=plistlib.FMT_BINARY if binary else plistlib.FMT_XML, sort_keys=not binary)
    os.replace(tmp, path)


def _copy(src: Path, dst: Path) -> None:
    if dst.is_symlink() or dst.exists():
        dst.unlink()
    if src.is_symlink():
        dst.symlink_to(os.readlink(src))
    else:
        shutil.copy2(src, dst)


def complete(new: Path, reg: Path, side: str) -> None:
    tc, regtc = (b / "Developer/Toolchains/XcodeDefault.xctoolchain" for b in (new, reg))
    if not (new / "version.plist").exists():                              # complete_bundle
        shutil.copy2(side + ".version.plist", new / "version.plist")
    inc = tc / "usr/include/swift"                                       # the Swift toolchain's bridging headers
    if not inc.is_symlink() and not inc.exists() and (regtc / "usr/include/swift").is_symlink():
        inc.parent.mkdir(parents=True, exist_ok=True)
        inc.symlink_to(os.readlink(regtc / "usr/include/swift"))
    cl = tc / "usr/lib/swift/clang"
    if not cl.is_symlink() and not cl.exists():
        vs = sorted((n.name for n in (tc / "usr/lib/clang").iterdir() if n.name[:1].isdigit()),
                    key=lambda v: [int(x) for x in v.split(".") if x.isdigit()])
        if vs:
            cl.symlink_to(f"../clang/{vs[0]}")
    for p in PLATFORMS:                                                  # patch_sdk
        info = new / f"Developer/Platforms/{p}.platform/Info.plist"
        if info.is_file():
            d = plistlib.loads(info.read_bytes())
            d.setdefault("DefaultProperties", {})["STRINGS_FILE_INPUT_ENCODING"] = "utf-8"
            _write_plist(info, d, binary=False)
    t = json.loads((new / "toolset-swb.json").read_text())
    t.setdefault("swiftCompiler", {})["extraCLIOptions"] = ["-Xfrontend", "-enable-cross-import-overlays"]
    t.setdefault("linker", {})["extraCLIOptions"] = ["-lswiftCore", "-L/usr/lib/swift", "-all_load"]
    (new / "toolset-swb.json").write_text(json.dumps(t, indent=4, sort_keys=True))
    for sdk in _sdk_dirs(new):
        j = sdk / "SDKSettings.json"
        if j.is_file():
            d = json.loads(j.read_text())
            dp = d.setdefault("DefaultProperties", {})
            dp.update(STRINGS_FILE_INPUT_ENCODING="utf-8", STRINGS_FILE_OUTPUT_ENCODING="binary")
            dp.setdefault("GENERATE_INTERMEDIATE_TEXT_BASED_STUBS", "NO")
            dp.setdefault("GENERATE_TEXT_BASED_STUBS", "NO")
            j.write_text(json.dumps(d, separators=(",", ":")))
        pl = sdk / "SDKSettings.plist"
        d = plistlib.loads(pl.read_bytes()) if pl.is_file() else {}
        d.setdefault("DefaultProperties", {}).update(GENERATE_INTERMEDIATE_TEXT_BASED_STUBS="NO", GENERATE_TEXT_BASED_STUBS="NO")
        _write_plist(pl, d, binary=True)                                  # binary, as Xcode ships it
    for p in PLATFORMS:                                                  # sdk_tools, complete_bundle
        if not (new / f"Developer/Platforms/{p}.platform").is_dir():
            continue
        rbin = reg / f"Developer/Platforms/{p}.platform/Developer/usr/bin"
        nbin = new / f"Developer/Platforms/{p}.platform/Developer/usr/bin"
        nbin.mkdir(parents=True, exist_ok=True)
        for tool in ("actool", "ibtool", "momc", "xcstringstool", "sweetpad"):
            if (rbin / tool).is_symlink() or (rbin / tool).exists():
                _copy(rbin / tool, nbin / tool)
    (new / "Developer/usr/bin").mkdir(parents=True, exist_ok=True)
    for tool in ("xcodebuild", "xcode-select"):
        _copy(reg / "Developer/usr/bin" / tool, new / "Developer/usr/bin" / tool)
    _copy(reg / "OpenAppleMacrosServer", new / "OpenAppleMacrosServer")   # install_oam
    plugins = new / "Developer/Platforms/iPhoneOS.platform/Developer/usr/lib/swift/host/plugins"
    plugins.mkdir(parents=True, exist_ok=True)
    for f in ("libSwiftDataMacros.so", "libFoundationMacros.so"):
        (plugins / f).write_bytes(b"")
    hp = regtc / "usr/lib/swift/host-plugins"                           # x86sim's build/linux-swiftc.sh, if it ran
    if hp.is_dir() and not (tc / "usr/lib/swift/host-plugins").exists():
        shutil.copytree(hp, tc / "usr/lib/swift/host-plugins")


def registered_bundle() -> Path:
    if os.environ.get("XDG_CONFIG_HOME"):
        return Path(os.environ["XDG_CONFIG_HOME"]) / "swiftpm/swift-sdks/darwin.artifactbundle"
    if not (HOME / ".swiftpm/swift-sdks").exists() and (HOME / ".config/swiftpm/swift-sdks").exists():
        return HOME / ".config/swiftpm/swift-sdks/darwin.artifactbundle"
    return HOME / ".swiftpm/swift-sdks/darwin.artifactbundle"


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2
    xip = Path(sys.argv[1]).resolve()
    reg = registered_bundle()
    if not (reg / "OpenAppleMacrosServer").is_file():
        raise SystemExit(f"no registered Darwin SDK at {reg}: run x86sim dev setup sdk --xip <Xcode.xip> first")
    x86sim = os.environ.get("X86SIM") or next((str(p) for p in [HOME / "x86sim/deploy/x86sim"] if p.is_file()), None) \
        or shutil.which("x86sim") or "x86sim"
    xtool = os.environ.get("XTOOL") or str(HOME / ".local/bin/xtool")
    swift = os.environ.get("X86SIM_SWIFT") or str(HOME / ".local/share/x86sim-dev/swift/usr/bin")
    env = {**os.environ, "PATH": f"{swift}:{HOME / '.local/bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}"}

    say("checking the .xip's signature and checksums")
    subprocess.run([x86sim, "account", "verify-xip", str(xip)], check=True)
    work = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
    have = sorted(work.glob("darwin-iPhoneOS*.xtoolsdk")) if work else []
    tmp = (work or HOME / "x86sim") / ".sdk-beside-xcode"
    if have and Path(str(have[-1]) + ".version.plist").is_file():         # a run before kept them: no second read
        tmp.mkdir(parents=True, exist_ok=True)
        (tmp / "Contents").mkdir(exist_ok=True)
        shutil.copy2(str(have[-1]) + ".version.plist", tmp / "Contents/version.plist")
        if Path(str(have[-1]) + ".SiriSSUKitModel").is_dir():
            shutil.rmtree(tmp / SSU, ignore_errors=True)
            shutil.copytree(str(have[-1]) + ".SiriSSUKitModel", tmp / SSU)
    else:
        say("Xcode's version.plist and SiriSSUKitModel resources (one read of the .xip)")
        shutil.rmtree(tmp, ignore_errors=True)
        xip_extract(xip, tmp, ["Contents/version.plist", SSU])
    ver = plistlib.loads((tmp / "Contents/version.plist").read_bytes())
    xcode = str(ver.get("CFBundleShortVersionString"))
    say(f"Xcode {xcode} ({ver.get('ProductBuildVersion')})")
    d = work or HOME / f"x86sim/sdk{xcode.replace('.', '')}"
    d.mkdir(parents=True, exist_ok=True)
    if os.path.realpath(d) in (os.path.realpath(HOME / ".swiftpm"), os.path.realpath(HOME / ".cache/xtool")):
        raise SystemExit(f"{d}: not the registered SDK's or x86sim's cache directory")

    cached = sorted(d.glob("darwin-iPhoneOS*.xtoolsdk"))
    if not cached:
        say("xtool sdk build (slim, as x86sim builds its cache; about 15 minutes)")
        build = d / ".build"
        shutil.rmtree(build, ignore_errors=True)
        build.mkdir()
        subprocess.run([xtool, "sdk", "build", str(xip), str(build)], check=True, env=env)
        sdks = build / "darwin.xtoolsdk/Developer/Platforms/iPhoneOS.platform/Developer/SDKs"
        name = sorted(n.name[:-4] for n in sdks.iterdir() if n.name.startswith("iPhoneOS") and n.name[8:9].isdigit())[-1]
        (build / "darwin.xtoolsdk").rename(d / f"darwin-{name}.xtoolsdk")
        shutil.rmtree(build, ignore_errors=True)
        cached = [d / f"darwin-{name}.xtoolsdk"]
    side = str(cached[-1])
    shutil.copy2(tmp / "Contents/version.plist", side + ".version.plist")
    shutil.rmtree(side + ".SiriSSUKitModel", ignore_errors=True)
    if (tmp / SSU).is_dir():
        shutil.copytree(tmp / SSU, side + ".SiriSSUKitModel")
    shutil.rmtree(tmp, ignore_errors=True)

    bundle = d / "swiftpm/swift-sdks/darwin.artifactbundle"
    if not bundle.is_dir():
        say(f"xtool sdk install into {bundle} (XDG_CONFIG_HOME={d}; SwiftPM's own registration is not touched)")
        subprocess.run([xtool, "sdk", "install", side], check=True, env={**env, "XDG_CONFIG_HOME": str(d)})
    complete(bundle, reg, side)
    sims = bundle / "Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs"
    say(f"done: {bundle} ({', '.join(sorted(p.name for p in sims.iterdir()))}); "
        f"build with it: ORCHARD_X86SIM_SDK={bundle} (or the iOS SDK version)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
