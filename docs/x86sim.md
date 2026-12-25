# The x86sim path: Apple's own iOS runtime on Linux

The most faithful option orchard has on Linux. The app runs on **Apple's** iOS simulator runtime: Apple's UIKit,
SwiftUI, Foundation, Core Data, Metal and SpringBoard. Nothing is re-implemented, so it behaves the way iOS behaves
by construction. Where it differs from Apple's Simulator on a Mac, the difference comes from the translation layer
(timing, environment, GPU), and the benchmark shows each one.

[x86sim](https://github.com/x86sim/x86sim) (GPL-3.0-or-later) does the heavy lifting:

- a Darling fork for the Mach-O and XNU layer;
- an arm64→x86-64 translator with ahead-of-time images;
- Metal on Vulkan (mtlvk and metal2vulkan), or lavapipe on the CPU.

orchard adds four things:

- a benchmark backend (`--backend x86sim`);
- a port to **iOS 26.5**, the iOS version that GitHub's Macs can serve as a reference;
- GPU rendering on WSL2 through Mesa's Dozen driver (Vulkan on Direct3D 12);
- the measurements below.

## Licence boundary — read first

Apple's simulator runtime, SDK and the Xcode parts x86sim needs (`CoreSimulatorBridge`, `SimulatorHID`) are licensed
for Apple-branded hardware only (*Xcode and Apple SDKs Agreement*, see [LIMITATIONS.md](../LIMITATIONS.md)). This
path is for **personal, experimental use** on the user's own machine:

- `--backend x86sim` is never the default;
- the user downloads Apple's files themselves: the runtime through `x86sim runtime fetch`, and Xcode.xip from
  developer.apple.com with their own Apple ID;
- orchard never commits, uploads or redistributes anything from Apple. The repository holds orchard's code, the
  measurements, and patches to open-source projects (`patches/`), never Apple binaries, headers or screenshots of
  Apple's UI beyond the corpus apps' own screens.

## What works here (measured 2026-12-07)

Host: Windows 11, WSL2 (Kali), Intel Core Ultra 7 255HX (20 threads), RTX 5070 Ti Laptop GPU, 24 GB given to WSL.

| | iOS 27.2 (x86sim upstream + orchard's patches) | iOS 26.5 (orchard's port) |
|---|---|---|
| Boots to the home screen | yes (AOT image) | yes (AOT image, `patches/x86sim/ios26-aot.diff`) |
| Runs apps built by Xcode (arm64 simulator) | yes | yes: all corpus and real-world apps |
| Builds on Linux with Apple's SDK (`x86sim tool xcodebuild`) | 12 of 14 corpus apps (the TCA examples fail to resolve their packages with Swift 6.4) | 14 of 14 (Xcode 26.6's SDK, Swift 6.3.3 compiling and resolving packages, as Xcode 26.6) |
| Kotlin Multiplatform cores (`ios kotlin`, [kotlin.md](kotlin.md)) | yes | yes |
| Touch, typing, XCUITest | yes | yes (`ios26-touch.diff`) |
| GPU (RTX 5070 Ti through Dozen) | yes; default for `ios native` (smoother, as faithful) | yes; default for `ios native` since 2026-12-08 (wallpaper fixed in Dozen; under heavy host load some launches end on the home screen: `--cpu`) |
| Apple reference on the same iOS | none: GitHub has no Xcode 27 yet | **yes**: `macos-26`, Xcode 26.6, iOS 26.5 |

### iOS 26.5 against Apple's iOS 26.5 Simulator

Two lanes, both on an iPhone 16 Pro with the same device name, locale, time zone, status bar and harness code as the
reference.

- **The whole Linux toolchain** (`x86sim-26-final-1208`, one run of the whole corpus on 2026-12-08, repeats 2): every
  corpus app built on Linux with orchard's defaults for an iOS 26 phone (Xcode 26.6's iOS 26.5 SDK and Swift 6.3.3;
  Swift Build, Apple's Metal compiler under Darling, Kotlin/Native with `ios kotlin`, x86sim's App Intents trainer;
  links rewritten into ld64's debug-map layout), the translator with the dyld atlas, the launcher with every patch.
  They run on Apple's iOS 26.5 runtime (lavapipe, the benchmark's renderer), tests included. Earlier run of the same
  lane: `x86sim-26-linux` (2026-12-07, the 27.2 SDK and Swift 6.4.2). Reference: a full run of Xcode 26.6 on `macos-26` (`ref8-ios26`, run 47753940263). For Screens it is
  `ref9-screens` (run 47873262572), after the xcode backend learned to wait for a drawn frame: `ref8-ios26` had
  captured list-dark blank.
- **The runtime alone** (`x86sim-26-final`): the very `.app` bundles Xcode built (`--prebuilt`), so only the runtime
  differs.

