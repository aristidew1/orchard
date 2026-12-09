# Kotlin Multiplatform on Linux: iOS frameworks built the way a Mac builds them

A Kotlin Multiplatform (KMP) app keeps its logic in a Kotlin module that Gradle builds into an Apple framework, and a
SwiftUI app links it. On a Mac the Kotlin Gradle plugin (KGP) makes that framework with Kotlin/Native, usually from
the Xcode project's "Build … (Kotlin)" script phase (`./gradlew embedAndSignAppleFrameworkForXcode`). On Linux,
JetBrains' Kotlin/Native compiles Apple klibs (Kotlin 2.x, `kotlin.native.enableKlibsCrossCompilation`) but refuses
the final binaries.

`ios kotlin` removes that refusal and nothing else: KGP's own tasks run on Linux, with the arguments, compiler caches
and framework layout they have on a Mac, and the result is measured against a Mac build of the same project.

```bash
ios kotlin install 2.4.21                        # once per Kotlin version (~75 s; ~510 MB downloaded from Maven Central)
ios kotlin framework path/to/core                # KGP's linkDebugFrameworkIosSimulatorArm64 -> build/bin/iosSimulatorArm64/debugFramework
ios kotlin framework path/to/core --configuration Release --framework Dynamic -o out/
eval "$(ios kotlin env --project path/to/core)"  # then ./gradlew works as on a Mac (link*, embedAndSign*, assemble*XCFramework)
ios kotlin compare A.framework B.framework       # binary parity: symbols, header, sizes, load commands
ios kotlin konanc --kotlin 2.4.21 -target ios_simulator_arm64 -produce framework ...   # the compiler itself
```

An Xcode project whose script phase runs `embedAndSignAppleFrameworkForXcode` builds unchanged with
`ios native run` / `ios bench run --backend x86sim`: the x86sim backend gives x86sim's xcodebuild that environment
when it finds such a phase ([x86sim.md](x86sim.md)).

## How it works

Kotlin/Native's compiler is a JVM program. Two things stop it on Linux:

1. `HostManager` (`native/utils/.../target/HostManager.kt`) gives the Linux host no Apple target. KGP has its own
   copy (kotlin-native-utils) and disables the link tasks with it.
2. `Xcode.findCurrent()` runs `/usr/bin/xcrun` to find the SDK, the linker (`ld`), `libtool`, `dsymutil` and
   compiler-rt (`AppleConfigurablesImpl`, `MacOSBasedLinker`).

Everything else (the front end, the IR, LLVM code generation through the compiler's own LLVM 21, the Objective-C
header and module map, the framework layout) is host independent.

`ios kotlin install VERSION` builds a distribution in `~/.local/share/orchard/kotlin/VERSION`:

