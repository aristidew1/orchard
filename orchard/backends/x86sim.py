"""x86sim backend: Apple's real iOS simulator runtime on Linux (opt-in, for personal use only).

x86sim (https://github.com/x86sim/x86sim, GPL-3.0-or-later) runs Apple's own arm64 iOS simulator runtimes on x86-64
Linux: a Darling fork for the Mach-O/XNU layer, an arm64 translator, Metal on Vulkan (or the CPU). The app runs on
Apple's UIKit, SwiftUI and Foundation, not on re-implementations, so behaviour is Apple's by construction. Upstream
runs iOS 27.x; orchard's patches (patches/x86sim) add iOS 26.5, the version GitHub's Macs serve as a reference.

Licence boundary: Apple's simulator runtime and the parts of Xcode x86sim needs come from Apple and are licensed
for Apple-branded hardware only (Xcode and Apple SDKs Agreement). This backend is therefore never the default, is
meant for the user's own machine, and orchard never commits, uploads or redistributes anything from Apple.

What it can do here (docs/x86sim.md has the measurements):
- run apps built with Apple's SDK for the arm64 iOS Simulator (x86sim refuses x86_64-only binaries). The Xcode
  reference workflow keeps the corpus apps it builds (`ios bench run --keep-apps`); run them with
  `ios bench run --backend x86sim --prebuilt bench/results/<reference run>`;
- build on Linux with Apple's iOS SDK from the user's Xcode.xip (`x86sim dev setup sdk --xip ...`) and Apple's
  open-source Swift Build (`x86sim tool xcodebuild`); `.metal` files with Apple's Metal toolchain when
  ORCHARD_X86SIM_METAL names x86sim's build/linux-metal.sh. Without the SDK, build() says so precisely.
  ORCHARD_X86SIM_SDK picks another Xcode's SDK installed beside the registered one (e.g. Xcode 26.6's iOS 26.5 SDK
  for the iOS 26.5 phone; see SDK_ENV below).

ORCHARD_X86SIM: the x86sim command (an AppImage, a checkout's launcher, or a wrapper such as the iOS 26.5 one).
Without it: the wrapper scripts/x86sim-deploy.sh installs (~/x86sim/deploy/x86sim, X86SIM_DEPLOY), then `x86sim` on
PATH, then the release AppImage.
"""

from __future__ import annotations

import functools
import glob
import hashlib
import json
import os
import plistlib
import re
import shlex
import sys
import threading
import time
from pathlib import Path
from typing import Any

from ..procmon import monitor
from ..util import run, which
from . import BuildOutcome, DeviceSpec, LaunchOutcome, TestOutcome

DEVICE_PREFIX = "orchard"


def _deployed_x86sim() -> str | None:
    """The wrapper scripts/x86sim-deploy.sh installs ($X86SIM_DEPLOY/x86sim, default ~/x86sim/deploy/x86sim): x86sim
    with orchard's source patches (patches/x86sim), e.g. App Intents and localized App Shortcuts built as Xcode builds
    them. None when it is not there."""
    w = Path(os.environ.get("X86SIM_DEPLOY") or Path.home() / "x86sim/deploy") / "x86sim"
    return str(w) if w.is_file() and os.access(w, os.X_OK) else None


def _find_x86sim() -> list[str]:
    # ORCHARD_X86SIM, else the deployed patched x86sim, else one on PATH, else the release AppImage
    exe = os.environ.get("ORCHARD_X86SIM") or _deployed_x86sim() or which("x86sim")
    if not exe:
        # glob.glob, not Path.glob: /root may not be readable, which Path.glob raises on (Python 3.12)
        cands = [f for d in (Path.home() / "x86sim", Path("/root/x86sim"))
                 for f in sorted(glob.glob(f"{glob.escape(str(d))}/x86sim-*-x86_64.AppImage"))]
        exe = cands[-1] if cands else "x86sim"
    # The AppImage dispatches on its first argument; a checkout's cli/x86sim does not need it.
    return [exe, "x86sim"] if exe.endswith(".AppImage") else [exe]


# -- which Darwin SDK a Linux build uses ---------------------------------------------------------------------------
# `x86sim dev setup sdk --xip Xcode.xip` registers one Darwin SDK bundle with SwiftPM (Xcode 27.2's here), and
# `x86sim tool xcodebuild` builds with it unless DARWIN_SDK_BUNDLE / SWEETPAD_DARWIN_SDK name another. Other Xcodes'
# SDKs can sit beside it (docs/x86sim.md: Xcode 26.6's iOS 26.5 SDK in ~/x86sim/sdk266). ORCHARD_X86SIM_SDK picks one
# per build:
#   "" or "default"         the registered bundle, as before (x86sim's own choice; nothing is set);
#   a version               "26.5" (that iOS simulator SDK) or "26" (the newest 26.x);
#   "auto"                  the newest SDK of the phone's iOS major version, else the registered bundle;
#   unset                   "auto", with ORCHARD_X86SIM_SWIFT "auto", when a fitting Swift is at hand (X86simBackend);
#   a path                  a darwin.artifactbundle, or a directory holding swiftpm/swift-sdks/darwin.artifactbundle.
# A choice that matches no bundle fails the build and says so; it never falls back to another SDK.
SDK_ENV = "ORCHARD_X86SIM_SDK"


class SdkError(RuntimeError):
    pass


def _vkey(v: str) -> list[int]:
    return [int(x) for x in v.split(".") if x.isdigit()]


def registered_sdk_bundle() -> Path:
    """The bundle `x86sim dev setup sdk` registers, found as x86sim finds it (dev::sdk_bundle): $XDG_CONFIG_HOME/swiftpm,
    else ~/.swiftpm (~/.config/swiftpm when only that one exists)."""
    home = Path.home()
    if os.environ.get("XDG_CONFIG_HOME"):
        root = Path(os.environ["XDG_CONFIG_HOME"]) / "swiftpm"
    elif not (home / ".swiftpm/swift-sdks").exists() and (home / ".config/swiftpm/swift-sdks").exists():
        root = home / ".config/swiftpm"
    else:
        root = home / ".swiftpm"
    return root / "swift-sdks/darwin.artifactbundle"


def sdk_version(bundle: Path) -> str | None:
    """The iOS simulator SDK a Darwin SDK bundle holds ("26.5" for iPhoneSimulator26.5.sdk), or None."""
    d = Path(bundle) / "Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs"
    found = []
    for p in d.iterdir() if d.is_dir() else []:
        m = re.fullmatch(r"iPhoneSimulator(\d+(?:\.\d+)+)\.sdk", p.name)
        if m and p.is_dir():
            found.append(m.group(1))
    return max(found, key=_vkey) if found else None


def sdk_bundles() -> list[Path]:
    """The Darwin SDK bundles on this machine: the registered one, then those beside it, each
    <dir>/swiftpm/swift-sdks/darwin.artifactbundle or <dir>/darwin.artifactbundle for the directories in
    ORCHARD_X86SIM_SDKS (colon-separated; default ~/x86sim/sdk*)."""
    dirs = [Path(d) for d in os.environ.get("ORCHARD_X86SIM_SDKS", "").split(":") if d] \
        or sorted((Path.home() / "x86sim").glob("sdk*"))
    out = [registered_sdk_bundle()]
    for d in dirs:
        out += [d / "swiftpm/swift-sdks/darwin.artifactbundle", d / "darwin.artifactbundle"]
    seen, bundles = set(), []
    for b in out:
        key = os.path.realpath(b)
        if key not in seen and sdk_version(b):
            seen.add(key)
            bundles.append(b)
    return bundles


