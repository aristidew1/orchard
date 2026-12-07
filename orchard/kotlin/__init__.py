"""Kotlin/Native for Apple's iOS-simulator targets on Linux: Kotlin Multiplatform frameworks built the way a Mac does.

JetBrains' Kotlin/Native refuses Apple targets' final binaries on a Linux host: its HostManager gives Linux no Apple
target, and it finds the SDK and the linker through Xcode (`/usr/bin/xcrun`). Everything else it needs is host
independent. `ios kotlin install VERSION` builds a Kotlin/Native distribution for Linux that links iOS frameworks:

- JetBrains' Linux distribution (the compiler, its LLVM 21 for the host);
- the target content of JetBrains' **macOS** distribution, which a Mac's Gradle build uses as is: the iOS runtime
  bitcode (konan/targets/ios_*), the iOS platform libraries (klib/platform/ios_*: the Linux distribution has their
  metadata only, without the bitcode a final link needs) and their prebuilt compiler caches (klib/cache/ios_*), plus
  the stdlib klib. On a Mac these come prebuilt in the distribution too (made by JetBrains from Xcode 26.4's SDK, per
  konan.properties); they are not regenerated from the local SDK;
- two classes of the compiler recompiled from the release's own source: HostManager with the iOS targets in the
  Linux row, and Xcode.defaultCurrent() trying OrchardXcode.kt first, which reads konan/orchard-xcode.properties;
- konan.properties: the Linux rows a Mac has for those targets (toolchain names, cacheable targets);
- orchard-xcode.properties: Apple's SDKs from the Darwin SDK bundle that `x86sim dev setup sdk --xip Xcode.xip`
  unpacked from the user's Xcode.xip, and a toolchain directory laid out like XcodeDefault.xctoolchain/usr whose ld,
  libtool and dsymutil are LLVM's Mach-O tools (the ones x86sim's xcodebuild links apps with) and whose lib/clang is
  Apple's compiler-rt from that SDK.

The Kotlin Gradle plugin checks the host with its own HostManager. A Java agent (OrchardKotlinAgent.java) swaps the
same patched class in when the Gradle daemon loads it, so KGP's own link and embedAndSign tasks run unchanged, with the
arguments, caches and framework layout they have on a Mac. `ios kotlin env` gives the environment for that
(JAVA_TOOL_OPTIONS, JAVA_HOME); `ios kotlin framework PROJECT` runs a framework link task with it; the x86sim backend
sets it for an Xcode project whose script phase runs Gradle (embedAndSignAppleFrameworkForXcode).

Nothing from Apple is downloaded, stored in the repository or redistributed: the SDK stays where the user's own setup
put it. JetBrains' distributions come from Maven Central, Kotlin's sources from GitHub.
"""

from __future__ import annotations

import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Iterable

HERE = Path(__file__).resolve().parent
INIT_SCRIPT = HERE / "orchard-kotlin.init.gradle"   # dynamic frameworks: see the script
MAVEN = "https://repo1.maven.org/maven2/org/jetbrains/kotlin/kotlin-native-prebuilt"
KOTLIN_RAW = "https://raw.githubusercontent.com/JetBrains/kotlin"
TARGET_SRC = "native/utils/src/org/jetbrains/kotlin/konan/target"
IOS_TARGETS = ("ios_simulator_arm64", "ios_arm64", "ios_x64")
GRADLE_TARGETS = {"iosSimulatorArm64": "ios_simulator_arm64", "iosArm64": "ios_arm64", "iosX64": "ios_x64"}
HOST_PATCH = ("LINUX_X64 to commonTargets,",
              "LINUX_X64 to commonTargets + setOf(IOS_ARM64, IOS_X64, IOS_SIMULATOR_ARM64), // orchard: iOS on a Linux host")
XCODE_PATCH = ("fun defaultCurrent(): Xcode = CurrentXcode()",
               "fun defaultCurrent(): Xcode = OrchardLinuxXcode.find() ?: CurrentXcode() // orchard: Linux host")
AGENT_VERSION = "1"
# Binary options a Linux-hosted compiler needs where a Mac's uses its default. enableDebugTransparentStepping (on by
# default for Apple targets) marks bridge functions with a DWARF attribute only Apple's LLVM fork has: JetBrains' Linux
# build of the compiler asserts on it (DebugInfoC.cpp, DICreateFunctionShared). It changes debug information only.
LINUX_BINARY_OPTIONS = {"enableDebugTransparentStepping": "false"}
# What a macOS distribution contributes, relative to its root (the Linux one has none of it, or metadata only).
MAC_OVERLAY = tuple([f"konan/targets/{t}" for t in IOS_TARGETS] + [f"klib/platform/{t}" for t in IOS_TARGETS]
                    + [f"klib/cache/{t}-{k}STATIC-system" for t in ("ios_simulator_arm64", "ios_arm64") for k in ("g", "opt")]
                    + ["klib/common/stdlib"])


def home() -> Path:
    return Path(os.environ.get("ORCHARD_KOTLIN_HOME")
                or Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "orchard" / "kotlin")