| Score | Linux toolchain | Runtime alone | Detail |
|---|---|---|---|
| Framework compatibility | **99.7** | **99.9** | 718 probes. DataKit, Packages, Swift6Lab, Shortcuts, KotlinKit (81, default build, symbolicated stack traces), MetalProbe (9/9) 100 %; ProbeKit 99.8 % of 404 (`BuildMachineOSBuild`); ObjCMix 99.0 % of 104 (`number.objCType`; runtime alone: 100 %). MetalProbe and Swift6Lab against their refreshed reference `ref10-ios26`: 43/43. Runtime alone: 703 probes, KotlinKit's Xcode-built app 81/81 (`x86sim-26-kotlin-pre`) |
| Rendering parity | **99.9** | — | Screens against ref9-screens (24 shots); against ref8-ios26 98.7 over 32, whose list-dark shot is Apple's own blank capture |
| Runtime (tests) | **100** | — | 14/14 XCTest, Swift Testing and XCUITest outcomes match Xcode |
| Compilation | **100** | — | 14 of 14 apps build where Xcode builds them (2026-12-09: TCA Todos and SyncUps in `q1209-26-tca`, the 12 others in `q1209-26-gpu-b`), since iOS 26.5 builds resolve packages with Swift 6.3.3 as Xcode 26.6 does; 85.7 before (both TCA examples stopped at package resolution, see "Builds on Linux") |
| Stability | **100** | 94.7 | 40/40 runs reproducible (95.0 on 2026-12-07: the two races in the probes, below) |
| Performance | **45.1** | — | 45 ratios normalised by calibration with the same compiler (Swift 6.3.3: this host 1.09 s, the reference 2.20 s); 37.7 on 2026-12-07 (1.04 s). Builds are as fast as Xcode's, launches are slower. The app's own code is already translated ahead of time at install (x86sim's app tier): turning that off (`X86SIM_APP_AOT=0`) changed a ProbeKit launch's live translation from 26.5 to 27.1 MB (about 2 %) and its launch time not measurably (3.5-36 s either way, app CPU 5-9 s): launches wait on the rest of the system, and the first launch after an install is the slowest |

For comparison, isim (the clean-room backend) scores 86.7 for framework compatibility and 94.1 for rendering
against iOS 18.6.

Fixed since the first measurement (98.1 framework, 99.1 rendering, 2026-12-06), each by a patch in `patches/`:
Metal for apps (MetalProbe 0/9 to 9/9), `SIMULATOR_EXTENDED_DISPLAY_PROPERTIES`, `NSFileOwnerAccountName`, POSIX error
texts, the blur screens (0.80 to 0.998), touch input, App Shortcuts, Debug app-extension links, Kotlin's
symbolicated stack traces (KotlinKit 25.9 % to 100 %: `symbolication-self-suspend.diff`).

What still differs, all measured:

| Probe / app | Apple | x86sim | Cause |
|---|---|---|---|
| ObjCMix `number.objCType` (Linux builds only) | `I`, `Q`, `C`, `S` for unsigned literals | `q`, `q`, `s`, `i` | Apple clang's constant ObjC literals: Xcode's binary holds `@7U` as a static `NSConstantIntegerNumber` (`__objc_intobj`, encoding "I"); the swift.org clang (6.4.2 and 6.3.3) has no such feature (`-fobjc-constant-literals` is unknown to it) and calls `+[NSNumber numberWithUnsignedInt:]`, which reports `q`. Measured the same with Xcode 26.6's 26.5 SDK, so the SDK is not the cause |
| ProbeKit `system.bundle.infoKeys` (Linux builds) | has `BuildMachineOSBuild` | absent | the build machine is not a Mac; the value is not forged |
| TCA SyncUps and Countries binaries (Linux builds) | instrumented for code coverage | not instrumented | their schemes' test plans gather coverage (a test plan's default) and Xcode applies it to `xcodebuild build` too; x86sim's `tool xcodebuild` does not. Not scored (binary similarity only) |
| TCA Todos and SyncUps build warnings (Linux builds) | 20 from TCA's own package | none | sweetpad compiles the workspace's local package with `-suppress-warnings`, as SwiftPM does dependencies |
| MetalProbe first frame (`info.metal.mtkview.firstDrawSeconds`, not scored) | 0.12 s (`ref10-ios26`) | 0.62-0.96 s (up to 12 s on a host at load 30-40), then 30.0 fps | launch speed: the main thread finishes the first commit 0.24-0.61 s late and the first drawables take 40-372 ms each |
| High-resolution video (VieLift's 1080x2400 60 fps H.264 welcome video) | smooth | holds a frame for ~4.7 s after about a second | Apple's software H.264 decoder, translated, decodes a single-slice frame on one thread: 41-46 fps for this stream (64-76 fps with 8 slices, on many threads); AVPlayer then drops to the next keyframe (frame 360). The display path keeps up (each new frame published within ~7 ms). Translator settings do not help (measured), nor does `fp16-dynarmic.diff` (2026-12-09, VieLift itself and AVRepro on 27.2: the same 4.3-5.0 s holds with and without it; a player layer converts no pixels in the app); a faster decode needs a native decoder, or the asset (slices, a keyframe every second); devices decode in hardware ("Video" under GPU on WSL2). The asset fix works: re-encoded with 8 slices per frame (same settings otherwise, SSIM 0.998, +3-7 % size), the decoder runs at 80-85 fps and the holds are gone on 26.5 and 27.2: 59 of 60 frames shown in AVRepro, 36-44 in VieLift's welcome screen, where the display publishes no more (bench/baselines/2026-12-09-video) |
| BGRA video frames (AVAssetReader / AVPlayerItemVideoOutput asking for 32BGRA, same video) | not measured | 57-59 fps (14 fps before `fp16-convert.diff`, 30-36 with it) | VideoToolbox converts with FEAT_FP16 vector code. `fp16-convert.diff` made x86sim's interpreter of those instructions 2.1-2.6x faster; `fp16-dynarmic.diff` translates the ones this conversion runs, with the same results and FPSR as dynarmic's exact FP library, and identical pixels. 96-97 % of the pass is now translated code. Other FEAT_FP16 instructions are still interpreted |

**Stability: two races in the probes (measured 2026-12-08).** Swift6Lab `task.cancellation` cancelled an unstructured
task on the line after creating it in nonisolated code. Nothing orders the two, and a pool thread can run the task
first: on x86sim the creator reaches `cancel()` 1-19 µs after creating the task (0.2-2.1 ms the first time, in code
translated for the first time) and the task starts 3-29 µs after it. The probe lost the race in 1 of 2 launches on
x86sim, 2 of 5 on isim (a native runtime, no translator) and 0 of 21 on Apple's runners, where it happens too: 1 of
200 such tasks ran first in `ref10-ios26`. MetalProbe `metal.mtkview` asked whether the MTKView had drawn after a
fixed 0.7 s. On x86sim its display link cannot fire until the main thread has finished the launch, 0.24-0.61 s
after the probe starts, and the first drawables take 40-372 ms each; Apple's runners once drew a single frame in
that window (`ref6-ios26`). Both probes are now deterministic without hiding anything: the task is created on the
main actor, so `cancel()` always comes first, and MetalProbe waits for the first frame, up to 60 s more. Both timings
are kept as `info.*` keys, not scored (`info.task.cancellation.ranBeforeCancel`,
`info.metal.mtkview.firstDrawSeconds`). Against Apple's refreshed reference (`ref10-ios26`, run 48056229096) both
apps are equal (MetalProbe 9/9, Swift6Lab 34/34) and stable in 5 of 5 repeats (`stab-26-after`, load 15-31) and in
4 of 4 with 12 extra busy loops (load 27-39).

### Builds on Linux with Apple's SDK

`x86sim tool xcodebuild` runs Apple's open-source Swift Build with Apple's iOS 27.2 SDK, unpacked from the user's
Xcode.xip (`x86sim dev setup sdk --xip Xcode.xip`). It takes xcodebuild's arguments, and the products are arm64 iOS
simulator apps.

- All 8 corpus apps build: Screens, Swift6Lab, ObjCMix, DataKit, Packages, Resources, ProbeKit and MetalProbe.
- **MetalProbe**'s shaders compile with Apple's own Metal toolchain, run under Darling by x86sim's
  `build/linux-metal.sh`. The toolchain is a public Apple download fetched by `build/metal-toolchain.py`.
  `ORCHARD_X86SIM_METAL=<x86sim checkout>/build/linux-metal.sh` puts it on the build's PATH as `metal` and `metallib`;
  without it, Swift Build stops at "unable to spawn process 'metal'".
- The Linux `default.metallib` matches Xcode's (`linux-metal.sh inspect`):
  - the same five functions (`add_multiply`, `hash_reduce`, `triangle_vertex`, `triangle_fragment`,
    `solid_fragment`);
  - the same AIR 2.6 / MSL 3.1 versions, platform and minimum OS;
  - each function's bitcode is 80–176 bytes smaller: source paths in the line tables.
- The Linux-built apps behave like the Xcode-built ones. Comparing probe outputs on the same device:
  - ProbeKit: 99.8 % of 403 identical;
  - DataKit, Packages and Swift6Lab: 100 %;
  - ObjCMix: 99.0 %.

  The residual is `number.objCType` (Apple clang's constant ObjC literals, see "What still differs") and
  ProbeKit's `BuildMachineOSBuild`.
- **Another Xcode's SDK beside the registered one.** `scripts/x86sim-sdk-beside.py Xcode_26.6.xip` builds Xcode
  26.6's Darwin SDK (iOS 26.5 simulator SDK 23F81a) into `~/x86sim/sdk266` the way `x86sim dev setup sdk` builds
  its own, without touching the registered 27.2 SDK or x86sim's cache. `ORCHARD_X86SIM_SDK` picks the SDK per build
  (`26.5`, `26`, `auto` for the phone's iOS version, a path, `default` for the registered SDK; a value no bundle
  matches fails the build), and `ios native run --sdk` does the same. With it, the built app's `DTXcode` / `DTXcodeBuild` /
  `DTSDKBuild` / `DTSDKName` and `LC_BUILD_VERSION` sdk equal Xcode 26.6's, and ProbeKit's undefined-symbol overlap
  with Xcode's binary goes from 0.953 to 0.980 (dylibs and exported symbols 1.0). A Swift Testing target then needs
  Swift 6.3 as well: Swift 6.4's swift-testing macros emit `sourceBounds:` / `Testing.__SourceBounds`, which Xcode
  26.6's Testing.framework lacks. `ORCHARD_X86SIM_SWIFT=/opt/swift-6.3.3` (or `auto`: the toolchain matching the
  SDK's Swift version) passes Swift Build's `SWIFT_EXEC`; with both, every corpus app builds with Xcode's warnings;
  the Swift apps' undefined-symbol overlap with Xcode's binaries is 0.994-0.998 (left: ld64.lld's
  `dyld_stub_binder`, Apple's `objc_retain_x8`), ObjCMix's stays 0.937 (constant literals, `objc_opt_*`).
  The same toolchain's SwiftPM resolves the packages (since 2026-12-09; before, sweetpad's Swift 6.4 did, and TCA's
  examples stopped at package resolution: see below).
  Measured with both (`x86sim-26-sdk265-swift633`, iOS 26.5, against `ref8-ios26`): framework 99.7 over the 718
  probes, Screens 0.9993 against `ref9-screens`, 14/14 test outcomes as Xcode's, 38/38 runs reproducible. With the
  26.5 SDK and Swift 6.4.2 (`x86sim-26-sdk265`, whole corpus but Fluidity) the probes are the same (99.7) but
  ProbeKit's test target does not compile (0/14). **The default since 2026-12-08**: with neither variable set, a
  build for an iOS 26 phone uses Xcode 26.6's SDK and Swift 6.3.3 when both are installed (else the registered SDK,
  never the 26.5 SDK with Swift 6.4); a build for iOS 27 uses the registered 27.2 SDK with nothing set, as before.
  `ORCHARD_X86SIM_SDK=default` brings back the registered SDK for every build. `run.json` records the SDK and the
  compiler used.
- **App extensions in Debug** (widgets, share extensions): Xcode 16+ splits a Debug executable into a stub and
  `<Name>.debug.dylib`, and Swift Build links an extension's dylib with
  `-alias _NSExtensionMain ___debug_main_executable_dylib_entry_point`. LLVM's ld64.lld aliases only symbols the link
  defines, and stopped at Foundation's: "TODO: support aliasing to symbols of kind 3". The backend points sweetpad's
  LLVM tools (`SWEETPAD_LLVM`) at a small program that sends such links to `orchard/backends/x86sim_ld.py`, which
  writes what Apple's ld64 writes: a re-export in the export trie,
  `[re-export] ___debug_main_executable_dylib_entry_point (_NSExtensionMain from Foundation)`, and an indirect
  symbol. SwiftUI Kit's bundle then has the same files as Xcode's, its widget is registered with PlugInKit on the
  phone, and dyld on iOS 27.2 resolves the dylib's entry point to Foundation's `NSExtensionMain`, as for the
  Xcode-built dylib.
- **App Intents and App Shortcuts** (the Shortcuts corpus app; ViePlan): Xcode runs three App Intents steps,
  metadata extraction (`Metadata.appintents/extract.actionsdata`, `version.json`), a check of the AppShortcuts string
  catalog and, with the default `APP_SHORTCUTS_ENABLE_FLEXIBLE_MATCHING` (YES), App Shortcuts training. x86sim
  0387084b leaves all three to sweetpad 0.1.29's stand-ins, which differ from Xcode:
  - training stops at localized phrases: "localized App Shortcuts require appintents-phrases.json in the Darwin SDK".
    Unlocalized ones get a model of sweetpad's own (`root.ssu.yaml` written as expanded JSON, another hash, another
    archive). Projects worked around it with `APP_SHORTCUTS_ENABLE_FLEXIBLE_MATCHING=NO`, which drops the training;
  - extraction refuses a phrase that names a parameter ("AppShortcut phrase interpolation is only supported for
    applicationName"), and x86sim then rebuilds without any App Intents metadata. When it extracts, a `ProvidesDialog`
    result's `outputFlags` is 2 where Xcode writes 4, the generator is "sweetpad 0.1.29" and `version.json` is compact;
  - the catalog check refuses Xcode's metadata for a phrase naming an AppEnum parameter.

  `patches/x86sim/appintents-xcode.diff` makes x86sim's tool lines run the three steps with x86sim's own App Intents
  code (`ship/appintents.rs`, which reads Xcode's SiriSSUKitModel resources kept by `x86sim dev setup sdk --xip`),
  taught what Xcode does with a bundle's languages. Sweetpad's stand-ins stay where x86sim's code cannot reproduce a
  project, as before, with a line saying so. The Shortcuts app built on Linux with the default setting, against Xcode
  26.6 (reference runs 47726625742, 47728102508 and 47732931528):

  | File | Linux (iOS 27.2 SDK, patched x86sim) against Xcode 26.6 |
  |---|---|
  | `Metadata.appintents/extract.actionsdata` | identical once Xcode 27's two differences are taken out: the generator's version (27B52 / 17F113) and enums' `"systemProtocolMetadata": []`, which Xcode 27 writes (x86sim's probeD fixture). Xcode orders a parameter's resolvable input types differently from one run to the next; two of its three builds match |
  | `Metadata.appintents/version.json` | Xcode 27's key order (x86sim's fixtures), not 26.6's |
  | `Metadata.appintents/root.ssu.yaml` | identical (2639 bytes) to one of Xcode's runs: Xcode lists the languages in its Swift hash order, which changes from run to run; x86sim sorts them |
  | `en.lproj/nlu.appintents/e45803aaef931ea4e52eb466f77c929c.version` and `nlu.lzfse` | identical, with the build's time as Xcode's (`SOURCE_DATE_EPOCH`) |
  | `fr.lproj/nlu.appintents/d1fbeaa91e521a182a31019d81172405.version` and `nlu.lzfse` | identical, same condition |

  How Xcode trains, as those runs show it: one model per language of the bundle (each `.lproj` but Base, also when
  only the Info.plist strings are localized), with that language's phrases (AppShortcuts.strings, else as written),
  app name (InfoPlist.strings) and enum case titles (Localizable.strings); intent titles stay keys. Each language's
  archive goes to `<lang>.lproj/nlu.appintents/`, named after the MD5 of its own model, and `root.ssu.yaml` holds
  every language's corpus. Without AppShortcuts.xcstrings the French model is `fd3a755397784a5db3150d210afda48c` on
  both sides (a unit test of the patch). A bundle without any `.lproj` keeps the layout of x86sim's Xcode 27 fixtures
  (`Metadata.appintents/nlu/`); how Xcode names a regional or script variant (`en-GB.lproj`) is not measured, so the
  patch says so and leaves those to sweetpad. Two fixes came with it: French phrases with accented letters made
  x86sim's expansion panic ("start byte index 27 is not a char boundary"), and the phrase resources are now read as
  YAML (quoted scalars such as nl's `"h\xE9 Siri"`; blanks around a value dropped, inner ones kept, as Xcode keeps fr's
  "lis les grands titres sur  …").

  ViePlan (French phrases with English translations, two extensions with App Intents) builds this way without
  `APP_SHORTCUTS_ENABLE_FLEXIBLE_MATCHING=NO`: x86sim writes the metadata of the app and of both extensions, and trains
  the app for en and fr (`en.lproj/nlu.appintents/738009e784ff85ae5b315e1f9db35add.version`,
  `fr.lproj/nlu.appintents/d1cb22ac2d9583359d97d0398ad1b32c.version`). The app's extraction is handed its
  extensions' metadata (`--metadata-file-list`); a module takes in other modules' metadata only through an
  `AppIntentsPackage`, which x86sim refuses, and sweetpad's stand-in writes the same with or without them. Against
  sweetpad's metadata for the same app: `outputFlags` 4 instead of 2 for its two `ProvidesDialog` intents, the
  generator, and the order of resolvable input types. ViePlan has no Xcode reference: its code is not published.

  One difference remains, in incremental builds: when a source changes, Swift Build on Linux processes the Info.plist
  again and so trains again, which leaves `root.ssu.yaml` in `Metadata.appintents`. Xcode 26.6 extracts again
  without training again, as its kept app shows: its extraction writes `Metadata.appintents` anew, and the app
  `ios bench run` keeps (after its incremental build) has no `root.ssu.yaml`. The probe `shortcuts.metadata.files`
  shows the difference.
