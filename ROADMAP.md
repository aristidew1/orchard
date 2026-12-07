# Roadmap

Work is ordered by **measured impact**: how many apps a gap blocks, and how badly, weighed against cost.
Compile-surface gaps come first: one wrong name fails a whole app. Behaviour gaps come next, then rendering, then
performance. Each item names the evidence that put it here and what "done" means. Done always means the benchmark
shows the change against the Xcode reference; a working demo is not enough.

## M0 — Foundations ✅ (2026-12-05)

- [x] Audit of x86sim, xtool (both), xcross, swift-build, swift, Darling, isim and newer projects, with licences
  ([docs/audit](docs/audit))
- [x] Base chosen: isim (clean-room, Apache-2.0), pinned at 0.36.0, plus an orchard patch branch
- [x] Benchmark harness (runner, compare, six scores, dashboard), with the rule "no reference, no score"
- [x] Corpus v1: ProbeKit (408 probes, XCTest + Swift Testing + XCUITest) and Screens (18 screens, light/dark);
  compile probes
- [x] Baseline on upstream isim 0.36.0 and on 0.36.0 + patches
- [x] `ios` CLI, simctl-like devices, MCP server (38 tools), `ios doctor`, reproducible installer, CI workflows
- [x] First isim patches: ListFormatter name, NSArray / NSOrderedSet / NSDictionary literals, `@preconcurrency`
  representables, no Pango auto-hyphens

## M1 — The reference

- [x] Reference runs on `macos-15` with Xcode 16.4 and Xcode 26.3 (Swift 6.2.4, the same compiler as isim), iOS 18.6;
  every corpus app now builds with Xcode, except Packages (pending its rerun).
- [x] An iOS 26 lane (`os=26`, `macos-26`, Xcode 26.6, iOS 26.5): the whole corpus runs (2026-12-06).
- [ ] An iPad reference run: the workflow has the `device` input (`ipadpro11`); not run yet.
- [ ] An iOS 27 lane: GitHub's images have no Xcode 27 yet. Meanwhile the x86sim backend runs iOS 26.5 (orchard's
  port), compared with this iOS 26 lane.
- [x] Corpus v2: Objective-C/C++/C, Core Data + SwiftData, Metal, Swift 6 strict concurrency, SwiftPM,
  storyboard / XIB / asset catalog / String Catalog.
- [x] Real-world apps, pinned by commit, with licences checked (`bench/corpus.d/realworld.toml`): SwiftUI-Kit
  (`launch`), clean-architecture-swiftui, TCA Todos and SyncUps (`build`); all four build with Xcode 26.3.
- [x] Repeated runs (n = 5) for timing medians; host load and a host calibration recorded; performance normalised.

## M2 — SDK-surface parity (compile)

- [x] **`NSNumber` Swift names**: Apple's API notes (`intValue: Int`, `int32Value`, …; Objective-C names
  renamed or unavailable with Xcode's diagnostics), exact `as?` bridging, old entry points kept for 0.36 binaries
  (`wt/nsnumber`; compile probe `nsnumber_intvalue_int32` now matches Xcode; DataKit builds).
- [x] `NSSet` Swift array literal (the reference compiles `let s: NSSet = [1, 2]`): applied on `orchard/fixes`.
- [x] `UIListContentConfiguration`, `UIBackgroundConfiguration` and 10 more configuration types are **structs**
  (value semantics measured equal; ABI break allowlisted).