def say(msg: str) -> None:
    print(f"ios kotlin: {msg}", file=sys.stderr, flush=True)


class KotlinError(RuntimeError):
    pass


# -- pure helpers (unit-tested) ----------------------------------------------------------------------------------------
def patch_source(text: str, patch: tuple[str, str], what: str) -> str:
    """Apply one exact replacement to a Kotlin source file, or say which release changed it."""
    old, new = patch
    if new in text:
        return text
    if text.count(old) != 1:
        raise KotlinError(f"{what}: the line orchard changes is not there once ({old!r}); "
                          "this Kotlin release needs an update of orchard/kotlin")
    return text.replace(old, new)


def _props_values(text: str) -> dict[str, str]:
    """konan.properties as key -> value (continuation lines joined), later definitions winning, like
    java.util.Properties."""
    values: dict[str, str] = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        while line.endswith("\\") and i < len(lines):
            line = line[:-1] + " " + lines[i].strip()
            i += 1
        if line.endswith("\\"):
            line = line[:-1]
        m = re.match(r"([^=:\s]+)\s*[=:]?\s*(.*)$", line)
        if m:
            values[m.group(1)] = " ".join(m.group(2).split())
    return values


def konan_properties_overlay(text: str) -> str:
    """The rows a Linux host needs for the iOS targets, copied from the macOS-arm64 host's rows of the same file:
    target toolchain and additional-tools names (unused with a local Xcode, but read), and the cacheable targets, so
    that debug builds use the compiler caches exactly as on a Mac."""
    v = _props_values(text)
    out = ["", "# orchard (ios kotlin install): Apple's iOS targets on a Linux host, as on an Apple-silicon Mac.",
           "# The toolchain and SDK come from konan/orchard-xcode.properties (the Xcode Kotlin/Native would ask xcrun for)."]
    for t in IOS_TARGETS:
        tc = v.get(f"targetToolchain.macos_arm64-{t}")
        if not tc:
            raise KotlinError(f"konan.properties has no targetToolchain.macos_arm64-{t}")
        out.append(f"targetToolchain.linux_x64-{t} = {tc}")
    tools = v.get("additionalToolsDir.macos_arm64")
    if not tools:
        raise KotlinError("konan.properties has no additionalToolsDir.macos_arm64")
    out.append(f"additionalToolsDir.linux_x64 = {tools}")
    mac = v.get("cacheableTargets.macos_arm64", "").split()
    linux = v.get("cacheableTargets.linux_x64", "").split()
    cacheable = linux + [t for t in mac if t in IOS_TARGETS and t not in linux]
    out.append("cacheableTargets.linux_x64 = " + " ".join(cacheable))
    # The compiler builds the caches of a project's libraries in compilations of their own, which do not inherit the
    # link's binary options: they take the Linux-host ones from additionalCacheFlags.<target>.
    flags = [f"-Xbinary={k}={val}" for k, val in LINUX_BINARY_OPTIONS.items()]
    for t in IOS_TARGETS:
        out.append(f"additionalCacheFlags.{t} = " + " ".join(v.get(f"additionalCacheFlags.{t}", "").split() + flags))
    return "\n".join(out) + "\n"


OVERLAY_MARK = "\n# orchard (ios kotlin install): Apple's iOS targets"


def apply_konan_properties(props: Path) -> bool:
    """Append (or refresh) the Linux rows of konan_properties_overlay() at the end of konan.properties."""
    text = props.read_text(encoding="utf-8")
    base = text.split(OVERLAY_MARK, 1)[0].rstrip("\n") + "\n"
    new = base + konan_properties_overlay(base)
    if new != text:
        props.write_text(new, encoding="utf-8")
        return True
    return False


def project_kotlin_version(directory: Path) -> str | None:
    """The Kotlin Gradle plugin version a project uses: its build scripts' plugin declaration, its version catalog or
    gradle.properties, in the directory, then its parents (a core/ project inside an app checkout)."""
    pats = [
        (r"\.(gradle\.kts|gradle)$", r"""kotlin\(\s*"multiplatform"\s*\)\s*version\s*"([^"]+)\""""),
        (r"\.(gradle\.kts|gradle)$", r"""org\.jetbrains\.kotlin\.multiplatform["')\s]+version\s*["(]*\s*"([^"]+)\""""),
        (r"libs\.versions\.toml$", r"""(?m)^\s*kotlin\s*=\s*"([^"]+)\""""),
        (r"gradle\.properties$", r"""(?m)^\s*kotlin[._]?[vV]ersion\s*=\s*(\S+)"""),
    ]
    d = Path(directory).resolve()
    for level in [d, *list(d.parents)[:2]]:
        files = [*level.glob("*.gradle.kts"), *level.glob("*.gradle"), *level.glob("gradle/*.toml"),
                 level / "gradle.properties"]
        for name_re, pat in pats:
            for f in files:
                if not f.is_file() or not re.search(name_re, f.name):
                    continue
                m = re.search(pat, f.read_text(encoding="utf-8", errors="replace"))
                if m:
                    return m.group(1)
    return None