- **TCA's Todos and SyncUps** (swift-composable-architecture 1.26.2) build for iOS 26.5 since 2026-12-09
  (`q1209-26-tca`, against `ref8-ios26`: 2 of 2, Todos 199 s and SyncUps 138 s here against 554 and 575 s on GitHub's
  Mac; imported symbols 0.997 and 0.988 of Xcode's), and still do not for iOS 27.2. SwiftPM picks a package's
  manifest by its own version. Swift 6.4 (Xcode 27.2's, and sweetpad's) reads TCA's `Package.swift` (tools version
  6.4), which depends on swift-issue-reporting 2.1, while TCA's dependencies still bring xctest-dynamic-overlay, whose
  `IssueReporting` targets have the same names: "multiple packages ('swift-issue-reporting', 'xctest-dynamic-overlay')
  declare targets with a conflicting name". Swift 6.3.3 (Xcode 26.6's, the reference) reads `Package@swift-6.1.swift`,
  which asks for xctest-dynamic-overlay 1.13 and no swift-issue-reporting. The iOS 26.5 builds now resolve packages
  with the Swift they compile with: sweetpad runs `swift package dump-package / resolve / dump-pif` with the `swift`
  on its PATH, so the backend puts Swift 6.3.3's there (its `dump-pif` given `--build-system swiftbuild`, 6.4's
  default) and gives Swift Build a PATH without it (`X86SIM_SWBUILD_REAL`: Swift Build finds its toolchain from the
  `swift` on PATH). The workspace's pins are kept but xctest-dynamic-overlay, 1.7.0 -> 1.13.1, which the 6.1 manifest
  requires; Xcode's own choice is not in the reference's log. A second bug hid this: the benchmark builds build-only
  apps without a device, and the backend then took the registered SDK, so an iOS 26 run built the TCA examples with
  Xcode 27.2's SDK and Swift 6.4; it now takes the run's iOS (`run_os`). Whether Xcode 27.2 stops on TCA the same
  way is not measured (no Xcode 27 on GitHub). Their macros (ComposableArchitectureMacros, CasePathsMacros,
  DependenciesMacrosPlugin, PerceptionMacros) are built from swift-syntax as Linux executables and loaded with
  `-load-plugin-executable`. Two differences remain, both measured: Xcode shows 20 warnings of TCA's own package (a
  local package of the workspace: Sendable captures, `withState` deprecations), the Linux build none, because its
  targets are compiled with `-suppress-warnings` as dependencies are; and Xcode's SyncUps (and Countries) are
  instrumented for code coverage (`__llvm_prf_*`, the profile runtime's libc imports), because their schemes' test
  plans gather coverage and Xcode applies that to builds too, which `tool xcodebuild` does not.
  x86sim 0.11.0's `tool xcodebuild` printed no reason for the failure: the log ended at "Building workspace
  ComposableArchitecture with scheme Todos". With `patches/x86sim/standin-package-errors.diff` it prints
  xcodebuild's "xcodebuild: error: Could not resolve package dependencies:" with each reason, and exits 74.

- **Kotlin Multiplatform apps** build too: a script phase running Gradle's `embedAndSignAppleFrameworkForXcode` gets
  orchard's Kotlin/Native for iOS on Linux (`ios kotlin`), and the Kotlin Gradle plugin's own tasks make the framework.
  KotlinKit's static framework has the same machine code as Xcode 26.6's in all 312 objects. Kotlin's symbolicated
  stack traces blocked the app here (Xcode-built too, iOS 26.5 and 27.2): CoreSymbolication made Dyld.framework suspend
  the app's own task. With `patches/x86sim/symbolication-self-suspend.diff` in the translator, KotlinKit's 81 scored
  probes equal Apple's on both runtimes. Details: [kotlin.md](kotlin.md).

orchard's `x86sim` backend calls this for `ios bench run --backend x86sim` without `--prebuilt`.

### Tests

Without `--prebuilt`, `ios bench run --backend x86sim` runs an app's tests the way `xcodebuild test` does:

- `x86sim tool xcodebuild … build-for-testing` builds the test bundles and the XCUITest runner on Linux, into the
  app's DerivedData;
- `x86sim test --xctestrun` runs them on the phone: XCTest and Swift Testing hosted in the app, and XCUITest through
  the UI test runner. XCTest's frameworks come from the user's Xcode.xip;
- the outcomes come from x86sim's `results.json`, under the names orchard reads from xcodebuild's log. An expected
  failure (`XCTExpectFailure`) counts as passed, as XCTest itself reports it.

ProbeKit on iOS 27.2 (iPhone 16 Pro, two runs): **14/14 outcomes match Apple's**, against both Xcode 26.6 on
iOS 26.5 and Xcode on iOS 18.6. That is 11 passed, `testIntentionalFailure` failed with its message, `testSkipped`
skipped, and both UI tests (launch, wait for an element, two taps, read a label) passed. A run takes about 115 s:
about 10 s to build for testing, then about 50 s per test target, mostly installing and launching.

- x86sim 0.11.0's `test` looks for XCTest's frameworks only under `~/.config/swiftpm/swift-sdks`, but the Darwin SDK
  is registered under `~/.swiftpm/swift-sdks`, so the backend passes `--platform`. `X86SIM_XCTEST_PLATFORMS`
  overrides it.
- iOS 27 has no Apple reference, so this comparison crosses iOS versions: outcomes only, not timings. Tests on the
  iOS 26.5 phone have not been run yet.
- `--prebuilt` runs no tests: the Xcode reference keeps the app, not its test bundles.

### GPU on WSL2

WSL2 has no native Vulkan driver for NVIDIA. Mesa's **Dozen** (`dzn`) driver implements Vulkan on Direct3D 12, which
WSL exposes through `/dev/dxg`. orchard builds Mesa 26.1.6 with Dozen into `/opt/mesa-dzn`, and installs nothing
system-wide.

Patches were needed in three places:

- **Dozen**: extended dynamic state, robustness2 null descriptors, Bresenham lines through aliased rasterisation,
  calibrated timestamps and maintenance4 (`patches/mesa/dzn-x86sim.patch`); UNORM colours rounded to nearest, as
  Apple's GPU and lavapipe write them (`patches/mesa/dzn-unorm-round.patch`, below);
- **metal2vulkan and mtlvk**: accept Vulkan 1.2 plus extensions instead of requiring Vulkan 1.3
  (`patches/x86sim/gpu-patches.diff`); synchronise only the mirrored buffers a command buffer reaches
  (`patches/x86sim/gpu-speed.diff`, below); make a pipeline state's pipelines on two finisher threads when the state
  is created, as Metal does, instead of at its first draw on the thread that encodes the frames
  (`patches/x86sim/gpu-finish.diff`: with empty shader caches the boot and an app's first launch waited 0.8-1.1 s for
  pipelines, now 53 ms; with full caches 174-187 ms, now 54-56 ms);
- **x86sim's launcher**: a phone started on the GPU waits for its GPU helper while the helper starts, up to 30 s,
  instead of taking the CPU device after 5 s (`patches/x86sim/gpu-start-wait.diff`). Dozen's first start after its
  files left the page cache took 4.5 s to enumerate the adapters, and at least 4 of 9 GPU boots of one afternoon
  ended on lavapipe; `x86sim gpu` says which one a phone renders on.

**Where the fixed 40 ms per frame went** (measured 2026-12-07 with `MTLVK_TIMING=1`). Dozen cannot import the guest's
memory: WSL's Direct3D 12 answers `E_NOTIMPL` to `OpenExistingHeapFromAddress1`, and WSL has no `/dev/udmabuf`. So mtlvk
keeps a copy of every guest buffer (IOSurfaces included) in GPU-visible memory of its own, a "mirror", and merges the
two copies around command buffers. It merged every mirror of the connection around every command buffer, whatever the
command buffer used: 114 MB during the Fluidity app's animation, compared chunk by chunk twice per command buffer. Per
command buffer, that was 12.7 ms before the commit and 12.0 ms in the completed handler, before the guest heard of the
completion, around 10.4 ms from commit to completion (8.4 ms of it on the GPU). The render server starts a frame only
once the previous frame's GPU work is done (simfb's backpressure: one present in flight), so the screen got 22 to 30
frames per second, whatever was drawn.

Now a command buffer synchronises only the mirrors its commands reach: the buffers it binds or declares with
`useResource`, the buffers under the textures it uses (IOSurface planes), and the surfaces its VRAM render targets are
copied back to. Metal makes only those resources resident, too. During the same animation that is 12.4 MB per command
buffer (the screen's surface): 1.4 ms before the commit, 5.7 ms from commit to completion (4.3 ms on the GPU) and 1.6 ms
after the completion. A present waits 9.6 ms for the GPU instead of 44 ms.

Result (2026-12-07, with all five patches):

- x86sim reports "renders on Microsoft Direct3D12 (NVIDIA GeForce RTX 5070 Ti Laptop GPU) · discrete";
- **frame rate**: as smooth as lavapipe for light frames, 3.6 times faster on a scroll (see Fluidity below);
- **MetalProbe** (the Xcode-built app on iOS 26.5, 2 launches, `gpuperf-26-gpu-metalprobe`): **9 of 9 probes equal
  Apple's** (`ref7b-ios26`), as on lavapipe: both triangles' checksums (a8b79e1b41d2687d, b93f451b979a7ae5), the flat
  triangle's inside pixel 0,128,255, compute, textures, and the MTKView drew in both launches (2 and 16 draws before
  the probe; Apple 21-22). Before, 6 of 9 (`x86sim-26-gpu`): other checksums with the same coverage and centre, the
  inside pixel 0,127,255, and an MTKView that drew nothing in the first launch. With `DZN_UNORM_ROUNDING=false` the
  checksums go back to the old ones. The MTKView can still miss the probe's 0.7 s window in the first launch after
  the phone starts (0 draws in one such launch of the control run); the probe now waits for the first frame and
  records its time as `info.metal.mtkview.firstDrawSeconds`;
