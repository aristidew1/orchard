"""Unit tests for orchard.kotlin: the Kotlin/Native-for-iOS-on-Linux installer's pure parts and the parity parsers."""

from __future__ import annotations

import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest

from orchard import kotlin
from orchard.kotlin import parity

HOSTMANAGER = """
    val enabledByHost: Map<KonanTarget, Set<KonanTarget>> = mapOf(
        LINUX_X64 to commonTargets,
        MINGW_X64 to commonTargets,
        MACOS_X64 to commonTargets + appleTargets,
        MACOS_ARM64 to commonTargets + appleTargets
    )
"""

PROPS = """
cacheableTargets.macos_x64 = \\
  macos_x64 \\
  ios_x64 \\
  ios_arm64

cacheableTargets.linux_x64 = \\
  linux_x64

cacheableTargets.macos_arm64 = \\
  macos_arm64 \\
  ios_simulator_arm64 \\
  ios_arm64
additionalToolsDir.macos_arm64 = xcode-addon-xcode_26.4_17E192
targetToolchain.macos_arm64-ios_arm64 = target-toolchain-xcode_26.4_17E192
targetToolchain.macos_arm64-ios_x64 = target-toolchain-xcode_26.4_17E192
targetToolchain.macos_arm64-ios_simulator_arm64 = target-toolchain-xcode_26.4_17E192
"""


def test_patch_source_applies_once_and_is_idempotent():
    out = kotlin.patch_source(HOSTMANAGER, kotlin.HOST_PATCH, "HostManager.kt")
    assert "LINUX_X64 to commonTargets + setOf(IOS_ARM64, IOS_X64, IOS_SIMULATOR_ARM64)" in out
    assert "MINGW_X64 to commonTargets," in out          # other hosts untouched
    assert kotlin.patch_source(out, kotlin.HOST_PATCH, "HostManager.kt") == out


def test_patch_source_says_when_the_release_changed():
    with pytest.raises(kotlin.KotlinError, match="needs an update"):
        kotlin.patch_source("LINUX_X64 to setOf(LINUX_X64),", kotlin.HOST_PATCH, "HostManager.kt")


def test_xcode_patch_keeps_the_mac_path():
    src = "        fun defaultCurrent(): Xcode = CurrentXcode()\n"
    out = kotlin.patch_source(src, kotlin.XCODE_PATCH, "Xcode.kt")
    assert "OrchardLinuxXcode.find() ?: CurrentXcode()" in out


def test_konan_properties_overlay_mirrors_the_apple_silicon_host():
    over = kotlin.konan_properties_overlay(PROPS)
    vals = kotlin._props_values(PROPS + over)
    for t in kotlin.IOS_TARGETS:
        assert vals[f"targetToolchain.linux_x64-{t}"] == "target-toolchain-xcode_26.4_17E192"
    assert vals["additionalToolsDir.linux_x64"] == "xcode-addon-xcode_26.4_17E192"
    # later definitions win (java.util.Properties), and the Linux row keeps linux_x64
    assert vals["cacheableTargets.linux_x64"].split() == ["linux_x64", "ios_simulator_arm64", "ios_arm64"]


def test_konan_properties_overlay_refuses_a_file_without_apple_rows():
    with pytest.raises(kotlin.KotlinError):
        kotlin.konan_properties_overlay("cacheableTargets.linux_x64 = linux_x64\n")


def test_project_kotlin_version_from_build_scripts_catalog_and_parents(tmp_path: Path):
    (tmp_path / "build.gradle.kts").write_text('plugins {\n    kotlin("multiplatform") version "2.4.21"\n}\n')
    assert kotlin.project_kotlin_version(tmp_path) == "2.4.21"
    app = tmp_path / "app"
    (app / "gradle").mkdir(parents=True)
    (app / "gradle/libs.versions.toml").write_text('[versions]\nagp = "9.5.1"\nkotlin = "2.3.0"\n')
    core = app / "core"
    core.mkdir()
    (core / "build.gradle.kts").write_text("plugins { alias(libs.plugins.kotlinMultiplatform) }\n")
    assert kotlin.project_kotlin_version(core) == "2.3.0"      # the catalog one level up
    other = tmp_path / "x"
    other.mkdir()
    (other / "build.gradle.kts").write_text('plugins { id("org.jetbrains.kotlin.multiplatform") version "2.2.20" }\n')
    assert kotlin.project_kotlin_version(other) == "2.2.20"