| Part | Source | Why |
|---|---|---|
| compiler, host LLVM, Linux JNI libraries | JetBrains' `kotlin-native-prebuilt-VERSION-linux-x86_64` | the program that runs here |
| `konan/targets/ios_*` (runtime bitcode) | JetBrains' `…-macos-aarch64` | the Linux distribution has none |
| `klib/platform/ios_*` (platform.Foundation, platform.UIKit, …) | `…-macos-aarch64` | the Linux ones are metadata only: all 177 `ios_simulator_arm64` klibs lack the `included` bitcode a final link needs |
| `klib/cache/ios_*-{g,opt}STATIC-system` | `…-macos-aarch64` | the prebuilt caches a Mac's debug link uses (stdlib per file, every platform library) |
| `klib/common/stdlib` | `…-macos-aarch64` | the one those caches were built from (2 bytes of one `.knm` file differ from Linux's) |
| `HostManager.kt`, `Xcode.kt` | the release's own source (GitHub tag), one line changed each, compiled by the release's compiler | iOS targets in the Linux row; `Xcode.defaultCurrent()` tries `OrchardXcode.kt` first |
| `konan/konan.properties` | appended rows | the Apple-silicon host's rows for the iOS targets (toolchain names, `cacheableTargets`), `additionalCacheFlags` |
| `konan/orchard-xcode.properties` | written from the Darwin SDK bundle | what `xcrun` would answer: SDK paths, the Xcode version (27.2), a toolchain directory |

**Platform libraries.** On a Mac they are not generated from the local SDK: they come prebuilt in the distribution
(JetBrains made them from Xcode 26.4's SDK, `konan.properties`: `xcode_26.4_17E192`). orchard uses the very same files,
so `platform.UIKit` declares exactly what it declares on a Mac. They are JetBrains' published artifacts, downloaded,
not stored in this repository.

**The toolchain directory** (`~/.local/share/orchard/kotlin/toolchain/usr`, laid out like
`XcodeDefault.xctoolchain/usr`): `bin/ld` is the `ld64.lld` x86sim's xcodebuild links apps with (its trampoline is
skipped: it rewrites `-platform_version`'s SDK, which Kotlin/Native sets from `konan.properties` as on a Mac),
`bin/libtool` its `llvm-libtool-darwin`, `bin/dsymutil` its `dsymutil`, `lib/clang` Apple's compiler-rt from the SDK
bundle (dynamic frameworks link `libclang_rt.iossim.a`, as on a Mac).

**KGP.** `ios kotlin env` sets `JAVA_TOOL_OPTIONS` for every JVM Gradle starts:

- `-javaagent:orchard-kotlin-agent.jar`: when a JVM loads `HostManager` from a `kotlin-native-utils-VERSION.jar`, the
  agent hands it the class compiled above (only for a version it has; checked to be the same set of classes as
  JetBrains', with identical signatures);
- `-Dorg.gradle.project.kotlin.native.home=<distribution>` and
  `-Dorg.gradle.project.kotlin.native.binary.enableDebugTransparentStepping=false` (below);
- `-Dorg.gradle.daemon.registry.base=…/gradle-daemons`: orchard's Gradle daemons live in a registry of their own, so
  orchard never builds in a daemon without the agent, and no other build on the machine lands in one with it.

It also sets `JAVA_HOME`, which KMP script phases look for with macOS's `/usr/libexec/java_home`.

**One binary option differs.** `enableDebugTransparentStepping` (on by default for Apple targets) marks bridge
functions with `DISubprogram::SPFlagIsTransparentStepping`, a flag only Apple's LLVM fork has: JetBrains' Linux build
asserts on it (`DebugInfoC.cpp:96`, the process aborts). It is set to false for the link (KGP property) and for the
library caches the compiler builds (`additionalCacheFlags`). It changes DWARF only: LLDB steps into bridges instead of
through them.

## Measured against a Mac

The corpus app **KotlinKit** (`bench/corpus/KotlinKit`, our own code) is a SwiftUI app linking a static
`KotlinKitCore.framework` that its "Build KotlinKitCore (Kotlin)" phase makes with Gradle: Kotlin 2.4.21,
kotlinx.coroutines 1.11.0, kotlinx.serialization 1.12.0, kotlinx-datetime 0.8.0, the same framework settings as a
typical KMP app (`isStatic = true`, `objcExportSuspendFunctionLaunchThreadRestriction=none`), plus the same code as a
dynamic framework for parity only.

Reference: the reference workflow on GitHub's `macos-26` (Xcode 26.6, iOS 26.5 Simulator, Temurin 17); four runs
(47716749719, 47719440941, 47725041001, 47728134887) as KotlinKit's probes were fixed, each keeping the Mac-built
frameworks (`kotlin-frameworks/` in the artifact). Linux: WSL2 (Kali), x86sim's `tool xcodebuild` (Swift Build, Apple's
iPhoneSimulator 27.2 SDK), orchard's Kotlin/Native 2.4.21, the same commit. Evidence:
`bench/baselines/2026-12-07-kotlin/`.

### Binary parity (`ios kotlin compare`, then object by object)

Final Kotlin sources (run 47725041001 against the Linux build of the same commit; the first source revision, run
47716749719, gave the same verdicts):

| Framework | Mac | Linux | Measured |
|---|---|---|---|
| static, Debug, the one the app links (`embedAndSignAppleFrameworkForXcode`) | 49,120,128 B, 312 members | 49,439,176 B, 312 members | same 312 member names; **306 members byte-identical** (JetBrains' prebuilt stdlib and platform caches); the 6 compiled on each host (KotlinKitCore.framework.o and the caches of atomicfu, coroutines, datetime, serialization-core, serialization-json) differ **only in DWARF** (`__debug_abbrev`, `__debug_info`, `__debug_line`, `__debug_str`); **`__TEXT,__text` byte-identical in 312 / 312**; `__TEXT` 13,030,265 B and `__DATA` 3,102,708 B on both; 52,923 exported and 9,505 undefined symbols identical (Jaccard 1.0), 47 Objective-C classes, 23,441 Kotlin functions; `KotlinKitCore.h` (2,332 lines), module map and Info.plist identical |
| static, Debug (KGP `linkDebugFrameworkIosSimulatorArm64`) | 49,120,792 B | 49,439,000 B | the same as above |
| static, Release (`linkReleaseFrameworkIosSimulatorArm64`) | 11,236,152 B, 1 member | 11,233,864 B, 1 member | `__TEXT,__text` byte-identical (2,741,907 B of `__TEXT`, 884,236 of `__DATA` on both); 988 exported / 263 undefined symbols identical; header identical; DWARF differs as above |
| dynamic, Debug (`linkDynamicDebugFrameworkIosSimulatorArm64`) | 9,154,184 B, `ld` 1267.0 | 9,276,016 B, `lld` 23.1.7 | 126 exported symbols identical; header, module map, Info.plist, install name (`@rpath/…`), platform iossimulator / minos 15.0 / sdk 26.4 and the 12 linked libraries identical (CoreFoundation listed earlier); the linker's differences below |

What differs, and why:

- **DWARF only, in the objects compiled on each host**: `enableDebugTransparentStepping=false` (the Linux compiler
  cannot emit Apple LLVM's flag: `__debug_abbrev` 547 vs 623 B in the app's object) and the build paths
  (`/root/...` vs `/Users/runner/...` in `__debug_str`).
- **The SDK version recorded in 4 locally compiled objects**: `sdk 26.5` on the Mac (Xcode 26.6), `27.2` on Linux
  (the SDK from the user's Xcode 27.2): clang reads it from the SDK it is given. JetBrains' prebuilt caches say
  `26.4` on both. `minos` is 15.0 everywhere (`konan.properties`).
- **The static archive's index**: Apple's `libtool` writes `__.SYMDEF SORTED` (4,871,244 B), LLVM's
  `llvm-libtool-darwin` an unsorted `__.SYMDEF` (5,198,756 B): that is the +0.65 % (the members total 44,218,296 vs
  44,211,016 B). Linkers read both.
- **The dynamic framework's linker** (Apple's ld-prime vs ld64.lld). orchard's `ld` passes `-fixup_chains
  -init_offsets` where Apple's ld uses them by default (iOS 15+). Before (first source revision): `LC_DYLD_INFO_ONLY`,
  `__stub_helper`, `__la_symbol_ptr`, `__mod_init_func`, +1.85 % in size. After: `LC_DYLD_CHAINED_FIXUPS`,
  `LC_DYLD_EXPORTS_TRIE` and `__init_offsets` as on the Mac, +1.33 %. Left: no `LC_SOURCE_VERSION` (lld has no
  option for it); lld folds `__objc_classname` / `__objc_methtype` / `__oslogstring` into `__cstring` / `__literals`;
  `__DATA` 212,992 vs 163,840 B; `dyld_stub_binder` listed as undefined. The dynamic framework was compared, not run.
- **The compiler's arguments**: KGP builds them with the same code on both hosts; on Linux they add
  `-Xbinary=enableDebugTransparentStepping=false`. The Mac's argument files were not captured (the workflow's watcher
  found none in the JVM's temporary directory), so this is not compared file to file.

### Probes

KotlinKit prints 84 probes (3 of them `info.*`, not scored): `kotlin.*` computed in Kotlin (number formatting,
Unicode, hashes, `HashMap` order, exceptions, kotlinx.serialization, kotlin.time, kotlinx-datetime zones, `Platform`,
GC, platform.Foundation formatters and variadic `stringWithFormat`, platform.UIKit colours, fonts and label metrics,
coroutines on Darwin) and `bridge.*` from Swift (class names, data-class equality and copy, enum entries, sealed
classes, `@Throws` as `NSError`, Map / List / Long bridging, an `object`, a Kotlin subclass of `NSObject`, suspend
functions as `async`, a Flow reporting to a Swift listener). Reference: run 47728134887, the Xcode-built app on
Apple's iOS 26.5 Simulator, 5 launches, all stable. Candidate: the Linux-built app on Apple's iOS 26.5 runtime under
x86sim (`orchard-kotlin-iphone16pro-26`, iPhone 16 Pro).

| Linux build on x86sim iOS 26.5 | Probes | Result |
|---|---|---|
| as built (Kotlin/Native's default for Debug: stack traces symbolicated with CoreSymbolication), x86sim as installed | 21 Kotlin probes printed, then the app's main thread blocks | the 21 are identical to Apple's; `kotlin.throwable.stackTrace` (`Throwable.stackTraceToString()`) never returns (300 s cap). **The Xcode-built app blocks at the same probe** on the same phone, and on iOS 27.2 too: x86sim, not the build |
| as built, x86sim's translator with `patches/x86sim/symbolication-self-suspend.diff` | 84 printed in each launch | **81 / 81 scored probes identical to Apple's**, for the Linux-built and the Xcode-built app, on iOS 26.5 and on iOS 27.2 (below) |
| `kotlin.native.binary.sourceInfoType=noop` (stack traces not symbolicated; a build variant for measurement) | 84 printed in each of 5 launches, stable | **81 / 81 scored probes identical to Apple's** (framework score 100.0, `ios bench compare`); the only difference is `info.kotlin.native.processors` (3 on GitHub's VM, 20 here), not scored. `kotlin.throwable.stackTrace`'s first line is the same with or without symbolication |

So the toolchain's output behaves as Apple's build does wherever x86sim runs it. The one gap was x86sim's: Kotlin's
symbolicated stack traces (which also print when a Kotlin exception reaches the top of a thread) blocked there.
`CSSymbolicatorCreateWithPid(getpid())` made Dyld.framework suspend the app's own task, through a task read port, for
good: it found no compact image info ("atlas") in the struct `TASK_DYLD_INFO` names, which the host dyld keeps on a
Mac. `patches/x86sim/symbolication-self-suspend.diff` refuses that self-suspension in x86sim's translator; the cause,
the fix and the measurements are in [patches/README.md](../patches/README.md). With it, measured on phones of their own
(`ios bench compare` against run 47728134887, framework score):

| | iOS 26.5 | iOS 27.2 |
|---|---|---|
| Xcode-built app (the reference's own) | 100.0: 81 / 81, 5 launches, stable | 100.0: 81 / 81, 3 launches, stable |
| Linux-built app, default `sourceInfoType` | 100.0: 81 / 81, 3 launches, stable | 100.0: 81 / 81, 2 launches, stable |

With `patches/x86sim/symbolication-atlas.diff` CoreSymbolication finds the app's images. A Linux-built KotlinKit
variant's full trace then gives its Swift frames with file, line and column (`…/KotlinProbes.swift:25:22`), and
its Kotlin frames (members of the static `KotlinKitCore.framework`, whose DWARF CoreSymbolication does not read)
with function names; with a dSYM they read `(…/Probes.kt:206:36)`. Apple's Simulator has not been measured
beyond the first line (patches/README.md, symbolication).
Evidence: `bench/baselines/2026-12-07-kotlin/symbolication/`. Timings are not compared (translated code on a loaded
host: 15–57 s per probe run here, 3–8 s on the Mac).

Rerun with the official harness on 2026-12-07 (`ios bench run --backend x86sim --apps kotlinkit --repeats 2`, the app
built on Linux, against `ref8-ios26`): framework 100.0 (81 / 81) and stability 100 on iOS 26.5 and on iOS 27.2, build
36 s, incremental build 5 s (`bench/baselines/2026-12-07-x86sim/x86sim-2{6,7}-kotlin-vs-ref8-ios26.json`).

The backend's `device()` ran `x86sim start` before a bench run, and the launcher that ran these phones reboots a phone
that is already running on `start`. The first launch after that reboot got "x86sim launch: no answer in 50 s" twice
(CoreSimulatorBridge still busy), and a bench stores its first launch's probes, so the Linux-built iOS 26.5 run was
made with a wrapper that skips `start` for a running phone. The backend now uses a phone already at its home screen
as it is.

### Build times

Not comparable as hardware (GitHub's 3-core M1 virtual Mac against a WSL2 host whose load average stayed between 15
and 35 on 20 threads during these builds, with other agents' phones running); listed so the costs are known.

| | Mac (`macos-26`, Xcode 26.6), 4 runs | Linux |
|---|---|---|
| `ios kotlin install 2.4.21` | — | 74 s, once (~510 MB from Maven Central) |
| KotlinKit, clean `xcodebuild` (Gradle phase included) | 463, 534, 383, 261 s (each fresh runner also downloads Kotlin/Native and builds the library caches) | 651 s with cold library caches and a cold Gradle daemon; 240 s with warm caches |
| incremental, after a Kotlin change | 36, 42, 94, 114 s | 231 s (load ~25), 178 s |
| incremental, Swift-only change | — | 17–23 s (the Gradle phase is up to date) |
| KGP link tasks: static Debug + dynamic Debug + static Release | 271, 168, 234, 187 s | 932 s (load ~30), 255 s (load ~15) |

## Building your own KMP app

Needs: the x86sim setup for Linux builds ([x86sim.md](x86sim.md): the Darwin SDK from your Xcode.xip), a JDK 17 or
newer (`JAVA_HOME` or `java` on `PATH`), and once per Kotlin version:

```bash
ios kotlin install 2.4.21          # the version of your Kotlin Gradle plugin
```

1. **Declare the iOS targets on Linux too.** A build that declares them only on a Mac
   (`if (providers.systemProperty("os.name").get().startsWith("Mac")) { iosArm64(); iosSimulatorArm64() ... }`) has no
   `embedAndSignAppleFrameworkForXcode` task elsewhere, and the Xcode phase fails with "Task ... not found". Let
   orchard's environment in:

   ```kotlin
   if (providers.systemProperty("os.name").get().startsWith("Mac") || providers.gradleProperty("orchard.kotlin").isPresent) {
   ```

   (`orchard.kotlin` is set only by `ios kotlin env`, so Linux CI and Android builds keep their configuration.)

2. **Build and run the app** as any Xcode project on the x86sim path:

   ```bash
   ios native run -project ios/MyApp.xcodeproj -scheme MyApp --os 26
   ```

   The x86sim backend sees the Gradle phase in the project, reads the Kotlin version from the Gradle build next to
   it (build scripts, `gradle/libs.versions.toml`, `gradle.properties`, up to two directories up), and gives
   x86sim's xcodebuild the environment; the phase's own `./gradlew embedAndSignAppleFrameworkForXcode` then runs as on
   a Mac and Swift links `build/xcode-frameworks/<Configuration>/<sdk>/<Name>.framework`.

3. **Only the framework**, for another build system or to inspect it:

   ```bash
   ios kotlin framework core                                  # core/build/bin/iosSimulatorArm64/debugFramework/<Name>.framework
   eval "$(ios kotlin env --project core)"; (cd core && ./gradlew assembleXCFramework)   # any KGP task
   ```

Tried on a copy of VieLift's `core/` (step 1's line changed in the copy only): `ios kotlin framework` built
`VieLiftCore.framework` (static, Debug: 310 archive members, 1,011 Objective-C classes, a 28,485-line header) in
422 s, configuration cache on. Its `gradlew`, copied from the Windows checkout, had CRLF line endings, which Linux's
`/bin/sh` cannot start ("No such file or directory"): build from a Linux checkout, or convert it.

Notes for an app like VieLift or ViePlan (Kotlin 2.4.21, kotlinx libraries, a static framework with
`objcExportSuspendFunctionLaunchThreadRestriction=none`, Gradle 9.9.1, configuration cache on): KotlinKit has the same
shape and is the measured case. `jvmToolchain(17)` concerns the JVM target only; `embedAndSign` runs no JVM
compilation. A Kotlin exception that reaches the top of a thread prints a symbolicated stack trace first. On x86sim
as installed that blocks (Probes, above), so a crash in Kotlin code shows as a frozen app; with
`patches/x86sim/symbolication-self-suspend.diff` in the translator the symbolication returns, as measured for
`stackTraceToString()` (function names, no file and line); the uncaught-exception path itself was not run. Apple's
Simulator gives no file and line for these frames either: the first 8 frames of a trace
(`info.kotlin.throwable.stackTraceFrames`, not scored, addresses and offsets taken out) are identical on Xcode 26.6 /
iOS 26.5 (`ref11-kotlin-ios26`) and on x86sim's iOS 26.5 with a Linux build (`q1209-26-gpu-b`), each
`KotlinKit.debug.dylib … kfun:<function> + n`.

## Limits

- Simulator targets are what orchard runs: `iosSimulatorArm64` is measured. `iosArm64` frameworks link too (same
  code path, iPhoneOS SDK) but device builds are out of orchard's scope on Linux; `iosX64` is untested.
- Dynamic frameworks (`isStatic = false`) link with `ld64.lld`. KGP links them with files its SwiftPM-import tasks
  write, tasks gated to macOS hosts: `ios kotlin framework` and `ios kotlin gradle` add
  `orchard/kotlin/orchard-kotlin.init.gradle`, which lets them write the empty files a Mac writes for a project
  without SwiftPM dependencies (`./gradlew --init-script …` by hand). The Xcode phase does not add it, and
  `embedAndSign` of a dynamic framework runs `codesign --sign -` (Swift Build sets `EXPANDED_CODE_SIGN_IDENTITY=-`
  here): not tried. Static frameworks, the usual choice, need neither.
- SwiftPM dependencies declared in Kotlin (`swiftPMDependencies`, KGP 2.4) need xcodebuild's dump of a synthetic
  project: unsupported on Linux.
- cinterop of your own `.def` files is not measured yet (the compiler runs clang against the SDK bundle, as it would
  against Xcode's SDK).
- Kotlin versions: the two source lines orchard changes must be there; `ios kotlin install` says when a release moved
  them. Measured: 2.4.21.
- macOS, tvOS, watchOS targets stay disabled on Linux.