- **Screens** (Xcode-built, iOS 26.5, one launch per screen, `gpuperf-26-gpu-screens` against Apple's `ref7-ios26`):
  23 of 24 screenshots at content SSIM 0.9995-1.0 with no differing pixel, the materials screens included; lavapipe
  on the same app (`x86sim-26`): 0.98-1.0, materials-dark 0.79. The 24th, layout-light, showed the home screen
  although the app had appeared; launched again by hand on the same phone it showed the home screen once in two GPU
  launches and never in three CPU launches (otherwise it matches Apple but for the status bar's clock). Not explained
  yet. On iOS 26.5 the GPU also logged "a BGRA8UnormSRGB texture with no storage element on this device" for
  compute writes to sRGB textures and the phone's wallpaper stayed black: fixed since 2026-12-08 (below);
- launch times follow the host's load and translated CPU code more than the renderer.

  A first measurement had the materials screen take 481 s on both paths. That was the detection timeout, not
  rendering: `x86sim wait app` never recognises that full-screen blur as an app page and waited its whole 480 s. The
  backend now starts the screenshots at the app's own appear marker.

Use it with `x86.sh --gpu` (sets `VK_ADD_DRIVER_FILES` to Dozen's ICD and points x86sim at the patched mtlvk).

**GPU by default when Dozen is there? Recommended for iOS 27.x phones, not made.** With these patches the GPU path
is at least as smooth as lavapipe in every fluidity scenario (3.6 times the scroll's frames on screen), MetalProbe
matches Apple 9 of 9 and 23 of 24 Screens shots match Apple's pixels better than lavapipe's. iOS 26.5 phones should
wait for the sRGB storage gap and the layout screen above. The proposal: `ios native` and the benchmark's x86sim
backend start phones as `--gpu` does today (`VK_ADD_DRIVER_FILES`, `MESA_VK_IGNORE_CONFORMANCE_WARNING`,
`X86SIM_MTLVK`) when `/opt/mesa-dzn`'s ICD and an mtlvk with `gpu-speed.diff` both exist, `--cpu` keeps lavapipe, and
the phone's `x86sim gpu` line is checked after it starts. It needs the deployed launcher (`gpu-start-wait.diff`;
without it 4 of 9 GPU boots on a loaded host fell back to lavapipe without a word). What stays different from Apple:
blended draws convert colours with NVIDIA's rounding (on the iOS 27.2 home screen, 98.5 % of the wallpaper's pixels
within 1 of lavapipe's, at most 10 apart), the MTKView's first frames come late in a first launch, and phones booted
while a GPU phone runs share its helper (x86sim's `share_mtlvk`), as CPU phones share lavapipe's.

**iOS 26.5 on the GPU (2026-12-08, Dozen with `patches/mesa/dzn-format-features2.patch`).** The black wallpaper came
from Dozen, a Vulkan 1.2 driver without `VK_KHR_format_feature_flags2`: metal2vulkan then keeps to Vulkan's list of
formats a shader may store without a declared format, which lacks B8G8R8A8_UNORM, so an 8-bit BGRA sRGB texture that
shaders write had no UNORM view to be stored through and the wallpaper's compute writes were refused. The patch
reports VkFormatProperties3 (a format is read and written without a format where Direct3D 12 does typed UAV loads and
stores of it: 46 of 46 storage formats on the RTX 5070 Ti).

- The wallpaper draws: against lavapipe's, SSIM 0.998, 95.4 % of pixels within 2, at most 19 apart.
- MetalProbe 9/9 against `ref8-ios26` (`x86sim-26-gpu5`), both triangles' checksums equal to Apple's.
- On a quiet host (load 1.5-4.6, `x86sim-26-gpu6`), Screens showed 24 of 24 at 0.9995 against `ref9-screens`, the
  materials screens at 0.9998 (the CPU: 0.9993, materials 0.9985). That app was built with Xcode 26.6's SDK, the CPU
  run's with 27.2's.
- Under load (3.7-10.2, `x86sim-26-gpu5`), 5 of 24 launches did not show their screen (3 home screen, 1 black, 1
  alert missing); apps took a median 32 s to appear and 4 never did. The same phone on the CPU right after
  (`x86sim-26-cpu5`): 0 of 24, 11.4 s. In launch cycles of the layout screen on the GPU, 15 of 16 showed it; the one
  miss came with a memory warning that restarted SpringBoard. The CPU path also sometimes ends a launch on the home
  screen (`x86sim-26-aot`: 2 of 13). Why iOS 26.5 launches on the GPU slow down so much under load is not explained:
  iOS 27.2 on the GPU at a similar load showed 24 of 24 with a median of 12.0 s.
- All these iOS 26.5 GPU runs used a simfb that copies a frame again when its late GPU command buffer completes (not
  committed: it did not remove the home-screen launches). The deciding run used the deployed x86sim instead
  (`x86sim-26-gpu-final`: the shared data root, the deployed simfb and launcher, apps built with Xcode 26.6's SDK and
  Swift 6.3.3, host load 4-5, one phone): Screens 24 of 24 shown, 99.9 against `ref9-screens` (lowest `tabs-light`
  0.988, Apple's own blank reference shot), MetalProbe 9/9 against `ref10-ios26`. **Since then `ios native` uses the
  GPU on iOS 26.5 too** when Dozen and the patched mtlvk are installed; `--cpu` keeps lavapipe, for a host busy with
  other phones and builds.
- iOS 27.2 with the same Dozen: Screens unchanged (0.98408 vs 0.98407 with the old library, 24 of 24), MetalProbe 9/9.

Fluidity with the patched Dozen (2 launches per scenario, phone at `nice -n 19`; fps on screen unless noted):

| | 26.5 CPU (`x86sim-26-cpu5-fluid`) | 26.5 GPU (`x86sim-26-gpu5-fluid`) | 27.2 GPU (`x86sim-27-gpu5-fluid`) | 27.2 GPU, 2026-12-07 (old Dozen, not niced) |
|---|---|---|---|---|
| Host load per launch | 5.0-7.1 | 3.5-4.9 | 4.7-13.4 | 7.7-16.1 |
| Scroll | 43.3 | **52.8** (59.6 and 46.0) | 46.7 | 44.1 |
| Animation | 47.7 | 50.4 | 51.8 | 57.9 |
| Core Animation | 60.3 | 57.0 | 53.4 | 59.7 |
| Animation p95 / hitches | 16.9 ms / 3.5 | 25.0 ms / 6.5 (all in the first launch) | 26.1 ms / 8.0 | 16.7 ms / 2.0 |
| Touch to frame, p50 / p95 | 12.2 / 41.5 ms | 12.7 / **22.8 ms** | 13.5 / 46.1 ms | 13.2 / 37.4 ms |
| Launch to first appearance | 14.8 s | 19.9 s | 15.2 s | 20.1 s |

**Fluidity on the GPU, 2026-12-09** (bench/baselines/2026-12-09-fluidity). The harness now reads the phone's frame ring
itself: the intervals between published frames (p95/p99, hitches) and, for a touch, the first published frame that
shows it (touch -> pixel). Where a frame's time went is read from the patched simfb's present trace. On iOS 26.5:

- the scroll's frames on screen were capped by one present in flight: the render server could begin a frame only once
  the previous one's GPU work had completed (7.5 ms on average). Two in flight: 53.7 -> 59.6 frames per second on
  screen, hitches 19 -> 0 per 5 s;
- a frame then waited 14-20 ms between SwapSubmit and the screen: 9.5-11.5 ms to its GPU work's completion (of which
  1.3 ms merging the screen's surface to the GPU for nothing), up to 16.7 ms for a refresh slot of simfb's own 60 Hz
  grid, 1.2 ms in IOSurfaceLock/Unlock and 2.5-3 ms copying 12.6 MB into the ring. Now 5-10 ms;
- touch -> pixel is 25 ms at p50 (the app's own touch -> frame 12 ms, then the render server, the GPU and the publish
  12 ms); at nice -5 for the display path its p95 drops from 61 to 42 ms (72 touches each, alternating rounds). Apple's
  Simulator: touch -> frame 15.2 ms in the same app, plus its display;
- what is left: the render server begins frames at uneven intervals (p95 24-28 ms, in every arm), and phone-wide stalls
  of 0.1-2 s, mostly around app launches and installs, that coincide with the host's memory stalls (swap-ins, direct
  compaction; PSI "full" 3.7-5.5 % over 5 min on this host). Another reclaim policy did not remove them (A/B/A/B
  with two phones, setup step 10);
- iOS 27.2 with the same builds (`fl-27-gpu-deployed`, load 1.7-3.9, against `fl-27-gpu-base` at 7.3-15.8):
  animation 53.5 -> 60.0 frames on screen, hitches 10 -> 0; Core Animation 56.4 -> 59.4, 5.5 -> 0; scroll 47.8 ->
  58.0 in one launch and 28.2 in the other (a 2.65 s stall of the render server itself); touch -> pixel p95
  91.6 -> 44.6 ms. The base and the final runs are not load-matched; the arm-by-arm tables in the baseline are.

**A real SwiftUI app's screens, 2026-12-09** (bench/baselines/2026-12-09-vielift-screens: VieLift, a private app, on
iOS 27.2 with the GPU). The same constant-speed drag (333 pt/s) gets 52-56 frames per second on screen in Apple's
Settings (no hitch) and 20-32 in the app's lists (10-29 hitches per drag); its transitions show 11-26 frames per
second against 37 (push) and 51 (pop) in Settings, after 0.4-1.4 s from tap to first frame (Settings: 0.56-0.86 s).
A Release build is no faster than Debug: the time is in SwiftUI, UIKit and Core Animation, not the app's code; neither
the app's main thread nor backboardd's render thread saturates a core (about 45 % each), so a scrolling frame costs
about 16 ms on each side, one after the other. iOS's Reduce Motion and Reduce Transparency change the scroll by less
than the spread between runs. Two things a device does not have run during these measurements: the accessibility
runtime in the app (x86sim's `snapshot`) and live os_log streaming (6 % of the app's CPU while scrolling).

**Mach IPC: the wake-ups, 2026-12-10** (bench/baselines/2026-12-10-ipc-spin; `x86sim/ipc-reply-spin.diff` and
`scripts/x86sim-ipc-spin.sh`). Where VieLift's scrolling frames went on iOS 27.2 (GPU, one phone, no accessibility
runtime):

- not the render server: it began each frame without waiting (simfb's `begin_wait` 0) and idled ~14 ms per frame;
- not the translator itself: its own code was 2.2 % of the app's host CPU (`perf -t`; x86sim's profiler files native
  library time under "[translator]");
- not the accessibility runtime: it costs 9-12 % of the app's CPU while scrolling (UIKit's scroll notifications), but
  alternated boot by boot (ABBA, fresh boots) it changed the drag's frame rate by less than the spread;
- the app's main thread: ~15 ms of CPU per frame plus ~2.2 ms blocked on darlingserver, just over the 16.7 ms of a
  frame, so most frames missed by a little.

On Darling every Mach trap is an RPC to darlingserver, one thread for the whole phone: `sendmsg` on the thread's
socket, then a blocking `recvmsg`. During a drag VieLift's main thread made ~1,500 a second (60 % `mach_msg`, 23 %
port-set insert / extract around each run-loop wait, 12 % timer arm / cancel, 4 % port deallocate) and backboardd's
render thread ~2,560 (80 % `mach_msg`; `perf` on `sys_enter_sendmsg` with call stacks). A round trip took 40-47 µs at
the median, of which darlingserver's own work was ~8-12 µs. The rest was two wake-ups: darlingserver's thread out of
`epoll_wait` and the caller out of `recvmsg`, each on a vCPU that had halted (tracefs `sched_switch` /
`sched_wakeup` and the raw syscalls of both threads). Both waits now poll before they sleep: darlingserver for up to
100 µs (`dsspin`), the caller for up to 60 µs (`ipcspin`).

Drags in VieLift's main list on one booted phone, the settings changed live between arms (3 constant-speed drag pairs
per arm; frames on screen per second, median of the up / down drags; the VM's CPU over the arm). The first runs used
the prototypes (50 µs / 30 µs):

| darlingserver spin / reply spin | ABBA, first half | ABBA, second half | CPU (cores) |
|---|---|---|---|
| off / off | 40.0 / 41.7 | 36.8 / 37.6 | 2.08-2.29 |
| 50 µs / off | 48.9 / 51.5 | 44.9 / 46.6 | 2.18-2.38 |
| off / 30 µs | 47.4 / 51.5 | 44.1 / 49.1 | 2.05-2.08 |
| 50 µs / 30 µs | 58.9 / 60.5 | 59.6 / 60.5 | 2.32 |

Settings tried next, in one pass: 100 / 60 µs 60.4 / 60.4; 200 / 30 µs 60.5 / 60.5; 50 / 60 µs 56.3 / 60.5;
20 / 15 µs 51.5 / 55.6. darlingserver's side matters most (its wait is the one every call of every process pays);
100 / 60 µs are the defaults. On the home screen at idle the VM used 0.06-0.08 cores with the spins and 0.08-0.12
without: a spin only runs right after a call, and an idle phone makes few.

The final builds (the defaults, from the installer and the patch), ABBA on one boot (`confirm.txt`):

| | off / off | 100 µs / 60 µs |
|---|---|---|
| VieLift drags, up / down (fps on screen) | 37.6 / 41.4 (4 hitches), 39.2 / 40.9 (1) | 56.3 / 60.5, 59.6 / 60.4 (none) |
| Settings drags, up / down | 59.8 / 60.6, 59.8 / 60.5 | 64.6 / 60.5, 64.5 / 58.9 |
| VM CPU during VieLift's drags | 1.84-1.89 cores | 2.50-2.51 cores |
| VieLift main thread's darlingserver round trip, p50 / p90 / mean | 46 / 70 / 48 µs | 2 / 8 / 3.4 µs |
| darlingserver's thread switched in | 11,889 a second | 133 a second |

The CPU rises by a third: 50 % more frames, and the spins themselves. At idle on the home screen the VM used 0.11-0.12
cores without the spins and 0.12 / 0.27 with them (the 0.27 arm overlapped background work; the tuning pass measured
0.06-0.08 with, 0.08-0.12 without).