def resolve_sdk(choice: str | None, os_major: str | None = None) -> Path | None:
    """The bundle ORCHARD_X86SIM_SDK's value names (see SDK_ENV above); None for the registered bundle, as before."""
    c = (choice or "").strip()
    if c in ("", "default"):
        return None
    if "/" in c or c.startswith("~"):
        p = Path(c).expanduser()
        for b in (p, p / "swiftpm/swift-sdks/darwin.artifactbundle", p / "darwin.artifactbundle"):
            if sdk_version(b):
                return b
        raise SdkError(f"{SDK_ENV}={c}: no Darwin SDK bundle with an iPhoneSimulator SDK there")
    found = [(sdk_version(b), b) for b in sdk_bundles()]
    if c == "auto":
        want = str(os_major or "").split(".")[0]
        hits = [x for x in found if want and x[0].split(".")[0] == want]
        return max(hits, key=lambda x: _vkey(x[0]))[1] if hits else None
    if not re.fullmatch(r"\d+(\.\d+)*", c):
        raise SdkError(f"{SDK_ENV}={c}: give an iOS SDK version (26.5, 26), a bundle path, 'auto' or 'default'")
    hits = [x for x in found if x[0] == c or (c.count(".") == 0 and x[0].split(".")[0] == c)]
    if not hits:
        have = ", ".join(f"{v} ({b})" for v, b in found) or "none"
        raise SdkError(f"{SDK_ENV}={c}: no Darwin SDK bundle with the iOS {c} simulator SDK; installed: {have}")
    return max(hits, key=lambda x: _vkey(x[0]))[1]


def _sdk_side(bundle: Path, ext: str) -> Path | None:
    """What x86sim keeps beside its SDK cache (~/.cache/xtool/darwin-iPhoneOS<v>.xtoolsdk.<ext>: Xcode's version.plist,
    its SiriSSUKitModel resources), kept the same way beside a side-by-side bundle: <dir>/darwin-*.xtoolsdk.<ext> for
    <dir>/swiftpm/swift-sdks/darwin.artifactbundle. None for the registered bundle (x86sim finds its own)."""
    bundle = Path(bundle)
    root = bundle.parent.parent.parent if bundle.parent.name == "swift-sdks" else bundle.parent
    if os.path.realpath(bundle) == os.path.realpath(registered_sdk_bundle()):
        return None
    hits = sorted(root.glob(f"darwin-*.xtoolsdk.{ext}"))
    return hits[-1] if hits else None


def sdk_info(bundle: Path) -> dict[str, Any]:
    """The iOS SDK version and the Xcode a bundle came from (its version.plist), for run.json."""
    info: dict[str, Any] = {"bundle": str(bundle), "ios_sdk": sdk_version(bundle)}
    try:
        with open(Path(bundle) / "version.plist", "rb") as f:
            v = plistlib.load(f)
        info["xcode"] = f"{v.get('CFBundleShortVersionString')} ({v.get('ProductBuildVersion')})"
    except (OSError, ValueError, plistlib.InvalidFileException):
        pass
    return info


# ORCHARD_X86SIM_SWIFT (opt-in): another Swift compiler for a Linux build, as a toolchain directory (/opt/swift-6.3.3)
# or its swiftc. Swift Build finds its toolchain from the `swift` on its PATH and must keep x86sim's (6.4.2), so the
# backend passes Swift Build's own SWIFT_EXEC build setting for the compile steps (e.g. swift.org's Swift 6.3.3 with
# Xcode 26.6's SDK: Xcode 26.6 ships Swift 6.3.3), and that toolchain's SwiftPM resolves the packages (sweetpad runs
# `swift package dump-package / resolve / dump-pif` with the `swift` on its PATH; X86simBackend._swiftpm_shims), as
# Xcode resolves with its own: SwiftPM picks a package's manifest by its own version, and TCA's Package.swift (tools 6.4,
# swift-issue-reporting) under Swift 6.4 clashes with its dependencies' xctest-dynamic-overlay, where Xcode 26.6 takes
# its Package@swift-6.1.swift. clang and the other build tools stay sweetpad's. Unset: as before.
# "auto": the toolchain whose Swift major.minor is the one the build's SDK was made with (its Swift.swiftinterface's
# swift-compiler-version: 6.3 for Xcode 26.6's iOS 26.5 SDK, 6.4 for Xcode 27.2's), looked for in ORCHARD_X86SIM_SWIFTS
# (colon-separated toolchain directories; default /opt/swift-*); none when x86sim's own Swift already is that version
# or no such toolchain is installed. A Swift Testing target needs it: the swift-testing macros come with the compiler,
# and Swift 6.4's expand to calls (`sourceBounds:`, Testing.__SourceBounds) that Xcode 26.6's Testing.framework lacks.
SWIFT_ENV = "ORCHARD_X86SIM_SWIFT"


def sdk_swift_version(bundle: Path) -> str | None:
    """The Swift major.minor an SDK's own interfaces were made with ("6.3" for Xcode 26.6's iOS 26.5 SDK)."""
    d = Path(bundle) / "Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk/usr/lib/swift/Swift.swiftmodule"
    for f in sorted(d.glob("*.swiftinterface")) if d.is_dir() else []:
        with open(f, errors="replace") as fh:
            m = re.search(r"swift-compiler-version: Apple Swift version (\d+\.\d+)", fh.read(600))
        if m:
            return m.group(1)
    return None


def _toolchain_version(root: Path) -> str | None:
    m = re.search(r"swift-(\d+\.\d+(?:\.\d+)?)", Path(os.path.realpath(root)).name)
    return m.group(1) if m else None


def swift_compiler(choice: str | None, bundle: Path | None = None) -> str | None:
    """The swiftc ORCHARD_X86SIM_SWIFT's value names (for "auto", the one matching `bundle`'s SDK, else the registered
    one's); None when unset or when x86sim's own Swift fits. Raises SdkError when a path names no swiftc."""
    c = (choice or "").strip()
    if not c:
        return None
    if c == "auto":
        want = sdk_swift_version(bundle or registered_sdk_bundle())
        own = _toolchain_version(Path.home() / ".local/share/x86sim-dev/swift")
        if not want or (own and own.startswith(want + ".")):
            return None
        roots = [Path(d) for d in os.environ.get("ORCHARD_X86SIM_SWIFTS", "").split(":") if d] \
            or sorted(Path("/opt").glob("swift-*"))
        hits = [(v, r) for r in roots if (v := _toolchain_version(r)) and (v + ".").startswith(want + ".")
                and os.access(r / "usr/bin/swiftc", os.X_OK)]
        return str(max(hits, key=lambda x: _vkey(x[0]))[1] / "usr/bin/swiftc") if hits else None
    p = Path(c).expanduser()
    for swiftc in (p, p / "usr/bin/swiftc", p / "bin/swiftc"):
        if swiftc.is_file() and swiftc.name == "swiftc" and os.access(swiftc, os.X_OK):
            return str(swiftc)
    raise SdkError(f"{SWIFT_ENV}={c}: no swiftc there (give a Swift toolchain directory or its usr/bin/swiftc)")


@functools.lru_cache(maxsize=None)
def _swiftpm_libs(bindir: str) -> str | None:
    """The LD_LIBRARY_PATH a toolchain's swift-package needs to start: "" for none, else the first directory of
    ORCHARD_X86SIM_SWIFT_LIBS (colon-separated; default /opt/libxml2/lib) that makes it start: swift.org's Ubuntu builds
    of Swift 6.3 link libxml2.so.2, which Debian testing and Kali replaced with libxml2.so.16. None: it does not start."""
    exe = [str(Path(bindir) / "swift-package"), "--version"]
    if run(exe, timeout=60).returncode == 0:
        return ""
    for d in [d for d in os.environ.get("ORCHARD_X86SIM_SWIFT_LIBS", "/opt/libxml2/lib").split(":") if d]:
        if Path(d).is_dir() and run(exe, env={"LD_LIBRARY_PATH": d}, timeout=60).returncode == 0:
            return d
    return None