- [x] Automated kind sweep: [docs/audit/kind-mismatches.md](docs/audit/kind-mismatches.md) (158 → 139 left; the
  most used first: `Notification`, the `UITrait*` structs, `UITraitOverrides`, `DispatchSource`, Network's types).
- [ ] Fix the remaining kind mismatches, starting with `Notification` (a struct on Apple).
- [ ] SwiftUI protocol shapes that real apps hit: `ToolbarContent` (`associatedtype Body`),
  `CustomizableToolbarContent`, `TableColumnContent._makeContent`, `State` isolation (TCA examples).
- [ ] Swift 6 language-mode parity: actor-isolation annotations of the SDK (Swift6Lab corpus app).

## M3 — Behaviour parity (runtime), Apple's values known (reference 2026-12-05)

Ordered by how many probes and apps each affects:

- [x] **Text sizes rounded to the pixel grid** (1/3 pt at 3x) instead of whole points: body text is 20.333 pt tall on
  Apple and 21 on isim. This one rounding affects most SwiftUI and UIKit size probes.
- [x] Number and date formatters on ICU as CFNumberFormatter / CFDateFormatter drive it (49 → 84 of 101 equal;
  the rest is CLDR data). Was: 41 differing probes. For example, `.full` time style "Eastern Standard Time", not
  "EST"; Arabic-Indic digits for `ar_EG`; `de_CH` grouping `’`.
- [x] Cocoa error messages: "The file doesn’t exist.", "The file couldn’t be saved because you don’t have permission.",
  "The data couldn’t be read because it isn’t in the correct format." (isim: "The operation couldn’t be completed. (…)").
- [x] UIKit metrics (UIKit probes 71.5 % → 80 %; left: segmented-control width, text-field height, table headers):
  - `UINavigationBar.frame` y 56.33, h 44 (large title: 96);
  - `UISwitch` 49×31;
  - `UISegmentedControl` 89×31;
  - compact `UIDatePicker` has no intrinsic size;
  - list cell margins 16/8;
  - Dynamic Type accessibility `largeTitle` 60;
  - elevated dark backgrounds 0.11 / 0.17.
- [x] Nested `description` indentation (`k =     {` …).
- [x] Bundle and paths: `PkgInfo`; apps installed under `Containers/Bundle/Application/<UUID>/`; Info.plist keys
  `CFBundleDevelopmentRegion`, `LSRequiresIPhoneOS`, `DTPlatformName`, `UISceneConfigurations`.
- [x] Core Data batch update (`pages + 10` gives `[10,10]`); `NSPredicate` on Decimal attributes; `Bundle(path:)`
  localization lookups (EXTRA-REPORT.md).
- [x] Core Data strictness: `BETWEEN %@` with an `NSArray` of numbers raises `NSInvalidArgumentException` in iOS's SQLite
  translation; isim evaluates it. Apps tested only on isim could crash on iOS.
- [x] `URL(string:)` iOS 17 encoding (patch `8c1d4a92`, host handling corrected to Apple's nil).

## M4 — Rendering parity

- [x] Fixed status-bar time (`ISIM_STATUS_TIME`, the equivalent of `simctl status_bar override --time`; patch `149c0f4f`).
- [x] `.bordered` / `.borderedProminent` buttons are ~9 pt narrower than Apple's in an `HStack`, so their labels wrap
  (screenshot pair in the reference comparison). The cause is in SwiftUI stack layout, not text rounding: a 1 pt
  tolerance was tried and reverted (`2d6697b5`).
- [x] Sheet content is laid out at the top instead of centred. (Left: medium detent 437 vs 464 pt.)
- [ ] Materials (blur) and vibrancy: measure against the reference.
- [~] Fonts: SF's line metrics now on the bundled open fonts (heights match iOS); glyph widths still differ. SF Pro and SF Symbols cannot be redistributed (Apple's font licence). Pick the metric-closest open fonts
  and measure the residual with the probes (`uikit.font.*.metrics`, `swiftui.text.*`).

## M5 — Performance and GPU

- [ ] SwiftUI per-view invalidation (the fork's experimental `ISIM_SWIFTUI_SCOPED`), animations at 60 fps, idle CPU.
- [x] GPU path for x86sim on WSL2: Mesa's Dozen (Vulkan on Direct3D 12) built with orchard's patches
  (`patches/mesa`), with metal2vulkan accepting Vulkan 1.2 + extensions (`patches/x86sim/gpu-patches.diff`). The
  RTX 5070 Ti renders the Screens app with the same pixels as lavapipe. It is not faster: launches are bound by
  translated CPU code.
- [x] x86sim screenshots no longer wait for `x86sim wait app`, which timed out (480 s) on the materials screen's
  full-screen blur: the backend takes the app's appear marker first.
- [ ] x86sim launch speed on iOS 26.5: no AOT (pre-translated) image yet, JIT only.
- [ ] GPU for isim: GPU compositing of layers; Metal through metal2vulkan or Indium needs a Metal Shading Language
  front end. Apple's own `metal` compiler runs on Linux under Darling (x86sim), but that is not an open front end.

## M6 — Developer experience

- [x] LLDB: `ios debug` / `isim debug` (loader image list like dyld, DWARF and `-add_ast_path` in Debug). Left:
  Objective-C expressions. Was: Swift 6.2.4's lldb needs `libpython3.12` (Kali has 3.14). isim processes are Mach-O run by isim's own
  loader, which LLDB would need a DynamicLoader plugin or a gdb-remote stub to understand.
- [ ] Hot reload in process (dylib injection, InjectionIII-style); today `ios dev` rebuilds and relaunches.
- [ ] `.xcresult` bundles; `xcodebuild` / `xcrun simctl` shims for tools that call them (fastlane, Flutter, React
  Native CLIs).
- [ ] swift-build as the build engine, fed with PIF from xtool's XcodePIFConversion (MIT); compare against `isim build`
  with the corpus.

## M7 — Cross-platform frameworks

- [x] Kotlin Multiplatform on the x86sim path: `ios kotlin` runs the Kotlin Gradle plugin's own link and
  `embedAndSignAppleFrameworkForXcode` tasks on Linux (JetBrains' Kotlin/Native 2.4.21, two classes recompiled with one
  line changed each, the macOS distribution's iOS klibs and caches, Apple's SDK from the user's Xcode.xip, LLVM's Mach-O
  linker), and the x86sim backend builds Xcode projects whose phase runs it. KotlinKit in the corpus. Against Xcode
  26.6: machine code byte-identical in all 312 objects of the static framework, symbols and header identical; on
  Apple's iOS 26.5 and 27.2 runtimes under x86sim, 81 / 81 scored probes identical, symbolicated stack traces
  included since `patches/x86sim/symbolication-self-suspend.diff` ([docs/kotlin.md](docs/kotlin.md)).
- [ ] Kotlin on x86sim: stack-trace frames without `(File.kt:line:column)` (no dyld atlas for CoreSymbolication in
  the app's own process); dynamic frameworks: no
  `LC_SOURCE_VERSION`, ObjC string sections folded by lld; SwiftPM import (`swiftPMDependencies`) and cinterop of
  project `.def` files not measured; Kotlin versions other than 2.4.21.
- [ ] React Native: CocoaPods on Linux, Hermes xcframework x86_64-simulator slice availability.
- [ ] Flutter: the `flutter` tool refuses iOS builds on non-macOS hosts, and the engine's simulator artifacts are arm64
  and x86_64 builds from Google. Document precisely and measure.

## M8 — Apple's own runtime and physical devices (opt-in, user's responsibility)

- [x] x86sim backend: Apple's iOS 27.2 simulator runtime on Linux, and iOS 26.5 through orchard's port
  (`patches/x86sim`); `--prebuilt` runs the Xcode-built corpus apps. Against Apple's iOS 26.5 Simulator: framework
  98.1, rendering 99.1, stability 100 ([docs/x86sim.md](docs/x86sim.md)).
- [x] Linux builds with Apple's SDK (user's Xcode.xip) through `x86sim tool xcodebuild`: all 8 corpus apps; Metal
  files through Apple's Metal toolchain under Darling (`ORCHARD_X86SIM_METAL`).
- [ ] x86sim on iOS 26.5: Metal device in apps, `SIMULATOR_EXTENDED_DISPLAY_PROPERTIES`, file owner attributes, POSIX
  error descriptions; test runs (`x86sim test`) in the backend; a full iOS 27.2 corpus run.

- [ ] External-SDK backend (xtool-style, the user's own Xcode, a licence notice, off by default), with apple-codesign
  for signing and idevice / go-ios / pymobiledevice3 for install, launch and debug over iOS 17+ tunnels.
- [ ] Or a remote-Mac backend: the same `ios` commands executed on a Mac (SSH / CI).