Transitions (`transitions-ab.txt`, `method/transab.py`): the frames that change most of the screen in the first 350 ms
after the first one (UIKit's push and pop last about that long), and the latency from before the `tap` command to that
first frame; median of 4 per arm, taps through x86sim's snapshot (the accessibility runtime is on in every arm):

| transition | animation fps, off → on | latency, off → on |
|---|---|---|
| Settings: push General | 45.7 → 58.5 | 745 → 688 ms |
| Settings: pop | 50.0 → 61.5 | 506 → 446 ms |
| VieLift: full-screen editor opens | 31.4 → 51.4 | 942 → 886 ms |
| VieLift: editor closes | 28.6 → 41.5 | 818 → 732 ms |
| VieLift: view switch 1 / 2 | 27.1 / 20.0 → 31.4 / 30.0 | 622 / 296 → 594 / 283 ms |

The spins take 30-90 ms off each latency; the rest is not IPC (the `tap` command itself returns in 0.11-0.18 s; then
the event's delivery and the apps' own work).

orchard's `fluidity` corpus app, runs off / on / on / off on the same phone (one launch per scenario each, load
1.4-3.2): it was already at the ceiling without the spins (60 fps in the app, 59-60 on screen, no hitch in the
animation and Core Animation scenarios), and stays there with them. What moves is the main thread's busy time per
frame: animation 3.6-3.7 → 3.2-3.3 ms, scroll 3.3-3.4 → 2.6-2.7 ms, Core Animation 0.6 → 0.2-0.3 ms; the scroll's
frames in the ring 57.2 / 58.4 → 59.4 / 60.0 per second. Touch → pixel (p50 20.1-22.5 ms) and touch → frame (14.0-14.3
ms) do not change beyond the spread.

iOS 26.5 (23F77): the patch applies to its translator as is (the call site's bytes are the same; patched in all 193
processes of a boot) and the darlingserver shim is the same. Apple's Settings, drags on one phone with the arms set
live (`ios26-settings.txt`, the run after a settle): off 47.4 / 49.8 and 43.0 / 41.7 fps; both spins 53.9 / 56.4 and
57.1 / 48.3; darlingserver's alone 58.0 / 58.1 and 57.2 / 56.4; the reply's alone 59.6 / 56.4 and 57.2 / 51.5. The
spins lift 26.5 too, less cleanly than 27.2: the hitches do not drop (1-6 per arm with both, 0-3 without), and a first
run started right after the boot did not separate the arms. Why this phone's Settings drags at 41-50 fps without the
spins where 27.2's runs at 60 is not explained by these runs.

Once the AOT images held their system libraries again (below), the spins were measured again on both
(`recheck-after-aot.txt`, arms ABCDDCBA). iOS 27.2, VieLift: off 40.1 / 42.5 and 39.2 / 41.7, darlingserver's spin
alone 47.4-49.0 / 51.6-52.3, the reply's alone 49.9 / 49.9-53.2, both 58.9 / 60.5 and 59.6 / 60.4: the repaired image
changed nothing in the drags, the spins still do it all. iOS 26.5, Settings: off 53.7-53.9 / 57.3-58.0 (0-1 hitches
per arm), any spin 56.4-59.7 up and 51.5-56.4 down with 2-6 hitches per arm: no gain, more hitches. iOS 26.5 is left
without the spins here: its translator is built without the patch, and `X86SIM_IPCSPIN_SKIP` (the iOS 26 Darling trees)
keeps their darlingserver original. A heavier app than Settings was not measured on 26.5.