def test_framework_task_names_match_kgp():
    assert kotlin.framework_task("iosSimulatorArm64") == ("linkDebugFrameworkIosSimulatorArm64", "debugFramework")
    assert kotlin.framework_task("iosArm64", "Release") == ("linkReleaseFrameworkIosArm64", "releaseFramework")
    assert kotlin.framework_task("iosSimulatorArm64", "Debug", "Dynamic") == \
        ("linkDynamicDebugFrameworkIosSimulatorArm64", "dynamicDebugFramework")


def test_kotlin_script_phase_detection():
    assert kotlin.has_kotlin_script_phase('shellScript = "cd \\"$SRCROOT/../core\\"\\n./gradlew embedAndSignAppleFrameworkForXcode\\n";')
    assert kotlin.has_kotlin_script_phase('shellScript = "./gradlew :shared:embedAndSignSharedAppleFrameworkForXcode";')
    assert not kotlin.has_kotlin_script_phase('shellScript = "swiftlint";')


def _fake_bundle(root: Path) -> Path:
    b = root / "darwin.artifactbundle"
    for name, ver in (("iPhoneSimulator", "27.2"), ("MacOSX", "27.2"), ("iPhoneOS", "27.2")):
        sdks = b / f"Developer/Platforms/{name}.platform/Developer/SDKs"
        (sdks / f"{name}.sdk").mkdir(parents=True)
        (sdks / f"{name}{ver}.sdk").symlink_to(sdks / f"{name}.sdk")
    (b / "Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX27.sdk").symlink_to("MacOSX.sdk")
    (b / "version.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": "27.2"}))
    return b


def test_sdk_layout_reads_the_bundle(tmp_path: Path):
    b = _fake_bundle(tmp_path)
    lay = kotlin.sdk_layout(b)
    assert lay["version"] == "27.2"
    assert lay["iphonesimulatorSdk"].endswith("iPhoneSimulator27.2.sdk")
    assert lay["macosxSdk"].endswith("MacOSX27.2.sdk")          # 27.2 sorts after 27, numerically
    assert lay["watchosSdk"] == ""                             # absent platforms stay empty


def test_toolchain_prefers_the_darwin_toolset(tmp_path: Path, monkeypatch):
    b = _fake_bundle(tmp_path)
    ts = b / "toolset/bin"
    (ts / "orig").mkdir(parents=True)
    for f in (ts / "orig/ld64.lld", ts / "llvm-lib", ts / "dsymutil"):
        f.write_text("#!/bin/sh\n")
        f.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    tools = kotlin.toolchain_tools(b)
    assert tools["ld"] == str(ts / "orig/ld64.lld")          # not the trampoline that rewrites -platform_version
    assert tools["libtool"] == str(ts / "llvm-lib")
    assert tools["dsymutil"] == str(ts / "dsymutil")


# -- parity parsers ----------------------------------------------------------------------------------------------------
NM = """
/tmp/K.framework/K(K.framework.o):
_OBJC_CLASS_$_KWorkout
_kfun:dev.orchard#describeKind(dev.orchard.Kind){}kotlin.String

/tmp/K.framework/K(stdlib.o):
_OBJC_CLASS_$_KBase
"""

OBJDUMP = """
Load command 3
      cmd LC_ID_DYLIB
  cmdsize 56
     name @rpath/K.framework/K (offset 24)
Load command 9
      cmd LC_BUILD_VERSION
  cmdsize 32
 platform 7
      sdk 26.4
    minos 15.0
   ntools 1
Load command 10
          cmd LC_LOAD_DYLIB
      cmdsize 56
         name /usr/lib/libSystem.B.dylib (offset 24)
"""


def test_parse_nm_names_skips_member_headers():
    names = parity.parse_nm_names(NM)
    assert names == {"_OBJC_CLASS_$_KWorkout", "_OBJC_CLASS_$_KBase",
                     "_kfun:dev.orchard#describeKind(dev.orchard.Kind){}kotlin.String"}
    assert parity.objc_classes(names) == {"KWorkout", "KBase"}
    assert len(parity.kotlin_functions(names)) == 1


def test_parse_build_versions_and_dylibs():
    assert parity.parse_build_versions(OBJDUMP) == [{"cmd": "LC_BUILD_VERSION", "platform": "iossimulator",
                                                     "sdk": "26.4", "minos": "15.0"}]
    ident, deps = parity.parse_dylibs(OBJDUMP)
    assert ident == "@rpath/K.framework/K"
    assert deps == ["/usr/lib/libSystem.B.dylib"]