# -- which x86sim, and where its data is --------------------------------------------------------------------------
# x86sim 0.18 and later need none of orchard's patched parts: the launcher, the Metal server and iOS 26.x are upstream's,
# the data root's x86sim.env names the Vulkan driver (scripts/x86sim-v020.sh writes it), and the app picks the GPU itself.
UPSTREAM_GPU = (0, 18)


def wrapper_export(cmd: list[str], name: str) -> str | None:
    """A variable an x86sim wrapper script exports (`export X86SIM_DATA=/root/x86sim/v020/data X86SIM_CACHE=...`), read
    from its text; None for a binary, an AppImage or a wrapper that does not set it."""
    try:
        with open(cmd[0], "rb") as f:
            head = f.read(4096)
    except (OSError, IndexError):
        return None
    if not head.startswith(b"#!"):
        return None
    m = re.search(rf"^\s*export\s(?:.*\s)?{re.escape(name)}=(\S+)", head.decode(errors="replace"), re.M)
    return os.path.expandvars(m.group(1).strip("\"'")) if m else None


def data_root(cmd: list[str]) -> Path:
    """The data root an x86sim command uses (runtimes/, app/<version>/, var/, x86sim.env): the one its wrapper exports,
    else X86SIM_DATA, else $XDG_DATA_HOME/x86sim."""
    d = wrapper_export(cmd, "X86SIM_DATA") or os.environ.get("X86SIM_DATA")
    return Path(d) if d else Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "x86sim"


def installed_versions(data: Path) -> list[str]:
    """The x86sim versions unpacked in a data root (app/<version>), oldest first (0.9.0 before 0.11.0)."""
    app = Path(data) / "app"
    return sorted((d.name for d in app.iterdir() if d.is_dir() and _vkey(d.name)), key=_vkey) if app.is_dir() else []


def env_file(data: Path) -> dict[str, str]:
    """The variables a data root's x86sim.env exports for every x86sim command of that root."""
    try:
        text = (Path(data) / "x86sim.env").read_text(errors="replace")
    except OSError:
        return {}
    return {m.group(1): m.group(2).strip("\"'") for m in re.finditer(r"^\s*(?:export\s+)?(\w+)=(\S*)", text, re.M)}


def _write_exec(f: Path, body: str) -> None:
    if not f.exists() or f.read_text() != body:
        f.write_text(body)
        f.chmod(0o755)


def _renders_on_cpu(label: str | None) -> bool | None:
    """True for a CPU renderer ("CPU (llvmpipe)", lavapipe), False for a GPU, None when unknown."""
    if not label:
        return None
    low = label.lower()
    return "cpu" in low or "llvmpipe" in low or "lavapipe" in low