def framework_task(target: str, configuration: str = "Debug", prefix: str = "") -> tuple[str, str]:
    """KGP's link task for a framework binary and its output directory under build/bin/<target>/."""
    cfg = configuration[:1].upper() + configuration[1:].lower()
    tgt = target[:1].upper() + target[1:]
    pre = prefix[:1].upper() + prefix[1:]
    out = (prefix[:1].lower() + prefix[1:] + cfg) if prefix else cfg.lower()
    return f"link{pre}{cfg}Framework{tgt}", f"{out}Framework"


def has_kotlin_script_phase(pbxproj_text: str) -> bool:
    """An Xcode project whose script phase builds a Kotlin framework with Gradle, as KMP projects do."""
    return bool(re.search(r"embedAndSign\w*AppleFrameworkForXcode|gradlew[^\n]*(link\w*Framework|assemble\w*XCFramework)",
                          pbxproj_text))


# -- the Darwin SDK and the toolchain ----------------------------------------------------------------------------------
def darwin_bundle() -> Path | None:
    """The Darwin SDK bundle `x86sim dev setup sdk --xip Xcode.xip` made from the user's Xcode.xip."""
    env = os.environ.get("ORCHARD_DARWIN_SDK_BUNDLE")
    home_dir = Path.home()
    cands = [Path(env)] if env else []
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home_dir / ".config")
    cands += [home_dir / ".swiftpm/swift-sdks/darwin.artifactbundle", config / "swiftpm/swift-sdks/darwin.artifactbundle"]
    for c in cands:
        if (c / "Developer/Platforms/iPhoneSimulator.platform").is_dir():
            return c
    return None


def sdk_layout(bundle: Path) -> dict[str, str]:
    """What Kotlin/Native's Xcode interface returns, from the bundle: one SDK per platform, the Xcode version."""
    platforms = {"macosxSdk": "MacOSX", "iphoneosSdk": "iPhoneOS", "iphonesimulatorSdk": "iPhoneSimulator",
                 "appletvosSdk": "AppleTVOS", "appletvsimulatorSdk": "AppleTVSimulator", "watchosSdk": "WatchOS",
                 "watchsimulatorSdk": "WatchSimulator"}
    out: dict[str, str] = {}
    for key, name in platforms.items():
        sdks = bundle / "Developer/Platforms" / f"{name}.platform/Developer/SDKs"
        plain = sdks / f"{name}.sdk"
        versioned = (sorted(sdks.glob(f"{name}[0-9]*.sdk"), key=lambda q: [int(x) for x in re.findall(r"\d+", q.name)])
                     if sdks.is_dir() else [])
        pick = versioned[-1] if versioned else plain
        out[key] = str(pick) if pick.exists() else ""
    version = ""
    vp = bundle / "version.plist"
    if vp.is_file():
        try:
            version = plistlib.loads(vp.read_bytes()).get("CFBundleShortVersionString", "")
        except Exception:  # noqa: BLE001 - a bundle without a readable version gets the SDK's
            version = ""
    if not version and out["iphonesimulatorSdk"]:
        m = re.search(r"(\d+\.\d+)", Path(out["iphonesimulatorSdk"]).name)
        version = m.group(1) if m else ""
    out["version"] = version
    return out


def _which_tool(names: Iterable[str], dirs: Iterable[Path | str] = ()) -> str | None:
    for d in list(dirs) + os.environ.get("PATH", "").split(os.pathsep):
        if not d:
            continue
        for n in names:
            p = Path(d) / n
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
    return None


def toolchain_tools(bundle: Path) -> dict[str, str]:
    """Apple's tool names -> the LLVM programs that do the same job for Mach-O. The Darwin SDK's toolset first: those
    are the linker and librarian x86sim's xcodebuild links the app with (its ld64.lld trampoline is skipped: it
    rewrites the SDK version of -platform_version, which Kotlin/Native sets from konan.properties as on a Mac)."""
    toolset = bundle / "toolset/bin"
    llvm = ["/usr/lib/llvm-22/bin", "/usr/lib/llvm-21/bin"]
    found = {
        "ld": _which_tool(["ld64.lld"], [toolset / "orig", *llvm]),
        "libtool": _which_tool(["llvm-lib", "llvm-libtool-darwin"], [toolset]) if (toolset / "llvm-lib").exists()
        else _which_tool(["llvm-libtool-darwin"], llvm),
        "dsymutil": _which_tool(["dsymutil", "llvm-dsymutil"], [toolset, *llvm]),
        "lipo": _which_tool(["lipo", "llvm-lipo"], [toolset, *llvm]),
        "strip": _which_tool(["llvm-strip"], llvm),
        "nm": _which_tool(["llvm-nm"], llvm),
        "otool": _which_tool(["llvm-otool"], llvm),
        "ar": _which_tool(["llvm-ar"], llvm),
    }
    missing = [k for k in ("ld", "libtool") if not found[k]]
    if missing:
        raise KotlinError(f"no {', '.join(missing)} for Mach-O (ld64.lld / llvm-libtool-darwin: LLVM 21 or newer)")
    return {k: v for k, v in found.items() if v}