Turn either off with `X86SIM_A64_IPCSPIN_US=0` (or `* X86SIM_A64_IPCSPIN_US=0` in the device's `translator.conf`) and
`0` in `$X86SIM_STATE/darlingserver-spin-us` (re-read every second on a running phone; the translator's
`a64-ipcspin-us` in the scratch dir is re-read only by processes that found it at their start), or
`scripts/x86sim-ipc-spin.sh remove`. The calls themselves remain: insert / extract around every run-loop wait and the
timer re-arms could be answered without a round trip, which this work does not do.

**The AOT image's system libraries, 2026-12-10** (bench/baselines/2026-12-10-aot-image; `x86sim/aot-app-heat.diff`).
After the spins, VieLift's process still translated code itself: 3.0 s of it by the end of the confirmation runs, and
the cold launches below spent 2.5 s each. The blocks were not VieLift's own: UIKitCore 24 %, SwiftUICore 17 %, SwiftUI
8 %, CoreFoundation, Foundation and libswiftCore 4-5 % each (the app's `.live` feedback, attributed by address to the
image's chunks). Every one of those libraries had left the AOT image. x86sim's image is shared by every phone of a
runtime and holds two tiers: the system's hot code, and each installed app's code, translated at install. When a new
app found the image full, the launcher evicted the coldest library chunk whatever its heat, and nothing ever evicted
an app; libraries only competed by heat among themselves. Weeks of installs on orchard's test phones left the iOS
27.2 image with 75 app chunks (774 MB, 52 of them from apps never run since) and 43 library chunks (61 MB), UIKitCore,
SwiftUI, SwiftUICore, Foundation, CoreFoundation, QuartzCore, libobjc and libdispatch all out (`composition.txt`).
iOS 26.5's image was the same (69 app chunks, 64 never run, 1086 MB; UIKitCore, SwiftUI and QuartzCore out).

`x86sim aot build --full` rebuilt it in 24 s (7.85M blocks, every library back); then the patched launcher's
`x86sim aot --device <orchard-fl-27's device dir> update` placed the phone's own 9 app chunks (VieLift's 189 MB) in the
room left, evicting nothing. Cold launches (`method/coldlaunch.py`: the app terminated, launched, the frames changing
1000+ rows over the next 10 s; then the translator's own count, SIGUSR1), 3 per state:

| iOS 27.2, spins on | image as installs left it | full build (no app chunks) | + the phone's apps |
|---|---|---|---|
| VieLift: blocks translated by the app itself | 327-329K | 28.5K | 1.1K |
| VieLift: its translation time | 2.5 s | 0.3 s | 0.1 s |
| VieLift: last frame of the launch | 6.45-7.65 s | 3.93-4.79 s | 3.81-4.62 s |
| Settings: blocks translated by the app itself | 375-376K | 2.1K | 1.3-2.1K |
| Settings: its translation time | 2.6-2.9 s | 0.1 s | 0.1 s |
| Settings: last frame of the launch | 5.37-6.10 s | 3.00-3.33 s | 3.00-3.10 s |

The first launch after each fresh boot drew its first frame at 1.1-1.2 s (0.3-0.5 s otherwise; the "before" runs
followed other work, not a boot). VieLift's list drags stay where the spins put them (58.8 / 60.4 and 58.0 / 59.5).

`x86sim/aot-app-heat.diff` makes apps compete by heat both ways: an app chunk evicts only chunks colder than itself
(profile hits per slot byte) and can be evicted like a library, and a full build leaves out the coldest chunks, apps
included (an app no one has run has no heat and goes first). An app that finds no room runs live, as an over-budget
library does: VieLift's own code translated live came to ~27K blocks and 0.2 s above (full build column), against
~300K blocks and 2.2 s for the libraries. What was measured is the state the patch keeps an image in, reached here by
full builds: neither changed branch ran (the images fit, 1572 MB and 538 MB of code), and the iOS 27.2 full build
itself ran on the stock launcher. Without `--device`, a full build leaves out every app chunk (it finds app files only
in the phone it builds for): the other iOS 27.2 test phones' apps run their own code live until they are installed
again or updated with their device.

iOS 26.5 (`ios26/`), the full build by the patched launcher for `orchard-fl-26`'s device (19 s): the image went from
5.04M blocks / 1688 MB of code (69 app chunks, 1086 MB, 64 of them never run) to 3.13M blocks / 538 MB, 1094 library
chunks and the phone's 5 app chunks (4 MB). Its training covers fewer programs (3.1M hot blocks), so UIKitCore, SwiftUI
and SwiftUICore are back truncated to their hot part. Settings' cold launch: 309-313K blocks translated by the app and
2.7-3.0 s → 3.6K and 0.1 s; last frame 5.17-5.98 s → 3.42-3.67 s. Its drags without the IPC spins went from 41.7-49.8
fps to 53.7-58.0 (`ios26/drags-after.txt`, `../2026-12-10-ipc-spin/recheck-after-aot.txt`).

`ios native run` also checks what a phone renders on (`renders_on`): a running phone on the wrong renderer is
restarted, and the device is printed; the display path then runs at nice -5 (`ORCHARD_X86SIM_NICE`).

**Phones started from the web viewer** (its Start button: x86sim serve's hub) get the GPU when the data root's
`x86sim.env` gives the GPU's environment. x86sim passes only the *exported* variables of that file to the programs it
starts, so the lines are `export`s; and the patched mtlvk does not find x86sim's own lavapipe (shipped beside the
installed mtlvk), so its ICD is named too, or a phone set to the CPU would have no Vulkan device at all
(`x86sim gpu set cpu` refuses: "x86Sim's own lavapipe is missing"). This machine's
`/root/x86sim/ios26/root/x86sim.env` (2026-12-09):

```sh
export X86SIM_MTLVK=/root/x86sim/deploy/bin/mtlvk
export VK_ADD_DRIVER_FILES=/opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json:/root/.local/share/x86sim/app/0.11.0/linux/mtlvk/target/lavapipe/lvp_icd.json
export MESA_VK_IGNORE_CONFORMANCE_WARNING=1
```

With it, a phone started from the hub renders on the RTX 5070 Ti through Dozen (`x86sim gpu --json`: "Microsoft
Direct3D12 (NVIDIA GeForce RTX 5070 Ti Laptop GPU) · discrete"), and one set to the CPU on lavapipe ("CPU
(llvmpipe)"). Since every phone of the data root then sees the GPU, orchard's backend sets each phone it starts
explicitly (`x86sim --phone NAME gpu set auto|cpu`): the benchmark keeps the CPU unless the GPU is asked for
(`VK_ADD_DRIVER_FILES` in its own environment, as `ios native` and --gpu runs set it), and a running phone on the other
renderer is restarted.

The display path's nice -5 for phones started from the hub, and for apps started from the home screen: `ios native prio
--watch` keeps every running phone's darlingserver, mtlvk, metalhostd, backboardd and SpringBoard, and every installed
app (an executable under the device's `data/Containers/Bundle/Application/`), at `ORCHARD_X86SIM_NICE`, however the
phone was started. It finds the phones from their render servers (one backboardd per booted phone, whose
`SIMULATOR_HOST_HOME` names the device directory) every 2 s (`--interval`); new threads of a reniced process inherit
its value. Without `--watch` it does one pass. Measured on a phone started with `x86sim start` (2026-12-09, iOS 27.2 on
the GPU): the five processes of the display path (62 threads) at nice -5 on the first pass, then ViePlan within one
pass of its launch; 0.18 s of CPU in 30 s with one phone booted (Python's start included). It needs CAP_SYS_NICE
(root on this WSL host). Run it beside `x86sim serve`, for example as a user service that ends with the session:

```bash
systemd-run --user --unit orchard-display-prio --collect bash -lc '. <orchard checkout>/scripts/env.sh && ios native prio --watch'
```

**Video.** VieLift's intro on iOS 26.5 (1080x2400, 60 fps, H.264 High, one slice, keyframes at frames 0 and 360), with its frame
number drawn in and read from each published frame: the display path keeps up (the render server presents at 60 Hz
throughout and publishes each new video frame within ~7 ms), the decoder does not. As shipped (decode 42.6 fps with
AVAssetReader), AVPlayer shows every other frame (it drops the B-frames) for about a second, then skips to the next
keyframe: the screen holds frame 39-51 for 4.7-4.8 s until frame 360. With 8 slices (decode 64-69 fps) the same
happens at the start (frames 1-75 at half rate, then frame 360 after 4.7 s), and from frame 360 on it plays every frame
at 60 fps (380-503 consecutive). The player's clock runs at 1.0 throughout (item time 1.75, 3.75, 5.75 s at t = 4, 6,
8 s): "the clock advanced 1.6 s in 4 s" was the first 2.4 s before playback starts. The fix is on the decode side (a
faster H.264 decode, ROADMAP), or in the asset (slices, keyframes every second or so).

Where the decode time goes (2026-12-09, `bench/baselines/2026-12-09-video`): Apple's software decoder
(`H264SW.videocodec`) decodes a single-slice frame on one thread, 91 % of it translated decoder code and 3 % the
translator; with 8 slices it spreads over many threads (76 fps). An independent review of the translator found no
slow fallback for the decoder's NEON instructions on this host, and its two cheapest ideas, measured (guest registers
pinned across blocks, conditional side exits), did not beat the defaults (45.3 fps median of 3, against 41.2-44.7).
Its other ideas are worth a few percent each, not the 1.7x this stream needs: a faster decode needs a native decoder.
Plain playback in an `AVPlayerLayer` converts no pixels in the app. Asking for BGRA frames does
(`AVAssetReader`, `AVPlayerItemVideoOutput` with 32BGRA, as custom video renderers do): VideoToolbox's 420f -> BGRA
conversion is FEAT_FP16 vector code, which dynarmic did not translate and x86sim's `fp16.cpp` interpreted. Its
half-precision conversions went through libgcc's soft-float routines, 66 % of the conversion's CPU; since
`patches/x86sim/fp16-convert.diff` (integer conversions, bit for bit the same: all halves, all floats, 801 million
doubles) the BGRA pass ran at 30-36 fps instead of 14. `patches/x86sim/fp16-dynarmic.diff` then has dynarmic
translate the instructions this conversion runs (FADD, FSUB, FMUL, FMAX, FMIN, FCVTZU / FCVTZS, UCVTF / SCVTF; FMLA
inline): eight lanes at a time in binary32 with F16C, the fused multiply-add rounded to odd, and dynarmic's exact FP
library for the lanes where x86 and Arm could differ (tests: every operand pair of the binary operations, every half
for the conversions, 39 million FMLA / FMLS sweep vectors, 31 million random vectors; same results and FPSR). The BGRA pass now runs at
58.1-58.9 fps on iOS 26.5 and 57.0 on 27.2, 96-97 % of it translated code, with identical frame checksums
(bench/baselines/2026-12-09-fp16-dynarmic). FEAT_FP16 comparisons, FDIV, pairwise forms and scalar forms are still
interpreted.

### Fluidity: how smooth it feels (measured 2026-12-07)

The `fluidity` corpus app (method in [BENCHMARKS.md](../BENCHMARKS.md), "Fluidity") measures frame pacing with
animations enabled, and touch latency, the same way on both sides: the app records its own display-link frames and
touches, the harness computes the metrics.

- **Apple** (`ref-fluid2-ios26`, run 47710479399): Xcode 26.6, iOS 26.5 Simulator on GitHub's `macos-26` (Apple M1
  virtual machine, 3 vCPUs). Taps are mouse clicks in Simulator.app (CoreGraphics; the image grants the permission).
- **x86sim** (`fluid-x86sim-27b`): the same app built on Linux with Apple's iOS 27.2 SDK, on an iPhone 16 Pro phone of
  its own, iOS 27.2, rendering on the CPU (lavapipe). Taps are `x86sim tap`.

Medians of 3 launches per scenario. The Linux host was shared with up to five other phones and Swift / Kotlin builds
(load 15-40 on 20 threads, swap in use; one launch at load 82 failed to start), and the x86sim results follow that
load more than anything else. The last column is, for each scenario, the launch that ran at the lowest load (14.6-19.8),
from this run or the first one (`fluid-x86sim-27`).

| | Apple iOS 26.5 Simulator | x86sim 27.2 CPU, median | x86sim 27.2 CPU, quietest launch |
|---|---|---|---|
| **Animation** (SwiftUI, every frame): fps in the app | 60.0 | 46.8 | 59.6 |
| frames the display delivered per second | — | 39.5 | 56.4 |
| frame time p95 / p99 (ms) | 16.7 / 16.7 | 41.2 / 43.2 | 16.7 / 16.7 |
| hitches in 5 s / longest frame (ms) | 0 / 16.7 | 27 / 61.9 | 1 / 40.0 |
| main thread busy per frame (ms) | 2.75 | 17.5 | 9.6 |
| **Core Animation** (render server only): fps in the app | 60.0 | 60.0 | 60.0 |
| frames the display delivered per second | — | 55.0 | 59.0 |
| render server's wait for the GPU per frame (ms) | — | 9.1 | 9.4 |
| **Scroll** (500-row table, 1200 pt/s): fps in the app | 60.0 | 55.8 | 59.6 |
| frames the display delivered per second | — | 19.8 | 31.2 |
| hitches in 5 s / longest frame (ms) | 0 / 16.7 | 8 / 195.8 | 0 / 33.3 |
| main thread busy per frame (ms) | 1.31 | 11.0 | 7.6 |
| render server's wait for the GPU per frame (ms) | — | 33.7 | 26.0 |
| **Input**: touch → next frame, p50 / p95 (ms) | 15.2 / 16.0 | 13.1 / 48.0 | 12.2 / 31.1 |
| touch → Core Animation commit, p50 (ms) | 0.92 | 8.3 | 5.0 |
| HID event → touch delivered, p50 (ms) | 12.1 | 44.3 | 33.1 |
| harness tap command → touch, p50 (ms) | 56.2 | 98.8 | 120.5 |
| **Launch** to first appearance (s) | 1.8 | 38.9 | 31.6 |

**CPU or GPU** (fluidity benchmark, 2 launches per scenario, on one phone of its own, `orchard-gpuperf-iphone16pro-27`,
iOS 27.2, the same Linux-built app; each run starts the phone in its mode, and the helper it rendered through was
checked after the run). GPU before: `gpu-patches.diff` and `dzn-x86sim.patch` only (`gpuperf-fluid-27-gpu-before2`,
load 5-15). GPU after: plus `gpu-speed.diff`, `dzn-unorm-round.patch` and `gpu-start-wait.diff`
(`gpuperf-fluid-27-gpu-final`, load 7-21). CPU: lavapipe (`gpuperf-fluid-27-cpu`, load 6-26):

| | Apple iOS 26.5 Simulator | x86sim CPU (lavapipe) | x86sim GPU before | x86sim GPU after |
|---|---|---|---|---|
| **Animation**: fps in the app / frames on screen | 60.0 / — | 59.3 / 57.6 | 33.8 / 29.8 | 58.9 / 57.9 |
| frame time p95 (ms) / hitches in 5 s | 16.7 / 0 | 16.7 / 1 | 50.0 / 60.5 | 16.7 / 2 |
| main thread busy per frame (ms) | 2.75 | 8.9 | 24.5 | 6.4 |
| render server's wait for the GPU per frame (ms) | — | 12.0 | 35.4 | 11.4 |
| **Core Animation**: frames on screen / GPU wait (ms) | — | 49.5 / 15.5 | 32.3 / 30.6 | 59.7 / 13.4 |
| **Scroll**: fps in the app / frames on screen | 60.0 / — | 53.3 / 12.1 | 59.2 / 24.3 | 59.3 / 44.2 |
| longest frame (ms) / GPU wait per frame (ms) | 16.7 / — | 122.4 / 52.6 | 78.2 / 35.5 | 42.3 / 16.9 |
| **Input**: touch → next frame p50 / p95 (ms) | 15.2 / 16.0 | 12.9 / 42.7 | 13.5 / 37.0 | 13.2 / 37.4 |
| **Launch** to first appearance (s) | 3.0 | 14.9 | 11.7 | 20.1 |

Before the fix every frame waited 30-36 ms for the GPU, whatever it drew (the 13-layer Core Animation spin
included), and the screen got about 30 frames per second; the app's main thread stayed awake 24 ms per frame, blocked
on that path. After it the GPU is as smooth as lavapipe for the light scenarios and 3.6 times faster on the scroll,
where lavapipe redraws a moving 1206 × 2622 frame on the CPU. The scroll does not reach 60 frames per second on screen
yet: each frame still waits 15-18 ms (per command buffer, 9 ms from commit to completion, 7.4 ms of it on the GPU,
plus 1.2 ms of mirror merges before and 1.5 ms after), and the render server starts a frame only once the previous
one is done. Launch times follow the host's load more than the renderer (9-35 s per launch in these three runs).

With `gpu-speed.diff` alone (the same phone, 30 s launches, the display counted over 10 s of each, load 8-15,
`/root/work/gpuperf/m-base-gpu` and `m-touch-gpu`): frames on screen 22 → 59 (animation) and 24 → 59 (Core
Animation), the render server's wait for the GPU 44.1 → 9.6 and 41.5 → 14.3 ms; the scroll reached 52 frames per
second with a 12.2 ms wait (its count before the fix came back empty).

**iOS 26.5, the same version as Apple's side** (`fluid-x86sim-26`: orchard's iOS 26.5 port, CPU, 2 launches per
scenario at load 13-23, the same Linux-built app):

| | Apple iOS 26.5 Simulator | x86sim iOS 26.5, CPU |
|---|---|---|
| Animation: fps in the app / frames on screen | 60.0 / — | 58.6 / 58.2 |
| hitches in 5 s / main thread busy per frame (ms) | 0 / 2.75 | 2 / 10.0 |
| Core Animation: fps in the app / frames on screen | 60.0 / — | 57.9 / 59.0 |
| Scroll: fps in the app / frames on screen | 60.0 / — | 54.3 / 29.1 |
| Launch to first appearance (s) | 1.8 | 17.0 |

At that load iOS 26.5 is as close to Apple's frame rate as the quietest iOS 27.2 launches, and the scroll is capped by
lavapipe in the same way (29 frames per second on screen, a 40 ms wait per frame). Two measurements are missing: the
display counter returned nothing in the first launch of two scenarios, and the second scroll's 1.9 frames per second
on screen is left out because the phone's touchscreen was re-created during it (below). No touch reached the app:
the phone was booted before taps were fixed on orchard's iOS 26.5 root (the touchscreen was attached to a display
iOS 26.5 does not know), and re-creating it on the running phone did not help. Input latency is measured on 27.2.

In the first run (`fluid-x86sim-27`, load 16-17 for its input launches) the input path was faster than in the second:
tap command → touch 40 ms, HID event → touch 21 ms, touch → commit 4.6 ms.

How to read it:

- **On x86sim, the app's fps is not what the screen shows.** The display link keeps ticking at 60 Hz while the render
  server (backboardd, translated, drawing through Metal on lavapipe) falls behind; `x86sim fps` counts the frames that
  reach the screen. Apple's Simulator has no such counter; its render server draws on the Mac's GPU.
- **First launches are slower.** The first launch of a scenario after the phone starts is the worst one (scroll: 8.3
  and 9.4 frames per second on screen in the first launches of two runs, 20-31 afterwards): the render server and the
  app run code for the first time.
- **Touch → next frame is similar (12-23 ms against 15 ms)** because both runtimes call the next display-link callback
  within a frame. What differs is before it (the touch reaches the app later) and after it (whether the render server
  shows that frame: see the display rate).

What limits smoothness, with the evidence (`x86sim profile`, `x86sim ps`, `top` and `x86sim fps` during each scenario,
`/root/work/fluid/diag-cpu`, load 24-34):

1. **Compositing on the CPU caps scrolling at 20-31 frames per second on screen.** The app produces 56-60 frames per
   second, but the render server hands only 19.6-35 per second to Metal, and each one waits 26-38 ms for lavapipe: a
   1206 × 2622 frame whose content moves is redrawn on the CPU. During the scroll, the CPU renderer (`mtlvk`, shared by
   every phone on the CPU) went from 1.5 to 2.5 cores. Core Animation's spin of small layers waits 6-10 ms per frame
   and reaches 54-59 frames per second.
2. **Translated main-thread work caps SwiftUI animation.** The app's main thread needs 9.6 ms per frame at load 18 and
   17-25 ms under contention, against 2.75 ms on Apple's M1 (3.5× to 9×). Above 16.7 ms a frame is missed: 27 hitches
   in 5 s at the median. The profile of 5 s of animation: 95 % translated guest code (SwiftUI's AttributeGraph update
   31 %, `objc_msgSend` 4 %), 2.6 % the translator itself, 2.1 % native libraries. It is the speed of translated code,
   not translation. In the scroll, `objc_msgSend` alone is 15 % of the app's CPU.
3. **The render server is translated too.** backboardd took 1.26-1.34 s of CPU per 5 s (25-27 % of a core) in both
   scenarios: 10-18 % in native `memmove` (frame copies), 6-7 % in the translator, the rest translated Core Animation
   (layer preparation, hit-test tree).
4. **The pre-translated code does not fit.** At each install: "hot set wants 2327 MB, slab holds 1736 MB: kept
   7239691 of 11762566 hot blocks". 38 % of the hot code is translated at run time, which is what slows first launches
   (29-45 s to the first appearance, against 1.8 s) and first scrolls.
5. **A shared host.** Every phone on the CPU renders through one `mtlvk` process, so phones compete for lavapipe as
   well as for cores; the quietest launches were close to Apple's for animation (59.6 fps, 56.4 on screen).

Next steps, in the order they should help:

1. **The scroll's last 15-18 ms on the GPU** (done: the fixed 40 ms per frame, see GPU on WSL2). Each scroll frame
   still waits for 7.4 ms of GPU time and 2.7 ms of mirror merges, one frame at a time (simfb lets one present wait
   for the GPU). Two frames in flight (`SIMFB_MAX_INFLIGHT=2`) and fewer copies on the GPU side should take it to
   60; neither is measured yet (where a device's linear images cannot hold a texture over a buffer, metal2vulkan copies
   it into an image of its own at each submission that uses it).
2. **Fewer pixels for lavapipe.** `x86sim fidelity fast` draws the 3x iPhone at 2x (44 % of the pixels) and turns on
   Reduce Transparency and Reduce Motion; the scroll is pixel-bound, so it should gain the most. The fluidity app can
   measure it as it stands (it applies at the phone's next start).
3. **One phone on a quiet host.** Every CPU phone renders through one shared `mtlvk` process; at the lowest load the
   animation ran at 59.6 fps (56.4 on screen), as on Apple's Simulator.
4. **A pre-translated image that holds the hot code.** "hot set wants 2327-2454 MB, slab holds 1736 MB": raising the
   slab, or pre-translating the app's frameworks (SwiftUI, AttributeGraph, UIKit), should shorten launches (29-45 s
   against 1.8 s) and the first-use stutters.
5. **Translator fast paths for what the profiles show**: `objc_msgSend` (4 % of the app's CPU in SwiftUI, 15 % in the
   table scroll) and SwiftUI's AttributeGraph update; and in backboardd, the native `memmove` of frames (10-18 % of
   its CPU) that a shared surface could avoid.
6. **Measure what reaches the screen for a touch.** The app sees the touch 13-44 ms after its HID event (Apple: 12 ms)
   and the next frame within one frame, but the screen shows only the frames the render server delivers; x86sim's
   frame ring has the timestamps to measure tap → pixels directly.

## Setting it up (this machine's recipe)

**Since 2026-12-25, `scripts/x86sim-v020.sh`** sets up x86Sim 0.20 for both iOS versions, GPU included ("x86Sim 0.20"
below). It needs the developer tools, the runtimes and Xcode.xip of steps 2 to 4, and copies the runtimes from the
installed data root. The rest is the 0.11.0 install, kept as `x26` / `x27`.

1. **x86sim 0.11.0**: download the AppImage from the project's releases and check it against `SHA256SUMS`. Run it with
   `APPIMAGE_EXTRACT_AND_RUN=1`, because WSL lacks FUSE.
2. **Developer tools**: run `x86sim dev setup swift`, which installs Swift 6.4 for x86sim's build tools, then
   `apt install` the libraries it asks for. Keep x86sim's Swift first on PATH, ahead of any other Swift in
   `/usr/local/bin`.
3. **iOS 27.2**: `x86sim runtime fetch 24B8117`. Decrypting it needs `ipsw` on PATH.
4. **Xcode.xip**: download Xcode 27.2 from developer.apple.com (free Apple ID, sign-in by the user), then run
   `x86sim dev setup sdk --xip Xcode_27.2.xip`. This provides `CoreSimulatorBridge` and `SimulatorHID`, needed to
   install apps and send input, and the iOS SDK for Linux builds. Optionally, Xcode 26.6's SDK for the iOS 26.5
   phone: `scripts/x86sim-sdk-beside.py Xcode_26.6_Universal.xip`, then `ORCHARD_X86SIM_SDK=26.5
   ORCHARD_X86SIM_SWIFT=/opt/swift-6.3.3` (see "Builds on Linux with Apple's SDK").
5. **iOS 26.5** (orchard's port; x86sim 0.11.0 only accepts 27.x):
   - build x86sim's launcher and `libarm64jit` from source with `patches/x86sim/ios26-patches.diff`
     (`runtimefetch` accepts 26.x; translator fixes for the 26.5 runtime);
   - `x86sim runtime fetch 23F77`;
   - iOS 26.5's simulator runtime ships no dyld shared cache, so build it with **Apple's own**
     `update_dyld_sim_shared_cache` from that runtime, run under x86sim's translator on the 27.2 runtime
     (`tools/simcache` in the patched tree);
   - run the iOS 26.5 phone through a wrapper that points `X86SIM_ROOT` / `X86SIM_PREFIX` at the private tree and turns
     off automatic AOT runs.

   `patches/x86sim/ios26-fidelity.diff` adds the launch-environment fixes from the fidelity work.
6. **GPU (optional)**: build Mesa with `-Dvulkan-drivers=microsoft-experimental -Dplatforms=x11,wayland` and the Dozen
   patches (`dzn-x86sim.patch`, then `dzn-unorm-round.patch`), then build mtlvk with `patches/x86sim/gpu-patches.diff`
   and `gpu-speed.diff`. The deployed launcher of step 8 has `gpu-start-wait.diff`.
7. **Metal shaders in Linux builds (optional)**: in an x86sim checkout, run `python3 build/metal-toolchain.py fetch`.
   It downloads Apple's public Metal toolchain (about 840 MB, no Apple ID) and needs a MacOSX.sdk under `sdks/`,
   taken from the Xcode.xip setup. Then set `ORCHARD_X86SIM_METAL=<checkout>/build/linux-metal.sh`.
8. **One patched launcher for builds and phones**: `scripts/x86sim-deploy.sh` builds the launcher with every orchard
   patch that touches it (order in [patches/README.md](../patches/README.md)), installs it as
   `~/x86sim/deploy/bin/x86sim` by a rename and writes the wrapper `~/x86sim/deploy/x86sim`. With
   `X86SIM_DEPLOY_ROOT=<private data root>` it also makes that root's `tools/launcher/target/release/x86sim` a link to
   the new launcher: x86sim's own wrappers (the App Intents tool lines, xcode-select) run that path, which is otherwise
   the installed, unpatched launcher. On this machine the iOS 26.5 and 27.x wrappers (`x26`, `x27`) and their data
   root `/root/x86sim/ios26/root` use it (deployed 2026-12-07). The Shortcuts corpus app built through the deployed
   wrapper, through `x27` and through `ios native run` gives the same App Intents files as before, byte for byte.
9. **orchard**: point it at the x86sim command with `ORCHARD_X86SIM=<AppImage or wrapper>` (without it: the deployed
   wrapper of step 8 when it exists, then `x86sim` on PATH, then the AppImage), then run:

   ```bash
   ios bench run --backend x86sim --os 26 --prebuilt bench/results/<Xcode reference run>   # Xcode-built apps
   ios bench run --backend x86sim --os 26                                                # built on Linux
   ios bench compare bench/results/<x86sim run> --reference bench/results/<Xcode reference run>
   ```
10. **WSL memory, for several phones at once**: give WSL enough memory in `.wslconfig` (24 GB here). With five phones
    running, writes to the Windows drive (`/mnt/c`, a 9p mount) failed with ENOMEM: the kernel found no contiguous
    buffer ("page allocation failure: order:7" in `p9_tag_alloc`), and a benchmark lost an app's results. orchard now
    retries such writes and keeps screenshots on the Linux filesystem first; this machine also keeps 1 GB free and
    compacts memory proactively, in `/etc/sysctl.d/90-orchard-wsl.conf` (applied at boot by systemd):

    ```
    vm.min_free_kbytes = 1048576
    vm.compaction_proactiveness = 100
    ```

    A lower swappiness (10), the kernel's default compaction (20) and no watermark boost were measured against these
    under two phones' load (A/B/A/B, `bench/baselines/2026-12-09-fluidity`, "WSL memory settings"): no difference
    beyond the first round (8 against 7 hitches, 57.9 against 58.3 fps on screen in the second pair; frame gaps of
    0.1-0.46 s under both), so the settings above stay.

## x86Sim 0.20 (upstream, set up 2026-12-25)

Upstream released v0.20.0 on 2026-12-25. It runs iOS 26.x by itself (it builds the missing dyld cache at the first
phone), renders through Dozen on WSL2, and holds most of what this tree's patches brought. `scripts/x86sim-v020.sh`
sets it up beside the 0.11.0 install without touching it:

- **x020** (`/root/x86sim/x020`) runs the extracted AppImage with `X86SIM_DATA=/root/x86sim/v020/data` and
  `X86SIM_CACHE=/root/x86sim/v020/cache`. `scripts/x86sim-v020.sh default` makes it the x86sim that `ios native` and
  `ios bench` use; `rollback` puts the previous one back.
- **Two fixes are built into it**, for faults the release has on this machine
  ([patches/README.md](../patches/README.md)): without `v020-dyld-sim-padding.diff` no iOS 26.5 process starts, and
  without `v020-mtlvk-discrete-copyback.diff` the phone's screen stands still on the RTX.
- **Dozen** is x86Sim's own branch (`x86sim/mesa`, `x86sim`), built without a window system. mtlvk also asks for
  `VK_KHR_surface`, so the data root's `x86sim.env` names x86Sim's lavapipe after Dozen in `VK_ADD_DRIVER_FILES`.
- **The runtimes are copies**: a launcher writes into its runtime (each phone's LaunchAngels folder, iOS 26's cache).
- **orchard** reads the version from the wrapper's data root. From 0.18 on it sets no graphics driver or mtlvk of its
  own: `x86sim.env` and the phone's own setting (`x86sim gpu set`) decide, and "auto" takes the RTX.

- **Linux builds** work with it: ProbeKit, Screens, DataKit and MetalProbe built with `x86sim tool xcodebuild` of 0.20
  run on iOS 26.5, with 14/14 of ProbeKit's test outcomes as Xcode's (`v020-26-linux`, `v020-26-linux2`). x020 has a
  dev home of its own (`X86SIM_DEV_HOME=/root/x86sim/v020/dev`, Swift by link): each x86sim rewrites its tool wrappers
  with its own path on every build, so 0.11.0 and 0.20 sharing one would run each other's tools.
- **Memory**: a phone is limited to 12 GB, page cache included; `X86SIM_MEM_MAX=6G` was enough for one app at a time.
  The aot step runs on 3 processors with at most 6 GB (`AOT_CPUS`, `MEM`).

What the second fix changes, same phone (iPhone 16 Pro, iOS 27.2), Fluidity's scrolling table, `x86sim fps 5` twice:

| mtlvk | Frames on the screen in 5 s | Command buffers over the limit in `mtlvk.log` | Home screen after |
|---|---|---|---|
| v0.20.0's | 0 and 0 | 72, the worst 15.1 s | 21.4 s |
| v0.20.0 + the fix | 277 and 279 | 0 | 14.4 s |
| upstream main `02a0b917` + the fix | 277 and 288 | 0 | 13.1 s |

Fluidity as Xcode built it, two runs per scenario (means), one phone at a time, all on the RTX. "App" is the app's own
count, "screen" the frames the phone published:

| | iOS 26.5, 0.11.0 | iOS 26.5, 0.20 | iOS 27.2, 0.20 |
|---|---|---|---|
| Animation: app / screen (fps) | 59.9 / 53.1 | 58.6 / 56.1 | 59.9 / 59.7 |
| Core Animation: app / screen | 60.0 / 58.8 | 60.0 / 58.5 | 59.9 / 60.0 |
| Scroll: app / screen | 58.5 / 53.7 | 60.0 / 51.2 | 59.8 / 57.6 |
| Scroll: long gaps on the screen per run | 8.5 | 13 | 5.5 |
| Touch to pixel, median / p95 | 25.5 / 39.8 ms | 22.7 / 39.0 ms | 16.1 / 18.2 ms |
| Launch to first appearance | 16-38 s | 2.7-4.7 s | 0.9-1.5 s |

On iOS 26.5 the screen itself is not smoother than on 0.11.0. Two runs are few: the difference between the runs of one
column reaches 17 fps on the screen. 0.11.0's 16-38 s launches are not typical of it: the corpus apps below took 2-4 s
there, so read the launch row as this phone's state that day, not as the version's gain.

iOS 27.2 on 0.11.0 was measured once more only by the app's count: 58.6-60.0 fps, and 20-40 s per run against 8-9 s on
0.20.

The corpus's Xcode-built apps (`--prebuilt`, one iPhone 16 Pro per iOS version, against Xcode 26.6 on iOS 26.5):

| Score | iOS 26.5, 0.11.0 | iOS 26.5, 0.20 | iOS 27.2, 0.11.0 | iOS 27.2, 0.20 |
|---|---|---|---|---|
| Framework compatibility (`ref8-ios26`) | 99.7 | 99.7 | 97.1 | 98.5 |
| Rendering, Screens (`ref9-screens`) | 99.9 | 99.9 | 98.4 | 98.4 |
| Runs reproducible without a crash | 100 | 100 | 100 | 100 |

(0.11.0: `q1209-26-gpu-b` and `q1209-27-gpu`, Linux builds. 0.20: `v020-26-quiet` and `v020-27-quiet`, 10 apps. iOS 27
has no Apple reference of its own, so part of its difference is iOS 27 itself.) On iOS 26.5 the ten apps appear 2.2 s
after their launch on average, 2.8 s on 0.11.0; nine of ten are faster. Each app's peak resident memory is about
150 MB higher (probes: 616-754 MB against 477-600 MB). The performance score is not comparable with the earlier runs:
it has no builds here, and its calibration used another compiler.

## x86Sim 0.17 (upstream, set up 2026-12-17)

Superseded by 0.20 above. Kept as a record.

Most of this tree's x86sim work is now in upstream's hands (patches/README.md, "Upstream status"), and upstream
released v0.17.0 on 2026-12-17, 915 commits after the `0387084b` the patches above apply to. `scripts/x86sim-v017.sh`
sets it up beside x27 without touching it:

- **x017** (`/root/x86sim/x017`) runs the extracted v0.17.0 AppImage with `X86SIM_DATA=/root/x86sim/v017/data` and
  `X86SIM_CACHE=/root/x86sim/v017/cache`. It never reads or writes `~/.local/share/x86sim` or `~/.cache/x86sim`.
  Darling runs in userns mode from `data/app/0.17.0` (no `/opt/x86sim`, no password).
- **The runtime is a copy** (27 GB, `data/runtimes/ios-27.2-24B8117-arm64`), not a link: the launcher writes each
  phone's LaunchAngels folder into its runtime, and `device prune` on one data root would remove the other's.
- **The launcher and libarm64jit** are built from `orchard/v0.17.0` (aristidew1/x86sim: v0.17.0 + the commits of
  x86sim#683-#691) on dynarmic `orchard/v0.17.0-fp16` (79dd6767 + x86sim/dynarmic#13). The release's own are kept
  as `*.release` beside them.
- **Phone**: `orchard-v017`, an iPhone 16 Pro on iOS 27.2. Its full AOT image built in 24 s (1100 chunks, 1729 MB of
  code). The first cold boot reached the home screen in 103 s and a warm boot in 18-48 s. VieLift (the 2026-12-16
  build, `ef0b390`) installs and runs, and draws its welcome screen and onboarding as on x27.

**GPU: on the RTX, with `patches/mesa/dzn-x86sim-v017.patch`** (2026-12-17). 0.17's metal2vulkan has a higher floor
than this tree's patched mtlvk. This tree's Dozen (`/opt/mesa-dzn`) lacks `shaderInt8` and `storageBuffer8BitAccess`.
x86Sim's own (`x86sim/mesa`, branch `x86sim`, run with `dzn_enable_8bit_loads_stores=true`) has those, and the
script builds it into `v017/mesa/install` with three fixes:

1. **GPU upload heaps.** Dozen offered a discrete GPU no `DEVICE_LOCAL | HOST_VISIBLE | HOST_COHERENT` memory, the
   floor's last item. A custom D3D12 heap in VRAM cannot be CPU-visible; a `D3D12_HEAP_TYPE_GPU_UPLOAD` heap
   (resizable BAR) can. The patch adds that memory type where `OPTIONS16.GPUUploadHeapSupported`: the RTX 5070 Ti
   has it through WSL and is then above the floor.
2. **No pipeline-state disk cache on NVIDIA.** The fork keeps the driver's compiled pipelines on disk
   (`0f25e27`). NVIDIA's WSL driver (`libnvwgf2umx.so`) aborts with a double free in
   `ID3D12PipelineState::GetCachedBlob` on the first pipeline (core dump, `dzn_pipeline.c:267`). The cache is off
   for vendor `0x10de` unless `DZN_PSO_CACHE=1`; `DZN_PSO_CACHE=0` turns it off everywhere.
3. **Vulkan 1.3's generic layouts** (`READ_ONLY_OPTIMAL`, `ATTACHMENT_OPTIMAL`) in `dzn_image_layout_to_state`.
   metal2vulkan uses a layout that function did not know. Its `default:` was an `UNREACHABLE`: an assertion
   with asserts on, undefined behaviour in a release build. Unknown layouts now get `COMMON`, with one log line.

With these, `orchard-v017` on the RTX (`x017 --phone orchard-v017 gpu set nvidia`) boots to a clean home screen,
SpringBoard answers 20 s after a warm start, and VieLift draws its welcome screen and onboarding with sharp text. No
mtlvk restart, device removal or abort was seen over a boot, VieLift and Settings. Frame rates have not been measured
yet: `x86sim fps` printed nothing during scrolling.

**`auto` picks the Intel iGPU** (both Dozen devices are above the floor). Before the patch's third fix, SpringBoard
and VieLift drew there with corrupted glyphs and icons, different ones each boot. D3D12 also removed the device
repeatedly ("D3D12: Removing Device", then failed allocations), more often with `MTLVK_MIRROR_ALL=1`, whose boot
stayed black. Those boots mirrored every buffer: WSL's kernel has no udmabuf (`CONFIG_UDMABUF` unset), and Dozen
imports no host memory. The iGPU has not been tried with the third fix. Whether that undefined behaviour caused the
corruption is not known, so phones are given the RTX by name.

x27 keeps the RTX through this tree's mtlvk patches (gpu-patches, gpu-speed, gpu-copyback, gpu-finish: listed in
x86sim#693).

## Everyday use: `ios native`

```bash
export ORCHARD_X86SIM=/root/x86sim/x020                          # not needed after `scripts/x86sim-v020.sh default`
ios native run -project MyApp.xcodeproj -scheme MyApp --os 26    # Linux build with Apple's SDK, phone, install, launch
ios native run --app MyApp.app --os 27 --console                 # an app built elsewhere; follow its output
ios native x screenshot shot.png                                 # any x86sim command on the same phone
ios native x logs com.example.MyApp --follow
ios native x ui appearance dark
ios native stop
```

- The phone is `orchard-<model>-<os>`: by default `orchard-iphone16pro-26`, on the newest installed runtime of that iOS
  version.
- `--gpu` asks for the GPU. Since x86sim 0.18 that is x86sim's own setting for the phone; before, the Vulkan driver named
  by `ORCHARD_X86SIM_GPU_ICD` and, optionally, the patched mtlvk named by `ORCHARD_X86SIM_MTLVK`.
- `x86sim serve` shows the phones in a browser at `http://127.0.0.1:7380`; WSL forwards it to Windows.

### The browser viewer (`x86sim serve`)

The viewer used to ask for its canvas's width at Medium / 30 fps and OpenH264 encoded it on one core: a 480-640 px
picture, 1-1.5 Mbit/s, 28-40 ms from the phone's present to the canvas, a slightly blurred screen. With
`patches/x86sim/serve-quality.diff` (2026-12-09), on 127.0.0.1 it is High at 60 fps: the frame goes out at the phone's
own 1206x2622, converted to NV12 on the CPU (4 threads, 1.4 ms) and encoded by NVENC on the RTX 5070 Ti (the NVIDIA
driver's `libcuda.so.1` / `libnvidia-encode.so.1` opened at run time, also under WSL2), and the page scales it to its
on-screen size (CSS size x devicePixelRatio) with the browser's high-quality filter. A still screen gets one sharper
re-encode after 250 ms. Medium and Low (bit rate with a ceiling) remain the defaults for other hosts; OpenH264 remains
where there is no NVENC (`X86SIM_NVENC=0` forces it); the stream says "no frame reordering", without which Chromium
did not show a still screen's first frame. Measured on an iPhone 16 Pro on iOS 27.2 (GPU), the canvas against
`x86sim screenshot` at the canvas's size:

| | Built-in pane, before | after | Edge, before | after |
|---|---|---|---|---|
| Stream | OpenH264 Baseline 640x1390 | NVENC High 1206x2622 | OpenH264 Baseline 480x1042 | NVENC High 1206x2622 |
| Frames drawn per second (the phone drawing 60) | 30 | 60 | 30 | 60 |
| Phone's present to drawn, median | 40 ms | 15 ms | 28 ms | 9-10 ms |
| Input to changed pixels, median | 100-116 ms | 60-76 ms | 96-170 ms | 63-70 ms |
| SSIM (text area) / PSNR | 0.968 (0.960) / 35.2 dB | 0.986 (0.983) / 41.5 dB | 0.963 (0.945) / 34.4 dB | 0.986 (0.984) / 39.4 dB |

About 50-55 ms of the input-to-pixels time is the phone's own, from the input to its present (its frame ring, no
viewer). The stream costs 26 % of a core plus 24-27 % of the GPU's encoder (the old one: 37-53 % of a core for a
smaller, 30 fps picture). NVENC takes 4-5 ms per frame at normal GPU clocks and 12-14 ms when Windows lowers the
GPU's memory clock (NVIDIA's "Prefer maximum performance" may keep it up; not changed). A page left open on a phone
that is off no longer spins a core. The panel's "Buffers: Copied (udmabuf unavailable)" is the phone's GPU path
(mtlvk copies GPU buffers: about 3 ms of CPU per command buffer), not the stream. Measuring tools: `bench/viewer/`
(`edge.mjs` + `probe.js` in a browser, `phonelat.py`, `grab.py`, `cmp.sh`).

## Known limits

- **Speed**: translated code runs several times slower than native. The first boot of a runtime takes minutes,
  launches take seconds, and the blur-heavy materials screen takes minutes. The backend allows 4× the Mac timeouts
  and waits for the app's frame before taking screenshots.
- **Tests**: runs with `--prebuilt` run no tests (Linux builds do: 14/14 outcomes as Xcode's on iOS 26.5, above).
- **iOS 27 has no Apple reference yet**, so iOS 27.2 results are labelled as unreferenced. GitHub's `xcode-27` image
  (Xcode 27.2, iOS 27.2 Simulator) can now make one with the reference workflow; it has not been run.
- **Metal shaders in Linux builds**: a `darlingserver` that a build cannot enter in a shared Metal prefix fails
  `CompileMetalFile` with "Cannot examine the Darling container (process N): Permission denied". It happened when an
  iOS 27 build (the installed Darling) followed an iOS 26 one (x26's own Darling tree) while the first build's
  container was still up (q1209-27-gpu, MetalProbe). orchard's `metal`/`metallib` shims now give every Darling tree
  (`X86SIM_PREFIX`) a Metal prefix of its own (`$X86SIM_SCRATCH/metal-prefix-<hash>`); `X86SIM_METAL_DPREFIX=<dir>`
  still picks one by hand.
- **Appearance switches**: on iOS 26.5, switching to dark appearance has restarted the device's UI more than once.
  This is under investigation.
