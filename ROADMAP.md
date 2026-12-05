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

## M1 — The reference (blocks every parity score) · next

- [ ] Run `.github/workflows/reference-macos.yml` on `macos-15` (iOS 18) and `macos-26` (iOS 26); store the artifacts
  and compare. **Needs the repository on GitHub and a decision on public vs private** (macOS minutes; see BENCHMARKS.md).
- [ ] Corpus v2 (in progress): Objective-C/C++/C, Core Data + SwiftData, Metal, Swift 6 strict concurrency,
  SwiftPM (remote + local + C target + resources), storyboard / XIB / asset catalog / String Catalog.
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

## M3 — Behaviour parity (runtime)

These are suspected from the probes and must be confirmed by the reference before isim changes:

- [ ] `URL(string:)` percent-encodes invalid characters for apps linked on iOS 17+ (documented by Apple). isim
  returns nil.
- [ ] Localized descriptions of `NSCocoaErrorDomain` and `NSURLErrorDomain` errors (isim prints the generic "error N").
- [ ] `UINavigationBar.frame`: isim includes the status bar (y = 0, height 106 on iPhone 16 Pro).
- [ ] `DateFormatter` `.full` time style: long time-zone name.
- [ ] Nested `NSDictionary` / `NSArray` `description` indentation.
- [ ] Bundle layout and paths: `PkgInfo`, `_CodeSignature`, debug dylib; apps run in place instead of an installed
  `Containers/Bundle/Application/<UUID>/` path.

## M4 — Rendering parity

- [ ] Fixed status-bar time and indicators (the equivalent of `simctl status_bar override`), so screenshots are
  deterministic. isim fixes only the Lock Screen clock (`ISIM_LOCK_TIME`).
- [ ] Text measured at its ideal width wraps when placed on the pixel grid ("Bordered" button). Apply the rounding
  tolerance of `isim_text_draw_markup` to every text path; the auto-hyphen half of this bug is fixed.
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