# Apple's linker (ld-prime) emits chained fixups and __TEXT,__init_offsets by default for images whose deployment target
# has dyld support for them (iOS / tvOS 15, macOS 12, watchOS 8); ld64.lld has both behind flags. Measured on
# KotlinKit's dynamic framework (Xcode 26.6: LC_DYLD_CHAINED_FIXUPS, __init_offsets; lld without the flags:
# LC_DYLD_INFO_ONLY, __stub_helper, __mod_init_func, a dyld_stub_binder import).
LD_WRAPPER = r'''#!/bin/sh
# orchard: ld for Kotlin/Native on Linux: LLVM's ld64.lld, with Apple ld's default fixup format.
lld="@LLD@"
fixups=yes want= platform= minos=
for a in "$@"; do
  if [ "$want" = platform ]; then platform=$a; want=min; continue; fi
  if [ "$want" = min ]; then minos=$a; want=; continue; fi
  [ "$a" = -platform_version ] && want=platform
  case "$a" in -fixup_chains|-no_fixup_chains|-r|-static|-preload|-dylinker) fixups=no ;; esac
done
major=${minos%%.*}
case "$major" in ''|*[!0-9]*) major=0 ;; esac
case "$platform" in
  ios|ios-simulator|tvos|tvos-simulator) [ "$major" -ge 15 ] || fixups=no ;;
  macos|mac-catalyst) [ "$major" -ge 12 ] || fixups=no ;;
  watchos|watchos-simulator) [ "$major" -ge 8 ] || fixups=no ;;
  *) fixups=no ;;
esac
if [ "$fixups" = yes ]; then exec "$lld" -fixup_chains -init_offsets "$@"; fi
exec "$lld" "$@"
'''


def write_toolchain(bundle: Path, dest: Path) -> Path:
    """dest/usr laid out like XcodeDefault.xctoolchain/usr: bin/<apple name> wrappers and lib/clang (Apple's compiler-rt
    from the bundle, which Kotlin/Native links into dynamic frameworks as a Mac does)."""
    usr = dest / "usr"
    (usr / "bin").mkdir(parents=True, exist_ok=True)
    for name, tool in toolchain_tools(bundle).items():
        f = usr / "bin" / name
        body = LD_WRAPPER.replace("@LLD@", tool) if name == "ld" else \
            f'#!/bin/sh\n# orchard: {name} for Kotlin/Native on Linux\nexec "{tool}" "$@"\n'
        if not f.exists() or f.read_text() != body:
            f.write_text(body)
            f.chmod(0o755)
    clang = bundle / "Developer/Toolchains/XcodeDefault.xctoolchain/usr/lib/clang"
    (usr / "lib").mkdir(exist_ok=True)
    link = usr / "lib" / "clang"
    if link.is_symlink() or link.exists():
        if link.is_symlink() and Path(os.readlink(link)) == clang:
            return usr
        link.unlink() if link.is_symlink() else shutil.rmtree(link)
    if clang.is_dir():
        link.symlink_to(clang)
    return usr


def write_xcode_properties(dist: Path, bundle: Path | None = None) -> Path:
    """konan/orchard-xcode.properties: the Xcode Kotlin/Native would get from xcrun on a Mac (OrchardXcode.kt)."""
    bundle = bundle or darwin_bundle()
    if not bundle:
        raise KotlinError("Apple's iOS SDK is not set up: x86sim dev setup sdk --xip Xcode.xip (the user's own Xcode.xip)")
    usr = write_toolchain(bundle, home() / "toolchain")
    layout = sdk_layout(bundle)
    lines = ["# orchard (ios kotlin install): the Xcode parts Kotlin/Native uses, from the Darwin SDK bundle",
             f"# {bundle}",
             f"toolchain={usr}", f"additionalTools={usr}"] + [f"{k}={v}" for k, v in layout.items()]
    f = dist / "konan" / "orchard-xcode.properties"
    text = "\n".join(lines) + "\n"
    if not f.exists() or f.read_text() != text:
        f.write_text(text)
    return f


# -- downloads ---------------------------------------------------------------------------------------------------------
def _download(url: str, dest: Path) -> Path:
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    say(f"downloading {url}")
    tmp = dest.with_name(dest.name + ".part")
    try:
        with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    except Exception as e:  # noqa: BLE001 - every network error ends the same way
        tmp.unlink(missing_ok=True)
        raise KotlinError(f"could not download {url}: {e}") from e
    os.replace(tmp, dest)
    return dest


