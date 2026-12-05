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
- [ ] An iOS 26 lane (`os=26`) and the iPad preset.
- [x] Corpus v2: Objective-C/C++/C, Core Data + SwiftData, Metal, Swift 6 strict concurrency, SwiftPM,
  storyboard / XIB / asset catalog / String Catalog.
- [ ] Real-world apps, pinned by commit, kind `build` (compile, binary and bundle parity), with licences checked.
- [ ] Repeated runs (n ≥ 5) for timing medians; record host load.

## M2 — SDK-surface parity (compile)

- [ ] **`NSNumber` Swift names** (confirmed by the Xcode 16.4 reference). Apple's Swift names are `intValue: Int`,
  `int32Value: Int32`, `int8Value` … `int64Value`, `uintValue`, `uint8Value` … `uint64Value`; Objective-C's
  `integerValue`, `charValue`, `shortValue`, `longValue`, `longLongValue` and `unsigned…Value` do not exist in Swift.
  isim imports the Objective-C names, so `let n: Int = number.intValue` fails to compile on isim, and code using
  `integerValue` compiles on isim but not with Xcode. This pattern is very common in JSON / Core Data / plist code.
  Plan:
  1. `Foundation.apinotes` SwiftName mappings (`intValue`→`int32Value`, `integerValue`→`intValue`, …).
  2. Keep the overlay's exported computed properties as `@usableFromInline internal` so binaries built with older isim
     keep linking (or record an ABI epoch).
  3. A compiler-guided migration of about 100 overlay uses: `NSString.integerValue` and `CodingKey.intValue` must not
     be renamed blindly.
- [x] `NSSet` Swift array literal (the reference compiles `let s: NSSet = [1, 2]`): applied on `orchard/fixes`.
- [ ] `UIListContentConfiguration` and `UIBackgroundConfiguration` must be **structs** (value semantics), as in Apple's
  SDK. Measured: copying then mutating changes the original on isim. It is an ABI break, which needs an isim
  `abi/epochs.txt` entry.
- [ ] Automated kind / name sweep: compare every type's kind (class / struct / enum / protocol) and every member's
  Swift name in isim's `.swiftinterface` and headers against Apple's documentation snapshot
  (`isim/data/apple-api`). This finds the rest of this class of bug in one pass.
- [ ] Swift 6 language-mode parity: actor-isolation annotations of the SDK (Swift6Lab corpus app).

## M3 — Behaviour parity (runtime), Apple's values known (reference 2026-12-05)

Ordered by how many probes and apps each affects:

- [ ] **Text sizes rounded to the pixel grid** (1/3 pt at 3x) instead of whole points: body text is 20.333 pt tall on
  Apple and 21 on isim. This one rounding affects most SwiftUI and UIKit size probes.
- [ ] Number and date formatters: 41 differing probes. For example, `.full` time style "Eastern Standard Time", not
  "EST"; Arabic-Indic digits for `ar_EG`; `de_CH` grouping `’`.
- [ ] Cocoa error messages: "The file doesn’t exist.", "The file couldn’t be saved because you don’t have permission.",
  "The data couldn’t be read because it isn’t in the correct format." (isim: "The operation couldn’t be completed. (…)").
- [ ] UIKit metrics:
  - `UINavigationBar.frame` y 56.33, h 44 (large title: 96);
  - `UISwitch` 49×31;
  - `UISegmentedControl` 89×31;
  - compact `UIDatePicker` has no intrinsic size;
  - list cell margins 16/8;
  - Dynamic Type accessibility `largeTitle` 60;
  - elevated dark backgrounds 0.11 / 0.17.
- [ ] Nested `description` indentation (`k =     {` …).
- [ ] Bundle and paths: `PkgInfo`; apps installed under `Containers/Bundle/Application/<UUID>/`; Info.plist keys
  `CFBundleDevelopmentRegion`, `LSRequiresIPhoneOS`, `DTPlatformName`, `UISceneConfigurations`.
- [ ] Core Data batch update (`pages + 10` gives `[10,10]`); `NSPredicate` on Decimal attributes; `Bundle(path:)`
  localization lookups (EXTRA-REPORT.md).
- [ ] Core Data strictness: `BETWEEN %@` with an `NSArray` of numbers raises `NSInvalidArgumentException` in iOS's SQLite
  translation; isim evaluates it. Apps tested only on isim could crash on iOS.
- [x] `URL(string:)` iOS 17 encoding (patch `8c1d4a92`, host handling corrected to Apple's nil).

## M4 — Rendering parity

- [x] Fixed status-bar time (`ISIM_STATUS_TIME`, the equivalent of `simctl status_bar override --time`; patch `149c0f4f`).
- [ ] `.bordered` / `.borderedProminent` buttons are ~9 pt narrower than Apple's in an `HStack`, so their labels wrap
  (screenshot pair in the reference comparison). The cause is in SwiftUI stack layout, not text rounding: a 1 pt
  tolerance was tried and reverted (`2d6697b5`).
- [ ] Sheet content is laid out at the top instead of centred.
- [ ] Materials (blur) and vibrancy: measure against the reference.
- [ ] Fonts: SF Pro and SF Symbols cannot be redistributed (Apple's font licence). Pick the metric-closest open fonts
  and measure the residual with the probes (`uikit.font.*.metrics`, `swiftui.text.*`).

## M5 — Performance and GPU

- [ ] SwiftUI per-view invalidation (the fork's experimental `ISIM_SWIFTUI_SCOPED`), animations at 60 fps, idle CPU.
- [ ] GPU path. Vulkan is absent in this WSL2 (no NVIDIA Vulkan driver; Kali's Mesa has no dzn); native Ubuntu with
  the NVIDIA driver should have it. Options: GPU compositing of layers; Metal via metal2vulkan (LGPL-3.0 option) or
  Indium (0BSD), both of which need a Metal Shading Language → AIR/SPIR-V front end that does not exist in open
  source yet.

## M6 — Developer experience

- [ ] LLDB. Swift 6.2.4's lldb needs `libpython3.12` (Kali has 3.14). isim processes are Mach-O run by isim's own
  loader, which LLDB would need a DynamicLoader plugin or a gdb-remote stub to understand.
- [ ] Hot reload in process (dylib injection, InjectionIII-style); today `ios dev` rebuilds and relaunches.
- [ ] `.xcresult` bundles; `xcodebuild` / `xcrun simctl` shims for tools that call them (fastlane, Flutter, React
  Native CLIs).
- [ ] swift-build as the build engine, fed with PIF from xtool's XcodePIFConversion (MIT); compare against `isim build`
  with the corpus.

## M7 — Cross-platform frameworks

- [ ] Kotlin Multiplatform: the personal fork links `iosX64` frameworks (`isim kotlin framework`); bring it into the
  corpus with a pinned sample.
- [ ] React Native: CocoaPods on Linux, Hermes xcframework x86_64-simulator slice availability.
- [ ] Flutter: the `flutter` tool refuses iOS builds on non-macOS hosts, and the engine's simulator artifacts are arm64
  and x86_64 builds from Google. Document precisely and measure.

## M8 — Physical devices (opt-in, user's responsibility)

- [ ] External-SDK backend (xtool-style, the user's own Xcode, a licence notice, off by default), with apple-codesign
  for signing and idevice / go-ios / pymobiledevice3 for install, launch and debug over iOS 17+ tunnels.
- [ ] Or a remote-Mac backend: the same `ios` commands executed on a Mac (SSH / CI).