def test_size_totals_and_overlap_and_text_diff():
    assert parity.parse_size_totals("__TEXT\t__DATA\t__OBJC\tothers\tdec\thex\n100\t20\t0\t4\t124\t7c\tK(a.o)\n"
                                    "50\t5\t1\t0\t56\t38\tK(b.o)\n") == {"text": 150, "data": 25, "bss": 1}
    o = parity.set_overlap({"a", "b", "c"}, {"b", "c", "d"})
    assert (o["common"], o["jaccard"], o["only_a"], o["only_b"]) == (2, 0.5, ["a"], ["d"])
    d = parity.text_diff("x\ny\n", "x\nz\n", "K.h")
    assert not d["identical"] and d["removed"] == 1 and d["added"] == 1
    assert parity.text_diff("same", "same", "K.h")["identical"]


def test_binary_kind(tmp_path: Path):
    a = tmp_path / "a"
    a.write_bytes(b"!<arch>\n" + b"\0" * 16)
    assert parity.binary_kind(a) == "static"
    d = tmp_path / "d"
    d.write_bytes(b"\xcf\xfa\xed\xfe" + b"\x0c\x00\x00\x01" + b"\0\0\0\0" + (6).to_bytes(4, "little"))
    assert parity.binary_kind(d) == "dynamic"


def test_konanc_args_normalised_across_hosts():
    mac = ['"-Xbinary=objcExportSuspendFunctionLaunchThreadRestriction=none"', '"-g"',
           '"-Xinclude=/Users/runner/work/o/core/build/classes/kotlin/iosSimulatorArm64/main/klib/KotlinKitCore"',
           '"-library"', '"/Users/runner/.konan/kotlin-native-prebuilt-macos-aarch64-2.4.21/klib/common/stdlib"',
           '"-output"', '"/Users/runner/work/o/core/build/bin/iosSimulatorArm64/debugFramework/KotlinKitCore.framework"',
           '"-Xauto-cache-from=/Users/runner/.gradle"']
    linux = ['"-Xbinary=enableDebugTransparentStepping=false,objcExportSuspendFunctionLaunchThreadRestriction=none"', '"-g"',
             '"-Xinclude=/root/w/core/build/classes/kotlin/iosSimulatorArm64/main/klib/KotlinKitCore"',
             '"-library"', '"/root/.local/share/orchard/kotlin/2.4.21/kotlin-native-prebuilt-linux-x86_64-2.4.21/klib/common/stdlib"',
             '"-output"', '"/root/w/core/build/bin/iosSimulatorArm64/debugFramework/KotlinKitCore.framework"',
             '"-Xauto-cache-from=/root/.gradle"']
    c = parity.compare_args(mac, linux)
    assert c["only_a"] == ["-Xbinary=objcExportSuspendFunctionLaunchThreadRestriction=none"]
    assert c["only_b"] == ["-Xbinary=enableDebugTransparentStepping=false,objcExportSuspendFunctionLaunchThreadRestriction=none"]
    assert "<lib>/stdlib" in parity.normalize_konanc_args(linux)


@pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX shell")
def test_ld_wrapper_adds_apple_fixup_defaults(tmp_path: Path):
    fake = tmp_path / "lld"
    fake.write_text('#!/bin/sh\necho "$@"\n')
    fake.chmod(0o755)
    ld = tmp_path / "ld"
    ld.write_text(kotlin.LD_WRAPPER.replace("@LLD@", str(fake)))
    ld.chmod(0o755)

    def args(*a):
        return subprocess.run([str(ld), *a], capture_output=True, text=True).stdout.split()

    dylib = ["-dylib", "-arch", "arm64", "-platform_version", "ios-simulator", "15.0.0", "26.4", "-o", "x"]
    assert args(*dylib)[:2] == ["-fixup_chains", "-init_offsets"]
    assert "-fixup_chains" not in args("-r", "-arch", "arm64", "a.o", "-o", "b.o")            # pre-link (ld -r)
    assert "-fixup_chains" not in args("-dylib", "-platform_version", "ios-simulator", "14.0.0", "26.4")
    assert args(*dylib, "-no_fixup_chains").count("-fixup_chains") == 0                   # an explicit choice wins


def test_build_version_tools_are_not_the_minimum_os():
    text = OBJDUMP.replace("   ntools 1", "   ntools 1\n     tool ld\n  version 1267.0")
    v = parity.parse_build_versions(text)
    assert v == [{"cmd": "LC_BUILD_VERSION", "platform": "iossimulator", "sdk": "26.4", "minos": "15.0", "tool": "ld 1267.0"}]


def test_load_commands_in_order():
    assert parity.parse_load_commands(OBJDUMP) == ["LC_ID_DYLIB", "LC_BUILD_VERSION", "LC_LOAD_DYLIB"]