def _sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _distribution_tarball(version: str, host: str) -> Path:
    """kotlin-native-prebuilt-VERSION-HOST.tar.gz: Gradle's cached copy if it has one, else Maven Central's, checked
    against Maven's SHA-1."""
    name = f"kotlin-native-prebuilt-{version}-{host}.tar.gz"
    gradle_cache = Path(os.environ.get("GRADLE_USER_HOME") or Path.home() / ".gradle") / "caches/modules-2/files-2.1"
    cached = sorted(gradle_cache.glob(f"org.jetbrains.kotlin/kotlin-native-prebuilt/{version}/*/{name}"))
    dest = cached[0] if cached else _download(f"{MAVEN}/{version}/{name}", home() / "downloads" / name)
    want_file = home() / "downloads" / (name + ".sha1")
    try:
        _download(f"{MAVEN}/{version}/{name}.sha1", want_file)
        want = want_file.read_text().split()[0].strip()
        if _sha1(dest) != want:
            raise KotlinError(f"{dest}: SHA-1 differs from Maven Central's ({want}); delete it and retry")
    except KotlinError as e:
        if "SHA-1 differs" in str(e):
            raise
        say(f"could not check {name} against Maven's SHA-1 ({e}); using it unchecked")
    return dest


# -- install -----------------------------------------------------------------------------------------------------------
def version_dir(version: str) -> Path:
    return home() / version


def dist_dir(version: str) -> Path:
    return version_dir(version) / f"kotlin-native-prebuilt-linux-x86_64-{version}"


def agent_jar() -> Path:
    return home() / "agent" / f"orchard-kotlin-agent-{AGENT_VERSION}.jar"


def _java_tool(name: str) -> str:
    jh = os.environ.get("JAVA_HOME")
    if jh and (Path(jh) / "bin" / name).exists():
        return str(Path(jh) / "bin" / name)
    p = shutil.which(name)
    if not p:
        raise KotlinError(f"{name} not found: a JDK 17 or newer is needed (JAVA_HOME or PATH)")
    return p


def jdk_home() -> str | None:
    """A JDK home for Gradle (JAVA_HOME if set, else the JDK of `java` on PATH)."""
    jh = os.environ.get("JAVA_HOME")
    if jh and (Path(jh) / "bin/java").exists():
        return jh
    j = shutil.which("java")
    if not j:
        return None
    return str(Path(os.path.realpath(j)).parent.parent)