class X86simBackend:
    name = "x86sim"

    def __init__(self, x86sim: list[str] | None = None, sdk: str | None = None):
        self.cmd = x86sim or _find_x86sim()
        # ORCHARD_X86SIM_SDK unless given (ios native run --sdk); "" or "default" keeps x86sim's registered SDK. Unset:
        # "auto" with Swift "auto", measured 2026-12-08 (x86sim-26-sdk265-swift633: Xcode 26.6's iOS 26.5 SDK with Swift
        # 6.3.3 on the iOS 26.5 phone, framework 99.7, Screens 0.9993, tests 14/14, 38/38 reproducible; nothing changes
        # for iOS 27). A defaulted "auto" takes another Xcode's SDK only when a Swift its interfaces were made with is at
        # hand (sdk_bundle): Swift 6.4 cannot build a Swift Testing target against Xcode 26.6's Testing.framework.
        env_sdk, env_swift = os.environ.get(SDK_ENV), os.environ.get(SWIFT_ENV)
        self.sdk_defaulted = sdk is None and env_sdk is None
        self.sdk = (env_sdk if env_sdk is not None else "auto") if sdk is None else sdk
        self.swift = env_swift if env_swift is not None else "auto"     # "" keeps sweetpad's Swift (x86sim's 6.4.2)
        self.env = {"APPIMAGE_EXTRACT_AND_RUN": "1"}  # WSL and containers often lack FUSE for AppImages
        self.gpu: bool | None = None        # phones on the GPU / the CPU as said here; None: wants_gpu() decides
        self.device_spec: DeviceSpec | None = None
        self.run_os: str | None = None      # the benchmark run's iOS (bench runner), for builds without a device
        self._phones: dict[str, str] = {}
        self._devdirs: dict[str, str] = {}

    def x(self, *args: str, phone: str | None = None, timeout: float = 600):
        argv = self.cmd + (["--phone", phone] if phone else []) + list(args)
        return run(argv, env=self.env, timeout=timeout)

    def data(self) -> Path:
        """The data root of this backend's x86sim (data_root)."""
        return data_root(self.cmd)

    def version(self) -> tuple[int, ...]:
        """The x86sim version as numbers ((0, 20, 0)): the AppImage's name carries it, else the newest app/<version> of
        its data root; () when neither says."""
        m = re.search(r"x86sim-(\d+(?:\.\d+)+)", Path(self.cmd[0]).name)
        installed = installed_versions(self.data())
        return tuple(_vkey(m.group(1) if m else installed[-1] if installed else ""))

    def upstream_gpu(self) -> bool:
        """Whether this x86sim renders on the GPU by itself, with the Vulkan driver its data root's x86sim.env names, and
        takes none of orchard's patched parts (0.18 and later)."""
        return self.version() >= UPSTREAM_GPU

    def describe(self) -> dict[str, Any]:
        data = self.data()
        m = re.search(r"x86sim-(\d+(?:\.\d+)+)", Path(self.cmd[0]).name)
        installed = installed_versions(data)
        version = m.group(1) if m else (f"{installed[-1]} (installed app; command {self.cmd[0]})" if installed else None)
        rt = data / "runtimes"
        return {"backend": self.name, "x86sim": self.cmd[0], "version": version,
                "runtimes": sorted(d.name for d in rt.iterdir() if d.name.split("-")[0] in ("ios", "tvos", "watchos", "xros")) if rt.is_dir() else [],
                "sdk": self.describe_sdk(),
                **({"swift": self.describe_swift()} if self.swift else {}),
                "licence_note": "Apple's simulator runtime on non-Apple hardware: personal use only, never published"}

    def sdk_bundle(self) -> Path | None:
        """The Darwin SDK bundle this backend's builds use (ORCHARD_X86SIM_SDK, see SDK_ENV); None for x86sim's registered
        one. Raises SdkError for a choice no installed bundle matches."""
        # a build-only app is built with no device (bench runner), but for the run's iOS (run_os): before 2026-12-09 the
        # TCA examples of an iOS 26 run were built with the registered (Xcode 27.2) SDK and Swift 6.4
        b = resolve_sdk(self.sdk, self.device_spec.os if self.device_spec else self.run_os)
        if b is not None and self.sdk_defaulted and (
                os.path.realpath(b) == os.path.realpath(registered_sdk_bundle()) or not self._swift_fits(b)):
            # the registered SDK is used as before, with nothing set; and the default never pairs an SDK with a Swift
            # that cannot build its Swift Testing targets
            return None
        return b

    def _swift_fits(self, bundle: Path) -> bool:
        """Whether this backend's builds would compile with a Swift of the major.minor `bundle`'s interfaces were made
        with: x86sim's own, the one ORCHARD_X86SIM_SWIFT names, or for "auto" an installed toolchain."""
        want = sdk_swift_version(bundle)
        own = _toolchain_version(Path.home() / ".local/share/x86sim-dev/swift")
        if not want or (own and own.startswith(want + ".")):
            return True
        if self.swift and self.swift != "auto":
            return True     # the user named a compiler
        try:
            return self.swift == "auto" and swift_compiler("auto", bundle) is not None
        except SdkError:
            return False

    def describe_sdk(self) -> dict[str, Any]:
        """Which SDK Linux builds use, for run.json: the choice, the bundle, its iOS SDK and Xcode."""
        try:
            b = self.sdk_bundle()
        except SdkError as e:
            return {"choice": self.sdk, "error": str(e)}
        return {"choice": self.sdk or "default", **sdk_info(b or registered_sdk_bundle())}

    def describe_swift(self) -> dict[str, Any]:
        """The Swift compiler ORCHARD_X86SIM_SWIFT names, for run.json (only when it is set)."""
        try:
            swiftc = swift_compiler(self.swift, self.sdk_bundle())
        except SdkError as e:
            return {"choice": self.swift, "error": str(e)}
        if swiftc is None:
            return {"choice": self.swift, "swiftc": None, "version": "x86sim's own Swift (sweetpad's pin)"}
        v = run([swiftc, "--version"], timeout=60) if swiftc else None
        first = ((v.stdout or v.stderr).strip().splitlines() or [""])[0] if v else ""
        return {"choice": self.swift, "swiftc": swiftc, "version": first}

    # -- build -------------------------------------------------------------------------------
    def _build_env(self) -> dict[str, str]:
        # x86sim's own Swift (6.4.2, its Swift Build and SDK registration) first, and not another project's Swift in
        # /usr/local/bin: without it Swift Build stops with "Could not determine path to developer directory".
        home = Path.home()
        dirs = [str(home / ".local/share/x86sim-dev/swift/usr/bin"), str(home / ".local/bin"),
                "/usr/sbin", "/usr/bin", "/sbin", "/bin"]
        env = {**self.env}
        swiftpm = self._swiftpm_shims(env)
        if swiftpm:
            dirs.insert(0, swiftpm)
        shims = self._metal_shims(env, self.data())
        if shims:
            dirs.insert(0, shims)
        env["PATH"] = ":".join(dirs)
        llvm = self._linker_shim()
        if llvm:
            env["SWEETPAD_LLVM"] = llvm
        env.update(self._sdk_env())
        return env

    def _sdk_env(self) -> dict[str, str]:
        """The variables x86sim's `tool xcodebuild` and sweetpad read for another SDK than the registered one
        (ORCHARD_X86SIM_SDK): the bundle, and the SiriSSUKitModel resources of the same Xcode for App Shortcuts training
        (x86sim otherwise takes the newest it kept, Xcode 27.2's). Nothing for the default. Raises SdkError."""
        b = self.sdk_bundle()
        if b is None:
            return {}
        env = {"DARWIN_SDK_BUNDLE": str(b), "SWEETPAD_DARWIN_SDK": str(b)}
        ssu = _sdk_side(b, "SiriSSUKitModel")
        if ssu and not os.environ.get("SSU_RESOURCES"):
            env["SSU_RESOURCES"] = str(ssu)
        return env

    # The program sweetpad runs as its LLVM tools (SWEETPAD_LLVM; it calls it with argv[0] "ld64.lld" or "dsymutil"):
    # every link goes to x86sim_ld.py (ld64's alias of a dylib's symbol, which Debug app extensions need, and the debug
    # map in ld64's layout, which CoreSymbolication needs for source lines), everything else straight to sweetpad's
    # own LLVM binary, argv[0] kept.
    _LD_SHIM_C = r"""#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static const char *LLVM = %(llvm)s, *PY = %(py)s, *SCRIPT = %(script)s;
int main(int argc, char **argv) {
    const char *b = strrchr(argv[0], '/');
    b = b ? b + 1 : argv[0];
    if (strstr(b, "ld64.lld")) {
        char **v = calloc(argc + 3, sizeof *v);
        v[0] = (char *)PY; v[1] = "-I"; v[2] = (char *)SCRIPT;
        for (int k = 1; k < argc; k++) v[k + 2] = argv[k];
        setenv("X86SIM_LD_LLVM", LLVM, 1);
        execv(PY, v);
        return 127;
    }
    execv(LLVM, argv);
    return 127;
}
"""

    @classmethod
    def _linker_shim(cls) -> str | None:
        """SWEETPAD_LLVM for Linux builds: Swift Build links a Debug app extension's .debug.dylib with
        `-alias _NSExtensionMain ___debug_main_executable_dylib_entry_point`, which ld64.lld refuses ("TODO: support
        aliasing to symbols of kind 3"); x86sim_ld.py makes Apple's re-export instead, and writes every image's debug
        map in ld64's layout. None when sweetpad's LLVM binary or a C compiler is missing (the link then fails as
        before)."""
        import shutil
        import subprocess
        import sys
        data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
        llvm = os.environ.get("SWEETPAD_LLVM") or str(data / "omarchy-apple-dev/swiftbuild/current/libexec/sweetpad/llvm")
        if not Path(llvm).is_file() or "orchard-x86sim-ld" in llvm:
            return None
        llvm = os.path.realpath(llvm)
        script = Path(__file__).with_name("x86sim_ld.py").resolve()
        q = lambda s: json.dumps(str(s))   # a C string literal for a path
        src = cls._LD_SHIM_C % {"llvm": q(llvm), "py": q(os.path.realpath(sys.executable)), "script": q(script)}
        d = Path(os.environ.get("ORCHARD_SCRATCH") or "/tmp") / "orchard-x86sim-ld"
        exe, c = d / "llvm", d / "llvm.c"
        if exe.is_file() and c.is_file() and c.read_text() == src:
            return str(exe)
        cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang") \
            or str(Path.home() / ".local/share/x86sim-dev/swift/usr/bin/clang")
        d.mkdir(parents=True, exist_ok=True)
        c.write_text(src)
        r = subprocess.run([cc, "-O2", "-o", str(exe) + ".tmp", str(c)], capture_output=True, text=True)
        if r.returncode != 0:
            c.unlink(missing_ok=True)
            return None
        os.replace(str(exe) + ".tmp", exe)
        return str(exe)

    @staticmethod
    def _metal_shims(env: dict[str, str], data: Path | None = None) -> str | None:
        """`metal` / `metallib` for Swift Build's CompileMetalFile steps: Apple's own Metal toolchain run under Darling
        by x86sim's build/linux-metal.sh (its toolchain is fetched with build/metal-toolchain.py, a public Apple
        download). Set ORCHARD_X86SIM_METAL to that script; without it a target with .metal files fails with
        "unable to spawn process 'metal'", as before."""
        script = os.environ.get("ORCHARD_X86SIM_METAL")
        if not script or not Path(script).is_file():
            return None
        data = data or data_root([])
        if not os.environ.get("X86SIM_PREFIX"):
            # linux-metal.sh needs a Darling prefix; the installed x86sim's is the one that runs its tools.
            apps = [data / "app" / v / "darling-userns" for v in installed_versions(data)]
            apps = [a for a in apps if a.is_dir()]
            if apps:
                env["X86SIM_PREFIX"] = str(apps[-1])
        d = Path(os.environ.get("ORCHARD_SCRATCH") or "/tmp") / "orchard-x86sim-metal"
        d.mkdir(parents=True, exist_ok=True)
        for tool in ("metal", "metallib"):
            f = d / tool
            # One Metal container per Darling tree (X86SIM_PREFIX, which the x86sim wrapper may set itself, so it is read
            # when the tool runs): linux-metal.sh's default container ($X86SIM_SCRATCH/metal-prefix) is shared, and its
            # darlingserver outlives the build, so an iOS 27 build (the installed Darling) after an iOS 26 one (x26's
            # private Darling tree) failed "Cannot examine the Darling container (process N): Permission denied"
            # (q1209-27-gpu, MetalProbe). X86SIM_METAL_DPREFIX set by the user wins.
            body = (f'#!/bin/sh\n'
                    f'if [ -z "$X86SIM_METAL_DPREFIX" ]; then\n'
                    f'  X86SIM_METAL_DPREFIX="${{X86SIM_SCRATCH:-$HOME/.cache/x86sim}}/metal-prefix-'
                    f'$(printf %s "$X86SIM_PREFIX" | md5sum | cut -c1-8)"; export X86SIM_METAL_DPREFIX\n'
                    f'fi\n'
                    f'exec "{script}" {tool} "$@"\n')
            if not f.exists() or f.read_text() != body:
                f.write_text(body)
                f.chmod(0o755)
        return str(d)

    def _swiftpm_shims(self, env: dict[str, str]) -> str | None:
        """For a build that compiles with another Swift (ORCHARD_X86SIM_SWIFT, see SWIFT_ENV): a PATH directory whose
        `swift`, `swift-package` and `swift-build` are that toolchain's, for sweetpad's package resolution, and in `env`
        X86SIM_SWBUILD_REAL, a swbuild that takes the directory off its PATH again (Swift Build finds its toolchain from
        the `swift` on PATH: "Unexpected toolchain layout" otherwise). SwiftPM 6.3's dump-pif is given
        `--build-system swiftbuild` (6.4's default; "PIF generation is not applicable to the native build system").
        None when the build uses x86sim's own Swift, or when that SwiftPM does not start here (said)."""
        try:
            swiftc = swift_compiler(self.swift, self.sdk_bundle())
        except SdkError:
            return None
        if not swiftc:
            return None
        bindir = Path(swiftc).parent
        libs = _swiftpm_libs(str(bindir))
        if libs is None:
            print(f"orchard: {bindir}/swift-package does not start (libxml2.so.2? ORCHARD_X86SIM_SWIFT_LIBS): packages "
                  f"resolve with x86sim's Swift instead", file=sys.stderr)
            return None
        d = Path(os.environ.get("ORCHARD_SCRATCH") or "/tmp") / \
            f"orchard-x86sim-swiftpm-{hashlib.sha1(str(bindir).encode()).hexdigest()[:8]}"
        d.mkdir(parents=True, exist_ok=True)
        ldp = f"export LD_LIBRARY_PATH={shlex.quote(libs)}${{LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}}\n" if libs else ""
        for tool in ("swift", "swift-package", "swift-build"):
            _write_exec(d / tool, "#!/bin/sh\n" + ldp + f"T={shlex.quote(str(bindir / tool))}\n"
                        'case " $* " in *" dump-pif "*) case " $* " in *" --build-system "*) ;; *)\n'
                        '  if [ "$1" = package ]; then shift; exec "$T" package --build-system swiftbuild "$@"; fi\n'
                        '  exec "$T" --build-system swiftbuild "$@";; esac;; esac\n'
                        'exec "$T" "$@"\n')
        real = env.get("X86SIM_SWBUILD_REAL") or os.environ.get("X86SIM_SWBUILD_REAL") or str(
            Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
            / "omarchy-apple-dev/swiftbuild/current/libexec/sweetpad/swbuild")
        _write_exec(d / "swbuild", '#!/bin/sh\nPATH=$(printf %s "$PATH" | tr : "\\n" | grep -vxF '
                    f'{shlex.quote(str(d))} | paste -sd: -)\nexport PATH\nexec {shlex.quote(real)} "$@"\n')
        env["X86SIM_SWBUILD_REAL"] = str(d / "swbuild")
        return str(d)

    @staticmethod
    def _kotlin_env(workdir: Path, project: str) -> dict[str, str]:
        """For a Kotlin Multiplatform app, whose script phase builds its framework with Gradle
        (embedAndSignAppleFrameworkForXcode): the environment that makes the Kotlin Gradle plugin link it on Linux with
        orchard's Kotlin/Native for iOS (orchard/kotlin, docs/kotlin.md). Nothing for other projects."""
        from ..kotlin import KotlinError, say, xcode_build_env
        try:
            return xcode_build_env(Path(workdir), project)
        except KotlinError as e:   # the phase then fails as it would without orchard, and the reason is said
            say(f"{project}: no Kotlin/Native for iOS on this host: {e}")
            return {}

    def _swift_settings(self) -> list[str]:
        """ORCHARD_X86SIM_SWIFT (opt-in, see SWIFT_ENV): Swift Build's SWIFT_EXEC for another Swift compiler. Raises
        SdkError when it names no swiftc."""
        swiftc = swift_compiler(self.swift, self.sdk_bundle())
        return [f"SWIFT_EXEC={swiftc}"] if swiftc else []

    def _sdk_ready(self) -> bool:
        if self.sdk_bundle() is not None:   # a bundle chosen by ORCHARD_X86SIM_SDK holds an iOS simulator SDK
            return True
        st = run(self.cmd + ["dev", "status"], env=self._build_env(), timeout=120)
        lines = (st.stdout or "").splitlines()
        return any(l.split()[:3] == ["ok", "iOS", "SDK"] for l in lines if l.strip())

    def build(self, workdir: Path, project: str, scheme: str, configuration: str = "Debug",
              out_dir: Path | None = None, timeout: float = 3600) -> BuildOutcome:
        """Apple's iOS SDK (from the user's Xcode.xip) and Apple's open-source Swift Build, on Linux: x86sim's
        `tool xcodebuild`, which takes xcodebuild's arguments. The products are arm64 iOS-simulator builds."""
        try:
            self.sdk_bundle()
            swift = self._swift_settings()
        except SdkError as e:
            return BuildOutcome(False, 0.0, 2, None, [str(e)], [], str(e), [])
        if not self._sdk_ready():
            msg = ("x86sim builds need Apple's iOS SDK from the user's Xcode.xip (x86sim dev setup sdk --xip Xcode.xip); "
                   "run apps built by Xcode instead: ios bench run --backend x86sim --prebuilt <reference run>")
            return BuildOutcome(False, 0.0, 2, None, [msg], [], msg, [])
        kind = "-workspace" if project.endswith(".xcworkspace") else "-project"
        dd = (out_dir or Path(workdir) / "build") / "DerivedData"
        argv = self.cmd + ["tool", "xcodebuild", kind, project, "-scheme", scheme, "-configuration", configuration,
                           "-destination", "generic/platform=iOS Simulator", "-derivedDataPath", str(dd)] + swift + ["build"]
        # Swift Build runs script phases with xcodebuild's environment plus the build settings, as Xcode does.
        r = run(argv, cwd=workdir, env={**self._build_env(), **self._kotlin_env(workdir, project)}, timeout=timeout)
        from .common import diagnostics
        errors, warnings = diagnostics(r.stdout + "\n" + r.stderr)
        apps = sorted((dd / "Build" / "Products" / f"{configuration}-iphonesimulator").glob("*.app"))
        app = str(apps[0]) if apps else None
        return BuildOutcome(r.ok and app is not None, round(r.seconds, 2), r.returncode, app, errors, warnings, r.tail(60), argv)

    # -- devices ----------------------------------------------------------------------------
    def runtime_for(self, os_major: str) -> str | None:
        """The newest installed iOS runtime of that major version, as x86sim's `--ios` takes it ("26.5")."""
        rt = self.data() / "runtimes"
        versions = []
        for d in rt.iterdir() if rt.is_dir() else []:
            parts = d.name.split("-")          # ios-26.5-23F77-arm64
            if len(parts) >= 3 and parts[0] == "ios" and parts[1].split(".")[0] == os_major and (d / "RuntimeRoot").is_dir():
                versions.append(parts[1])
        versions.sort(key=lambda v: [int(x) for x in v.split(".") if x.isdigit()])
        return versions[-1] if versions else None

    def device(self, spec: DeviceSpec, name: str | None = None, status_bar: bool = True) -> str:
        # Benchmark phones are named like the Xcode reference's simulator (orchard-bench-<device>-<os>), so
        # SIMULATOR_DEVICE_NAME and UIDevice.name read the same on both sides; `ios native` passes its own name.
        # ORCHARD_X86SIM_PHONE names another phone for a run, so that two runs on one machine do not share a phone.
        name = name or os.environ.get("ORCHARD_X86SIM_PHONE") or f"{DEVICE_PREFIX}-bench-{spec.key}-{spec.os}"
        if name in self._phones:
            return name
        listing = self.x("device", "list", timeout=120).stdout or ""
        if not re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", listing):   # the whole name, not a prefix of another
            ios = self.runtime_for(spec.os)
            if not ios:
                raise RuntimeError(f"x86sim: no iOS {spec.os} runtime installed (x86sim runtime fetch <build>)")
            r = self.x("device", "create", "--model", spec.apple_name, "--ios", ios, name, timeout=300)
            if not r.ok:
                raise RuntimeError(f"x86sim device create {spec.apple_name} iOS {ios}: {(r.stderr or r.stdout)[-400:]}")
        # The renderer is chosen per phone, explicitly: a data root's x86sim.env may give every phone the GPU's
        # environment (so that phones started from x86sim serve's hub get the GPU), and a phone's helper then takes the
        # GPU unless the phone is set to the CPU. The benchmark renders on the CPU (lavapipe) unless the GPU is asked
        # for (VK_ADD_DRIVER_FILES here or in the environment, as `ios native` and --gpu runs set it).
        want_gpu = self.wants_gpu()
        self.x("gpu", "set", "auto" if want_gpu else "cpu", phone=name, timeout=60)
        # A running phone is used as it is: the first launch after a reboot sometimes got no answer in 50 s, which scored
        # a whole probe run 0 (seen twice in the symbolication work). It is sent home first, for an app may be in front
        # (0.2 s; asking `wait home` there takes 30 s to say no). It is rebooted when it does not get there, or runs on
        # the other renderer (it keeps the one it started with): stopped, then started. `x86sim start` reboots a running
        # phone too, but with 0.20 `wait home` then never saw its home screen (2 of 2: "its app list did not answer").
        renderer = self.renders_on(name)
        if renderer is None:                    # off, still booting, or an x86sim that does not say
            at_home = self.x("wait", "home", "5", phone=name, timeout=90).ok
        else:
            at_home = False
            if want_gpu != _renders_on_cpu(renderer):
                self.x("button", "home", phone=name, timeout=60)
                at_home = self.x("wait", "home", "30", phone=name, timeout=120).ok
            if not at_home:
                self.x("stop", name, timeout=300)
        if not at_home:
            self.x("start", name, "--wait", "1800", timeout=2400)
        w = self.x("wait", "home", "1800", phone=name, timeout=2400)
        if not w.ok:
            raise RuntimeError(f"x86sim {name}: home screen not reached: {(w.stderr or w.stdout)[-400:]}")
        if status_bar:
            # The same fixed status bar as the Xcode reference (simctl status_bar override) and isim (ISIM_STATUS_TIME).
            self.x("status_bar", "override", "--time", "9:41", "--dataNetwork", "wifi", "--wifiBars", "3",
                   "--cellularBars", "4", "--batteryState", "charged", "--batteryLevel", "100", phone=name)
        self._phones[name] = spec.os
        return name

    def wants_gpu(self) -> bool:
        """Whether this backend's phones should render on the GPU: as `gpu` says (`ios native` with x86sim 0.18 and later),
        else a Vulkan driver named for it (VK_ADD_DRIVER_FILES in this backend's environment, as `ios native` sets it, or
        in the process environment, as --gpu scripts do)."""
        if self.gpu is not None:
            return self.gpu
        return bool(self.env.get("VK_ADD_DRIVER_FILES") or os.environ.get("VK_ADD_DRIVER_FILES"))

    def renders_on(self, name: str) -> str | None:
        """What a running phone renders on (`x86sim gpu --json`'s renders_on: "CPU (llvmpipe)", "Microsoft Direct3D12
        (NVIDIA ...) · discrete"), None when x86sim does not say (a phone that is off)."""
        import json
        r = self.x("gpu", "--json", phone=name, timeout=120)
        try:
            return json.loads(r.stdout or "{}").get("renders_on") or None
        except ValueError:
            return None

    def shutdown_all(self) -> None:
        for name in list(self._phones):
            self.x("stop", name, timeout=300)
        self._phones.clear()

    @staticmethod
    def _bundle_id(app: Path) -> str:
        with open(app / "Info.plist", "rb") as f:
            return plistlib.load(f)["CFBundleIdentifier"]

    def launch(self, app: str | Path, *, args: list[str] | None = None, device: DeviceSpec | None = None,
               appearance: str = "light", screenshots: list[tuple[float, str]] | None = None,
               timeout: float = 120, stop_when: str | None = None, script_extra: str = "",
               on_line=None) -> LaunchOutcome:
        device = device or self.device_spec or DeviceSpec()
        app = Path(app)
        phone = self.device(device)
        bid = self._bundle_id(app)
        self.x("terminate", bid, phone=phone, timeout=120)
        self.x("uninstall", bid, phone=phone, timeout=300)
        inst = self.x("install", str(app), phone=phone, timeout=900)
        retried = None
        if not inst.ok and "no answer" in (inst.stderr or inst.stdout):
            # installd did not answer within x86sim's 120 s, under load right after a build (fluidity run
            # fluid-x86sim-27, host load 17): once more, and the launch says so
            retried = f"x86sim install retried after: {(inst.stderr or inst.stdout).strip()[-300:]}"
            inst = self.x("install", str(app), phone=phone, timeout=900)
        if not inst.ok:
            return LaunchOutcome(False, inst.returncode, 0.0, False, False,
                                 ([retried] if retried else []) + [f"x86sim install failed: {(inst.stderr or inst.stdout)[-600:]}"])
        self.x("ui", "appearance", appearance, phone=phone, timeout=120)
        argv = self.cmd + ["--phone", phone, "launch", "--console", "--terminate-running-process", "--env", "TZ=UTC",
                           bid] + list(args or [])
        # Translated code is several times slower than native: allow more time than on a Mac.
        timeout = timeout * 4
        # Resources of the app's own process on this phone (it is started by the phone's launchd, not by the `launch`
        # command, whose tree is only the x86sim client: 18 MB "peak RSS"). Its RSS includes the translator's memory.
        ps = self._app_process(phone, app.name)
        shots: list[str] = []
        notes = [retried] if retried else []
        for attempt in (1, 2):
            if screenshots:
                holder: dict[str, Any] = {}
                appeared = threading.Event()

                def seen(line: str) -> None:
                    if "ORCHARD-EVENT appear" in line:
                        appeared.set()
                    if on_line is not None:
                        on_line(line)

                done = threading.Event()   # ends the launch command if it outlives the app (see below)
                th = threading.Thread(target=lambda: holder.setdefault("m", monitor(argv, env=self.env, timeout=timeout,
                                                                                    ps_match=ps, on_line=seen,
                                                                                    stop_event=done)),
                                      daemon=True)
                th.start()
                # A launch takes much longer than on a Mac (translated code), so no fixed delay (a fixed 9 s caught the
                # black launch frame). Corpus apps print "ORCHARD-EVENT appear" once their screen is up; apps that print
                # nothing (real-world apps) are detected by `x86sim wait app` (the framebuffer no longer shows the home
                # screen), which never recognises some screens: a full-screen blur over a colourful background waited
                # its whole timeout (481 s for Screens' materials, on CPU and GPU alike). Whichever comes first; then let
                # the frame settle (~2 s, as the reference's shots come ~2 s after the app appears on a Mac) and keep
                # the shots' spacing.
                how = self._wait_appear(phone, appeared, timeout, alive=th.is_alive)
                if how == "exited" and attempt == 1 and self._no_answer(holder.get("m")):
                    notes.append(f"x86sim launch retried after: {self._no_answer(holder.get('m'))}")
                    continue
                # The marker says the view appeared, not that its frame is drawn: with Metal on lavapipe one frame takes
                # 1.5-6 s under load, and 5 of 24 shots taken 2 s after the marker were black or half drawn
                # (canvas-light, form-light, navigation-light ~0.01 SSIM). Wait for a drawn frame that holds still.
                self._wait_frame(phone, cap=min(90.0, timeout))
                first = screenshots[0][0]
                start = time.monotonic() + 2.0 - first
                for at, path in screenshots:
                    delay = start + at - time.monotonic()
                    if delay > 0:
                        time.sleep(delay)
                    if self._screenshot(phone, path):
                        shots.append(path)
                self.x("terminate", bid, phone=phone, timeout=120)
                th.join(60)
                if th.is_alive():
                    # `x86sim launch --console` sometimes keeps running after the app is terminated (on a GPU phone in
                    # x86sim-26-gpu: the shapes screen lost its whole result to a KeyError). End it; its lines are kept.
                    done.set()
                    th.join(30)
                m = holder.get("m")
                if m is None:
                    return LaunchOutcome(False, -1, 0.0, True, False, notes + ["x86sim launch did not end after terminate"],
                                         {}, None, None, shots)
            else:
                m = monitor(argv, env=self.env, timeout=timeout, ps_match=ps, stop_when=stop_when, on_line=on_line)
                self.x("terminate", bid, phone=phone, timeout=120)
            # The first launch after a phone boots sometimes gets "x86sim launch: no answer in 50 s" (the launch service
            # not answering yet) and the app never starts: a bench stores its first launch's probes, so KotlinKit's
            # Xcode-built run (x86sim-26-kotlin-pre) scored 0 of 81 for it. Once more, and the launch says so.
            why = self._no_answer(m) if attempt == 1 else None
            if not why:
                break
            notes.append(f"x86sim launch retried after: {why}")
        events = {}
        for t, line in m.lines:
            if "ORCHARD-" in line:
                key = line.split("{", 1)[0].strip().split("ORCHARD-", 1)[1]
                events.setdefault(key, round(t, 3))
        crashed = any(s in m.stdout for s in ("Fatal error:", "terminating due to uncaught exception", "Segmentation fault"))
        lines = notes + [l for _, l in m.lines]
        return LaunchOutcome(not crashed and not m.timed_out, m.returncode, round(m.seconds, 3), m.timed_out, crashed,
                             lines, events, m.peak_rss_mb, m.cpu_seconds, shots)

    @staticmethod
    def _no_answer(m) -> str | None:
        """x86sim's "launch: no answer in N s" when the app printed nothing (it never started), else None."""
        if m is None or m.returncode == 0 or m.timed_out:
            return None
        text = "\n".join(l for _, l in m.lines)
        if "ORCHARD-" in text:
            return None
        hit = re.search(r"x86sim launch: no answer in [^\n]*", text)
        return hit.group(0)[:300] if hit else None

    # -- input and display (the fluidity benchmark) -------------------------------------------
    def prepare_input(self, device: DeviceSpec | None = None) -> dict[str, Any]:
        return {"method": "x86sim tap X Y (SimulatorHID touch, device pixels)"}

    def tap(self, x_pt: float, y_pt: float, device: DeviceSpec | None = None) -> dict[str, Any]:
        """A touch at (x, y) in points: `x86sim tap` takes device pixels and presses through SimulatorHID, as a click
        in Apple's Simulator does."""
        spec = device or self.device_spec or DeviceSpec()
        phone = self.device(spec)
        r = self.x("tap", str(round(x_pt * spec.scale)), str(round(y_pt * spec.scale)), phone=phone, timeout=60)
        return {"ok": r.ok} if r.ok else {"ok": False, "error": r.tail(5)}

    def display_fps(self, seconds: float, device: DeviceSpec | None = None) -> dict[str, Any] | None:
        """The frames the phone's display delivered over `seconds` (`x86sim fps`: x86sim's frame ring), which the app's
        display link does not see when the render server falls behind."""
        from ..bench.fluidity import parse_x86sim_fps
        from .x86sim_ring import display_metrics
        phone = self.device(device or self.device_spec or DeviceSpec())
        sampler = self.ring_sampler(device)
        t0 = time.time()
        r = self.x("fps", str(max(1, round(seconds))), phone=phone, timeout=seconds + 120)
        t1 = time.time()
        text = (r.stdout or "") + "\n" + (r.stderr or "")
        out = parse_x86sim_fps(text)
        if out is None:   # ": no frames" (the display published nothing in the window): said, not a lost run
            out = {"fps": None, "error": text.strip()[-200:]}
        if sampler is not None:
            # the same window read from the ring by the harness: intervals between published frames, p95 / p99
            frames = sampler.stop()
            ring = display_metrics(frames, t0, min(t1, t0 + seconds + 1)) if not sampler.error else {"error": sampler.error}
            out = {**(out or {}), "ring": ring}
        return out

    def ring_sampler(self, device: DeviceSpec | None = None, pixel: tuple[int, int] | None = None):
        """A started x86sim_ring.RingSampler on the phone's frame ring (None when the ring is not found), reading one
        pixel per frame at `pixel` (device pixels) if given."""
        from .x86sim_ring import RingSampler, ring_path
        phone = self.device(device or self.device_spec or DeviceSpec())
        self._app_process(phone, "x")      # resolves the device directory once
        path = ring_path(self._devdirs.get(phone), phone)
        return RingSampler(path, pixel=pixel).start() if path else None

    def _app_process(self, phone: str, app_name: str):
        """A regex for the app's process on this phone: <device dir>/data/Containers/Bundle/Application/<UUID>/<X>.app/.
        The device directory (`x86sim device path`) tells phones apart: two phones can run the same app at once, and
        their directory names are shortened (orchard-bench-iphone16pro-26 -> device-a64-orchard-bench-iphone16pr)."""
        d = self._devdirs.get(phone)
        if d is None:
            r = self.x("device", "path", phone, timeout=60)
            d = (r.stdout or "").strip().splitlines()[-1].strip() if r.ok and (r.stdout or "").strip() else ""
            # processes see the resolved path (a data root such as the iOS 26.5 one links var/ to the installed one)
            self._devdirs[phone] = d = os.path.realpath(d) if d else ""
        if not d:
            return None
        return re.compile(re.escape(d.rstrip("/")) + r"/data/Containers/Bundle/Application/[^/]+/" + re.escape(app_name) + "/")

    def _screenshot(self, phone: str, path: str, tries: int = 5) -> bool:
        """A screenshot written to the Linux filesystem first, then copied to `path`. Results often live on a Windows
        drive under WSL (/mnt/c, 9p), where writes fail with ENOMEM when the kernel cannot get a 512 KB contiguous
        buffer ("page allocation failure: order:7" in p9_tag_alloc, with five phones running): sheet-light and
        uikit-controls-light got no shot in x86sim-26-aot. The copy is retried; the capture itself is not repeated."""
        import shutil
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".png", prefix="orchard-shot-")
        os.close(fd)
        try:
            self.x("screenshot", tmp, phone=phone, timeout=120)
            if not os.path.getsize(tmp):
                return False
            for i in range(tries):
                try:
                    Path(path).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(tmp, path)
                    return True
                except OSError:
                    time.sleep(1 + i)
            return False
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    def _wait_frame(self, phone: str, cap: float = 90.0, *, interval: float = 0.7, scale: float = 3) -> str:
        """A drawn frame that holds still on this phone (common.wait_drawn_frame), or `cap` seconds."""
        from .common import wait_drawn_frame
        return wait_drawn_frame(lambda path: self.x("screenshot", path, phone=phone, timeout=60), cap,
                                interval=interval, scale=scale)

    def _wait_appear(self, phone: str, appeared: threading.Event, timeout: float, alive=None) -> str:
        """Until the app prints its appear marker or `x86sim wait app` sees an app page, whichever is first; or until
        `alive()` turns false (the launch command ended before either: "exited")."""
        import subprocess
        argv = self.cmd + ["--phone", phone, "wait", "app", str(int(timeout))]
        done = threading.Event()
        w = subprocess.Popen(argv, env={**os.environ, **self.env}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        threading.Thread(target=lambda: (w.wait(), done.set()), daemon=True).start()
        deadline = time.monotonic() + timeout + 30
        how = "timeout"
        while time.monotonic() < deadline:
            if appeared.wait(0.2):
                how = "marker"
                break
            if done.is_set():
                how = "framebuffer"
                break
            if alive is not None and not alive():
                how = "marker" if appeared.is_set() else "exited"
                break
        if w.poll() is None:
            try:
                os.killpg(w.pid, 9)
            except OSError:
                w.kill()
            w.wait()
        return how

    # -- tests ------------------------------------------------------------------------------
    def test(self, workdir: Path, project: str, scheme: str, device: DeviceSpec | None = None,
             timeout: float = 3600) -> TestOutcome:
        """`xcodebuild test`, the x86sim way: `build-for-testing` on Linux (Apple's iOS SDK and Swift Build, as build()),
        then `x86sim test` runs the .xctestrun's bundles on the phone, as `xcodebuild test-without-building` does on
        a Mac: XCTest and Swift Testing hosted in the app, and XCUITest through the UI test runner the build made.
        XCTest's frameworks come from the user's Xcode.xip (the Darwin SDK). Outcomes come from x86sim's results.json,
        keyed and worded as parse_test_cases() reads xcodebuild's log, so that compare.py sets them against Xcode's."""
        try:
            bundle = self.sdk_bundle()
            swift = self._swift_settings()
        except SdkError as e:
            return TestOutcome(False, 0.0, 2, {}, str(e))
        if not self._sdk_ready():
            msg = ("x86sim test runs build the tests with Apple's iOS SDK from the user's Xcode.xip "
                   "(x86sim dev setup sdk --xip Xcode.xip), which is not set up")
            return TestOutcome(False, 0.0, 2, {}, msg)
        workdir = Path(workdir)
        kind = "-workspace" if project.endswith(".xcworkspace") else "-project"
        dd = workdir / "build" / "DerivedData"   # build()'s: the app built for the launches is not compiled again
        argv = self.cmd + ["tool", "xcodebuild", kind, project, "-scheme", scheme,
                           "-destination", "generic/platform=iOS Simulator", "-derivedDataPath", str(dd)] + swift + ["build-for-testing"]
        b = run(argv, cwd=workdir, env={**self._build_env(), **self._kotlin_env(workdir, project)}, timeout=timeout)
        runs = sorted((dd / "Build" / "Products").glob("*.xctestrun"), key=lambda p: p.stat().st_mtime)
        if not b.ok or not runs:
            why = "" if not b.ok else "\nx86sim: build-for-testing wrote no .xctestrun"
            return TestOutcome(False, round(b.seconds, 2), b.returncode if not b.ok else 2, {}, b.tail(80) + why)
        phone = self.device(device or self.device_spec or DeviceSpec())
        out = workdir / "build" / f"x86sim-test-{time.strftime('%Y%m%d-%H%M%S')}"
        targs = ["test", "--xctestrun", str(runs[-1]), "--out", str(out)]
        platforms = self._xctest_platforms(bundle)
        if platforms:
            targs += ["--platform", platforms]
        t = self.x(*targs, phone=phone, timeout=max(300.0, timeout - b.seconds))
        try:
            cases = self._results_cases(json.loads((out / "results.json").read_text()))
        except (OSError, ValueError):
            # x86sim stopped before writing its results (a timeout, a crash): the XCTest lines it printed, if any.
            from .common import parse_test_cases
            cases = parse_test_cases(t.stdout + "\n" + t.stderr)
        return TestOutcome(t.ok, round(b.seconds + t.seconds, 2), t.returncode, cases, t.tail(80))

    @staticmethod
    def _xctest_platforms(sdk_bundle: Path | None = None) -> str | None:
        """The folder holding Xcode's iPhoneSimulator.platform (XCTest, XCUIAutomation, Testing, libXCTestBundleInject)
        for `x86sim test --platform`: the Darwin SDK that `x86sim dev setup sdk --xip` makes from the user's Xcode.xip.
        x86sim 0.11.0's test looks only under ~/.config/swiftpm/swift-sdks, but SwiftPM (and so the setup) registers the
        bundle under ~/.swiftpm/swift-sdks; without --platform the run stops at "no XCTest frameworks for iPhoneSimulator".
        A bundle chosen by ORCHARD_X86SIM_SDK gives its own (the XCTest the tests were built against).
        None when X86SIM_XCTEST_PLATFORMS is set (x86sim reads it itself) or no copy is found."""
        if os.environ.get("X86SIM_XCTEST_PLATFORMS"):
            return None
        if sdk_bundle is not None:
            plat = Path(sdk_bundle) / "Developer/Platforms"
            return str(plat) if (plat / "iPhoneSimulator.platform/Developer/Library/Frameworks/XCTest.framework").is_dir() else None
        home = Path.home()
        config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
        bundle = Path("swift-sdks/darwin.artifactbundle/Developer/Platforms")
        for root in (config / "swiftpm" / bundle, home / ".swiftpm" / bundle):
            if (root / "iPhoneSimulator.platform/Developer/Library/Frameworks/XCTest.framework").is_dir():
                return str(root)
        return None

    @staticmethod
    def _results_cases(results: dict[str, Any]) -> dict[str, str]:
        """Per-test outcomes from `x86sim test`'s results.json, under the keys parse_test_cases() gives xcodebuild's log:
        XCTest "<Class>/<test>", Swift Testing "swift-testing/<function>" (a parameterised test once). An expected
        failure (XCTExpectFailure, withKnownIssue) is "passed", as XCTest and xcodebuild report it ("Test Case ...
        passed"); x86sim's other words (passed, failed, skipped) are xcodebuild's."""
        cases: dict[str, str] = {}
        for target in results.get("targets") or []:
            for t in target.get("tests") or []:
                name = str(t.get("name") or "")
                res = str(t.get("result") or "unknown")
                if res == "expected_failure":
                    res = "passed"
                if t.get("swift_testing") or name.endswith(")"):
                    key = f"swift-testing/{name.split('(')[0]}"
                    if cases.get(key) == "failed":
                        continue
                else:
                    key = f"{str(t.get('class') or target.get('name') or '').split('.')[-1]}/{name}"
                cases[key] = res
        return cases

    def toolchain_env(self) -> dict[str, str]:
        return {}

    def info(self) -> str:
        return json.dumps(self.describe())