def _run(argv: list[str], **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(argv, **kw)
    if r.returncode:
        raise KotlinError(f"command failed ({r.returncode}): {' '.join(map(str, argv[:8]))} ...")
    return r


def _extract(tgz: Path, dest: Path, members: tuple[str, ...] | None = None) -> Path:
    """Extract a distribution tarball (all of it, or only the given subtrees) into dest; returns its root directory."""
    with tarfile.open(tgz) as t:
        root = None
        for m in t:
            parts = m.name.split("/")
            root = root or parts[0]
            rel = "/".join(parts[1:])
            if members is not None and not any(rel == p or rel.startswith(p + "/") for p in members):
                continue
            t.extract(m, dest, filter="tar")
    if not root:
        raise KotlinError(f"{tgz}: empty archive")
    return dest / root


def _compile_patched(version: str, dist: Path, work: Path) -> Path:
    """HostManager.kt and Xcode.kt from the release's own source, patched, plus OrchardXcode.kt, compiled by the
    release's own compiler against its own jar. Returns the class output directory."""
    src = work / "src"
    src.mkdir(parents=True, exist_ok=True)
    for name, patch in (("HostManager.kt", HOST_PATCH), ("Xcode.kt", XCODE_PATCH)):
        f = src / name
        _download(f"{KOTLIN_RAW}/v{version}/{TARGET_SRC}/{name}", f)
        f.write_text(patch_source(f.read_text(encoding="utf-8"), patch, f"Kotlin {version} {name}"), encoding="utf-8")
    shutil.copy(HERE / "OrchardXcode.kt", src / "OrchardXcode.kt")
    jar = dist / "konan/lib/kotlin-native-compiler-embeddable.jar"
    classes = work / "classes"
    shutil.rmtree(classes, ignore_errors=True)
    say(f"compiling HostManager and Xcode of Kotlin {version} for a Linux host")
    # The same class shapes as JetBrains' build (Java 8 bytecode, lambdas as classes, interface default methods without
    # DefaultImpls): the Gradle plugin's own copy of HostManager is replaced class for class by the agent, so no class
    # may appear or disappear (checked by _agent_classes).
    _run([_java_tool("java"), "-cp", str(jar), "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-no-stdlib", "-no-reflect",
          "-nowarn", "-cp", str(jar), f"-Xfriend-paths={jar}", "-jvm-target", "1.8", "-Xlambdas=class", "-Xsam-conversions=class", "-jvm-default=no-compatibility",
          "-d", str(classes), *map(str, sorted(src.glob("*.kt")))], stdout=subprocess.DEVNULL)
    return classes


def _update_jar(jar: Path, classes: Path) -> list[str]:
    """Rewrite the jar with the compiled classes replacing (or adding to) its entries; returns the entries written."""
    new = {str(p.relative_to(classes)).replace(os.sep, "/"): p for p in classes.rglob("*.class")}
    tmp = jar.with_name(jar.name + ".orchard")
    with zipfile.ZipFile(jar) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename in new:
                continue
            zout.writestr(item, zin.read(item.filename))
        for name, p in sorted(new.items()):
            zi = zipfile.ZipInfo(name, date_time=(1980, 2, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(zi, p.read_bytes())
    os.replace(tmp, jar)
    return sorted(new)


def _agent_classes(version: str, classes: Path, original_jar_entries: set[str]) -> Path:
    """The patched HostManager classes for the agent: exactly the set the original jar has (checked)."""
    dest = home() / "agent-classes" / version
    shutil.rmtree(dest, ignore_errors=True)
    rel = "org/jetbrains/kotlin/konan/target"
    made = sorted(p.name for p in (classes / rel).glob("HostManager*.class"))
    orig = sorted(Path(e).name for e in original_jar_entries if e.startswith(f"{rel}/HostManager"))
    if made != orig:
        raise KotlinError(f"the recompiled HostManager classes differ from the release's ({made} vs {orig})")
    (dest / rel).mkdir(parents=True)
    for n in made:
        shutil.copy(classes / rel / n, dest / rel / n)
    return home() / "agent-classes"


def build_agent() -> Path:
    jar = agent_jar()
    if jar.exists():
        return jar
    work = Path(tempfile.mkdtemp(prefix="orchard-kotlin-agent-"))
    try:
        _run([_java_tool("javac"), "--release", "8", "-nowarn", "-d", str(work / "classes"),
              str(HERE / "OrchardKotlinAgent.java")], stderr=subprocess.DEVNULL)
        (work / "MANIFEST.MF").write_text("Manifest-Version: 1.0\nPremain-Class: dev.orchard.kotlin.OrchardKotlinAgent\n"
                                          "Can-Redefine-Classes: false\n")
        jar.parent.mkdir(parents=True, exist_ok=True)
        _run([_java_tool("jar"), "cfm", str(jar), str(work / "MANIFEST.MF"), "-C", str(work / "classes"), "."])
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return jar


def installed(version: str) -> bool:
    return (version_dir(version) / ".ready").is_file()


def install(version: str, force: bool = False) -> Path:
    """Kotlin/Native VERSION able to link iOS frameworks on Linux, in ORCHARD_KOTLIN_HOME/VERSION; returns the
    distribution directory (Gradle's kotlin.native.home)."""
    vdir = version_dir(version)
    dist = dist_dir(version)
    if installed(version) and not force:
        apply_konan_properties(dist / "konan/konan.properties")
        write_xcode_properties(dist)
        build_agent()
        return dist
    started = time.monotonic()
    bundle = darwin_bundle()
    if not bundle:
        raise KotlinError("Apple's iOS SDK is not set up: x86sim dev setup sdk --xip Xcode.xip (the user's own Xcode.xip)")
    work = vdir.with_name(version + ".partial")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    linux_tgz = _distribution_tarball(version, "linux-x86_64")
    mac_tgz = _distribution_tarball(version, "macos-aarch64")
    say(f"unpacking {linux_tgz.name}")
    root = _extract(linux_tgz, work)
    say(f"unpacking the iOS targets of {mac_tgz.name}")
    mac = _extract(mac_tgz, work / "mac", MAC_OVERLAY)
    overlay = []
    for rel in MAC_OVERLAY:
        s = mac / rel
        if not s.exists():
            if rel.startswith("klib/cache/"):
                continue   # older releases ship no prebuilt caches
            raise KotlinError(f"Kotlin/Native {version} (macOS) has no {rel}")
        d = root / rel
        shutil.rmtree(d, ignore_errors=True)
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(s), str(d))
        overlay.append(rel)
    shutil.rmtree(work / "mac")
    jar = root / "konan/lib/kotlin-native-compiler-embeddable.jar"
    with zipfile.ZipFile(jar) as z:
        original = set(z.namelist())
    classes = _compile_patched(version, root, work / "patch")
    _agent_classes(version, classes, original)
    replaced = _update_jar(jar, classes)
    apply_konan_properties(root / "konan/konan.properties")
    shutil.rmtree(work / "patch")
    final_root = work / dist.name
    if root != final_root:
        root.rename(final_root)
    write_xcode_properties(final_root, bundle)
    build_agent()
    manifest = {"version": version, "installed": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "linux_distribution": {"file": linux_tgz.name, "sha1": _sha1(linux_tgz)},
                "macos_distribution": {"file": mac_tgz.name, "sha1": _sha1(mac_tgz), "overlay": overlay},
                "patched_classes": replaced, "patches": {"HostManager.kt": HOST_PATCH[1], "Xcode.kt": XCODE_PATCH[1]},
                "seconds": round(time.monotonic() - started, 1)}
    (work / ".ready").write_text(json.dumps(manifest, indent=2) + "\n")
    shutil.rmtree(vdir, ignore_errors=True)
    work.rename(vdir)
    say(f"Kotlin/Native {version} for iOS targets on Linux is ready: {dist} ({manifest['seconds']} s)")
    return dist


# -- running it --------------------------------------------------------------------------------------------------------
def gradle_env(version: str, base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment that makes `./gradlew` build iOS frameworks on Linux with KGP's own tasks:
    - JAVA_TOOL_OPTIONS (read by every JVM: the Gradle client, its daemon, the compiler's processes):
      - the agent, which gives KGP's HostManager the iOS targets;
      - kotlin.native.home, this distribution, and LINUX_BINARY_OPTIONS, as Gradle project properties;
      - a Gradle daemon registry of orchard's own (org.gradle.daemon.registry.base), so that orchard's builds never run
        in a daemon started without the agent, and no other build on the machine runs in one started with it;
    - JAVA_HOME, which KMP projects' Xcode script phases need (they look for a JDK with macOS's /usr/libexec/java_home)."""
    base = dict(os.environ if base is None else base)
    dist = install(version)
    registry = home() / "gradle-daemons"
    registry.mkdir(parents=True, exist_ok=True)
    # orchard.kotlin (a project property) lets a build that declares its iOS targets only on a Mac
    # (`if (os.name.startsWith("Mac"))`) declare them under orchard too.
    opts = [f"-javaagent:{agent_jar()}={home() / 'agent-classes'}", f"-Dorg.gradle.daemon.registry.base={registry}",
            f"-Dorg.gradle.project.kotlin.native.home={dist}", f"-Dorg.gradle.project.orchard.kotlin={version}"]
    opts += [f"-Dorg.gradle.project.kotlin.native.binary.{k}={v}" for k, v in LINUX_BINARY_OPTIONS.items()]
    prev = base.get("JAVA_TOOL_OPTIONS", "")
    prev = " ".join(o for o in prev.split() if "orchard-kotlin-agent" not in o and "kotlin.native." not in o
                    and not o.startswith(("-Dorg.gradle.daemon.registry.base=", "-Dorg.gradle.project.orchard.kotlin=")))
    env = {"JAVA_TOOL_OPTIONS": " ".join(([prev] if prev else []) + opts),
           "ORCHARD_KOTLIN_VERSION": version}
    jh = jdk_home()
    if jh and not base.get("JAVA_HOME"):
        env["JAVA_HOME"] = jh
    return env


def xcode_build_env(workdir: Path, project: str | None = None) -> dict[str, str]:
    """For a Linux build of an Xcode project (x86sim's xcodebuild): the Gradle environment when one of its script phases
    builds a Kotlin framework, else nothing. The Kotlin version is the project's (ORCHARD_KOTLIN_VERSION overrides)."""
    if os.environ.get("ORCHARD_KOTLIN") == "0":
        return {}
    workdir = Path(workdir)
    projs = [workdir / project] if project and project.endswith(".xcodeproj") else sorted(workdir.glob("*.xcodeproj"))
    if not any((p / "project.pbxproj").is_file() and has_kotlin_script_phase((p / "project.pbxproj").read_text(errors="replace"))
               for p in projs):
        return {}
    version = os.environ.get("ORCHARD_KOTLIN_VERSION") or _find_gradle_kotlin_version(workdir)
    if not version:
        say(f"{workdir}: a script phase runs Gradle, but no Kotlin version was found (set ORCHARD_KOTLIN_VERSION)")
        return {}
    return gradle_env(version)


def _find_gradle_kotlin_version(workdir: Path) -> str | None:
    seen = set()
    for f in sorted(workdir.glob("**/settings.gradle*"), key=lambda p: len(p.parts)):
        if len(f.relative_to(workdir).parts) > 4 or f.parent in seen:
            continue
        seen.add(f.parent)
        v = project_kotlin_version(f.parent)
        if v:
            return v
    return project_kotlin_version(workdir)


def find_gradlew(project: Path) -> Path | None:
    for d in [project, *project.parents]:
        if (d / "gradlew").is_file():
            return d / "gradlew"
    return None


def build_framework(project: Path, target: str = "iosSimulatorArm64", configuration: str = "Debug", prefix: str = "",
                    version: str | None = None, out: Path | None = None, gradle_args: list[str] | None = None,
                    timeout: float = 3600) -> dict[str, Any]:
    """KGP's own link task for a framework binary, run on Linux: the framework the Kotlin Gradle plugin makes on a Mac."""
    project = Path(project).resolve()
    if target not in GRADLE_TARGETS:
        raise KotlinError(f"target {target}: one of {', '.join(GRADLE_TARGETS)}")
    version = version or project_kotlin_version(project)
    if not version:
        raise KotlinError(f"{project}: no Kotlin Gradle plugin version found (pass --kotlin VERSION)")
    gradlew = find_gradlew(project)
    cmd = [str(gradlew)] if gradlew else [shutil.which("gradle") or "gradle"]
    task, outdir = framework_task(target, configuration, prefix)
    env = {**os.environ, **gradle_env(version)}
    argv = cmd + ["-p", str(project), "--init-script", str(INIT_SCRIPT), task, "--console=plain", *(gradle_args or [])]
    say(f"{' '.join(argv)}  (Kotlin {version})")
    started = time.monotonic()
    r = subprocess.run(argv, cwd=project, env=env, timeout=timeout)
    seconds = round(time.monotonic() - started, 1)
    fws = sorted((project / "build/bin" / target / outdir).glob("*.framework"))
    res: dict[str, Any] = {"ok": r.returncode == 0 and bool(fws), "task": task, "seconds": seconds,
                           "kotlin": version, "framework": str(fws[0]) if fws else None}
    if res["ok"] and out:
        out.mkdir(parents=True, exist_ok=True)
        dest = out / fws[0].name
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(fws[0], dest, symlinks=True)
        dsym = fws[0].with_name(fws[0].name + ".dSYM")
        if dsym.exists():
            shutil.rmtree(out / dsym.name, ignore_errors=True)
            shutil.copytree(dsym, out / dsym.name, symlinks=True)
        res["copied_to"] = str(dest)
    return res


def konanc(version: str, args: list[str]) -> int:
    dist = install(version)
    env = dict(os.environ)
    if not env.get("JAVA_HOME") and jdk_home():
        env["JAVA_HOME"] = jdk_home() or ""
    extra = [f"-Xbinary={k}={v}" for k, v in LINUX_BINARY_OPTIONS.items() if not any(a.startswith(f"-Xbinary={k}=") for a in args)]
    return subprocess.run([str(dist / "bin/konanc"), *args, *extra], env=env).returncode


# -- CLI ---------------------------------------------------------------------------------------------------------------
def _cmd_install(a) -> int:
    print(install(a.version, force=a.force))
    return 0


def _cmd_env(a) -> int:
    version = a.kotlin or (project_kotlin_version(Path(a.project)) if a.project else None)
    if not version:
        say("no Kotlin version: pass --kotlin VERSION or --project DIR")
        return 2
    for k, v in gradle_env(version).items():
        print(f"export {k}={json.dumps(v)}")
    return 0


def _cmd_framework(a) -> int:
    res = build_framework(Path(a.project), a.target, a.configuration, a.framework or "", a.kotlin,
                          Path(a.output) if a.output else None, a.gradle_args)
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


def _cmd_gradle(a) -> int:
    project = Path(a.project).resolve()
    version = a.kotlin or project_kotlin_version(project)
    if not version:
        say(f"{project}: no Kotlin version found (pass --kotlin VERSION)")
        return 2
    gradlew = find_gradlew(project)
    argv = ([str(gradlew)] if gradlew else ["gradle"]) + ["-p", str(project), "--init-script", str(INIT_SCRIPT), *a.args]
    return subprocess.run(argv, cwd=project, env={**os.environ, **gradle_env(version)}).returncode


def _cmd_konanc(a) -> int:
    return konanc(a.kotlin, a.args)


def _cmd_compare(a) -> int:
    from .parity import compare_frameworks
    res = compare_frameworks(Path(a.a), Path(a.b))
    text = json.dumps(res, indent=2)
    if a.out:
        Path(a.out).write_text(text + "\n")
    print(text)
    return 0


def register(sub) -> None:
    k = sub.add_parser("kotlin", help="Kotlin Multiplatform frameworks for the iOS simulator, built on Linux (docs/kotlin.md)")
    ks = k.add_subparsers(dest="kotlin_cmd", required=True)
    x = ks.add_parser("install", help="set up Kotlin/Native VERSION for iOS targets on Linux (once per version)")
    x.add_argument("version")
    x.add_argument("--force", action="store_true")
    x.set_defaults(func=_cmd_install)
    x = ks.add_parser("framework", help="build a KMP project's framework with KGP's own link task (as on a Mac)")
    x.add_argument("project", nargs="?", default=".", help="the Gradle project with the Kotlin framework (default .)")
    x.add_argument("--target", default="iosSimulatorArm64", choices=sorted(GRADLE_TARGETS))
    x.add_argument("--configuration", default="Debug", choices=["Debug", "Release"])
    x.add_argument("--framework", help="the framework binary's name prefix (binaries.framework(\"<prefix>\"); default none)")
    x.add_argument("--kotlin", help="Kotlin version (default: the project's Kotlin Gradle plugin)")
    x.add_argument("-o", "--output", help="copy the framework (and its dSYM) here")
    x.add_argument("gradle_args", nargs="*", help="more Gradle arguments (after --)")
    x.set_defaults(func=_cmd_framework)
    x = ks.add_parser("env", help="print the environment for ./gradlew or an Xcode script phase (export lines)")
    x.add_argument("--project", help="read the Kotlin version from this Gradle project")
    x.add_argument("--kotlin", help="Kotlin version")
    x.set_defaults(func=_cmd_env)
    x = ks.add_parser("gradle", help="run the project's Gradle wrapper with that environment")
    x.add_argument("project")
    x.add_argument("--kotlin")
    x.add_argument("args", nargs=argparse_remainder())
    x.set_defaults(func=_cmd_gradle)
    x = ks.add_parser("konanc", help="the Kotlin/Native compiler itself, for iOS targets on Linux")
    x.add_argument("--kotlin", required=True)
    x.add_argument("args", nargs=argparse_remainder())
    x.set_defaults(func=_cmd_konanc)
    x = ks.add_parser("compare", help="binary parity of two frameworks: symbols, header, sizes, load commands")
    x.add_argument("a")
    x.add_argument("b")
    x.add_argument("--out")
    x.set_defaults(func=_cmd_compare)


def argparse_remainder():
    import argparse
    return argparse.REMAINDER
