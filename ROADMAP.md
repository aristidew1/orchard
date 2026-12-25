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
- [ ] An iOS 27 lane: GitHub now has an image for it (`xcode-27`: Xcode 27.0 to 27.2 and the iOS 27.2 Simulator, seen
  2026-12-25) and the workflow accepts it (`runner=xcode-27`, `xcode=27.2`, `os=27`); not run yet. Meanwhile the x86sim
  backend's iOS 26.5 is compared with the iOS 26 lane.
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
- [x] x86sim launch speed on iOS 26.5: pre-translated image (`patches/x86sim/ios26-aot.diff` on 0.11.0, x86Sim 0.20's own).
  The corpus apps appear 1.5-3.1 s after their launch on 0.20, 2.2-3.6 s on 0.11.0.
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
- [x] Kotlin frames of a static framework without file and line: Apple's Simulator shows none either. The first 8
  frames of a Kotlin trace (`info.kotlin.throwable.stackTraceFrames`, addresses and offsets taken out) are identical
  on Xcode 26.6 / iOS 26.5 (`ref11-kotlin-ios26`, run 48321562606) and on x86sim's iOS 26.5 (`q1209-26-gpu-b`):
  `KotlinKit.debug.dylib … kfun:… + n`, no `(File.kt:line)` (2026-12-09).
- [ ] Kotlin on x86sim: dynamic frameworks: no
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
- [x] x86sim on iOS 26.5: Metal device in apps, `SIMULATOR_EXTENDED_DISPLAY_PROPERTIES`, file owner attributes, POSIX
  error descriptions; test runs (`x86sim test`) in the backend (14/14 as Xcode). Linux toolchain against Apple's iOS
  26.5 Simulator: framework 99.6 (718 probes), rendering 99.9, tests 100 ([docs/x86sim.md](docs/x86sim.md)).
- [ ] A full iOS 27.2 corpus run with an Apple reference (GitHub has no Xcode 27 yet).
- [x] TCA Todos and SyncUps build for iOS 26.5 (2026-12-09): packages resolved with the Swift the build compiles with
  (Swift 6.3.3, Xcode 26.6's), and build-only apps built for the run's iOS; compilation 14 of 14 against Xcode 26.6.
  iOS 27.2 still stops at package resolution (Swift 6.4 reads TCA's tools-6.4 manifest); Xcode 27.2 not measured.
- [ ] `x86sim tool xcodebuild`: apply a scheme's code-coverage setting (its test plan's, on by default) to builds as
  Xcode does (Xcode's SyncUps and Countries are instrumented, the Linux builds are not); show the warnings of a
  workspace's local packages (20 in TCA's examples on Xcode, none here: compiled with `-suppress-warnings`).

### Speed: ideas not started (noted 2026-12-08, ranked by expected gain for the effort)

Measured starting point: in a SwiftUI profile 95 % of the samples execute translated guest code and 2.6 % translate
it, so AOT shortens launches but not steady-state fluidity; performance score 37.7; a 1080x2400 60 fps H.264 video
plays at ~37 fps (8 slices: pure decode ~70 fps, playback still froze; a YUV->BGRA output path ~12 fps).

- [x] **GPU: two frames in flight**: measured and kept (`simfb-pacing.diff`, 2026-12-09): iOS 26.5 scroll 53.7 -> 59.6
  fps on screen, hitches 19 -> 0; a frame's age on screen 15-18 -> 7 ms with the copy and lock fixes; nice -5 for the
  display path: touch -> pixel p95 61 -> 42 ms.
- [ ] The render server's uneven frame starts (p95 24-28 ms) and the host's memory stalls (swap-ins and direct
  compaction coincide with 0.1-2.6 s phone-wide stalls). Another reclaim policy (swappiness 10, compaction 20, no
  watermark boost) measured A/B/A/B with two phones on 2026-12-09: no gain, not applied.
- [x] **GPU: pipelines made when their state is** (`gpu-finish.diff`, 2026-12-09): mtlvk made every pipeline at its
  first draw on the encoding thread; two finisher threads now make them at the state's creation. Waits for pipelines
  per boot + fluidity run: cold caches 0.78-1.10 s -> 53 ms (one boot wait of 0.44-0.77 s gone), warm 174-187 ->
  54-56 ms. The fluidity scenarios' own metrics do not change (they run after launch).
- [x] Display-path priority and the GPU environment for phones started from the web viewer (2026-12-09): the GPU
  through the data root's `x86sim.env`, nice -5 through `ios native prio --watch` (every running phone and its
  installed apps, however started).
- [x] **Video: numbered-frame trace** (2026-12-09): the display path keeps up (each new video frame published within
  ~7 ms); the limit is the decoder (42.6 fps for VieLift's single-slice 1080x2400 intro) and AVPlayer then drops to the
  next keyframe (one frame held 4.7 s). Next: a faster H.264 decode (native FFmpeg or the GPU's decoder), or assets
  with slices and a keyframe every second or so.
- [x] **Video: where decode time goes, and BGRA frames** (2026-12-09, bench/baselines/2026-12-09-video): Apple's
  decoder decodes a single-slice frame on one thread (91 % translated decoder code); translator settings measured
  (register pinning, side exits) do not beat the defaults, and an independent review of dynarmic found no slow
  fallback for its NEON code. BGRA output (VideoToolbox's FEAT_FP16 conversion, interpreted) went 14 -> 30-36 fps with
  `fp16-convert.diff`, identical frames, iOS 26.5 and 27.2.
- [x] **FEAT_FP16 vector instructions translated** (2026-12-09, `fp16-dynarmic.diff`,
  bench/baselines/2026-12-09-fp16-dynarmic): the BGRA conversion's FADD, FSUB, FMUL, FMAX, FMIN, FCVTZU / FCVTZS,
  UCVTF / SCVTF translated (were interpreted, 449 million per 504-frame pass) and FMLA / FMLS inline: F16C on eight
  lanes, the fused multiply-add rounded to odd in binary32, dynarmic's exact FP library for the lanes where x86 and
  Arm could differ. Every operand pair of the binary operations and every half for the conversions, plus 70 million
  FMLA / FMLS and random vectors: same results and FPSR. BGRA 30-36 -> 57-59 fps on iOS 26.5 and 27.2, identical
  frames; AOT images stay valid (no persisted block changes).
- [x] **VieLift's welcome videos with 8 slices per frame** (2026-12-09, bench/baselines/2026-12-09-video): the
  FP16 translation did not change AVPlayerLayer playback (no pixel conversion in that path). Re-encoded with 8 slices
  and otherwise the shipped settings (SSIM 0.998, +3-7 %), the decoder runs at 80-85 fps and the 4.5-5 s holds are
  gone on 26.5 and 27.2 (AVRepro 59 of 60 frames shown). VieLift's welcome screen then shows 36 (27.2) to 44 (26.5)
  frames per second, the display's rate over that screen.
- [ ] **The display's rate over VieLift's welcome screen** (36-44 frames per second while the video plays, 59 in
  AVRepro): profile the display path (backboardd, mtlvk) with the video under the app's buttons.
- [x] **VieLift's main screens measured** (2026-12-09, bench/baselines/2026-12-09-vielift-screens, iOS 27.2 GPU):
  constant-speed drags 20-32 frames per second on screen against 52-56 in Apple's Settings with the same gesture;
  transitions 11-26 against 37-51; Release no faster than Debug; Reduce Motion / Reduce Transparency within the
  spread between runs.
- [ ] **SwiftUI's per-frame cost on x86sim**: a SwiftUI scroll scenario of known content in the Fluidity corpus app
  (its scroll is a UIKit table), measured against Apple's Simulator, to tell SwiftUI's own cost on x86sim from an app's
  content; then where a scrolling frame's 16 ms in the app and 16 ms in backboardd go (layer counts, AttributeGraph).
- [ ] **What the phone runs that a device does not**: live os_log streaming during the measurements (diagnosticd 10-17 %
  CPU, `_os_activity_stream_reflect` 6 % of the app's CPU while scrolling; client not identified) and the accessibility
  runtime loaded by `snapshot`. Find the streaming client; measure an app with and without the accessibility runtime.
- [ ] **x86sim agent**: `snapshot` with an app's sheet up sees only SpringBoard; it lists elements a floating view
  covers and `tap LABEL` hits the covering view; an element whose label changes every second gets a new `@ref` each
  time (details in bench/baselines/2026-12-09-vielift-screens).
- [ ] **The other FEAT_FP16 instructions** (comparisons, FABD, FMULX, FMAXNM / FMINNM, pairwise forms, FDIV, other
  conversions, scalar forms; `fp16.cpp` interprets them): when a measured workload runs them hot. A histogram of the
  interpreted instructions, as for the BGRA pass, picks which.
- [ ] **iOS 26.5 with no translation at all.** Apple's catalogue lists iOS 26.5 23F77 in two variants: arm64 (8.52 GB,
  x86sim's) and universal arm64 + x86_64 (10.6 GB, for Intel Macs); iOS 27.2 is arm64 only. Darling's mldr runs
  x86_64 Mach-O natively and hands only arm64-only binaries to libarm64jit; Xcode 26.6's iOS 26.5 SDK has
  x86_64-ios-simulator slices; Kotlin/Native has iosX64. First a spike (days): can Darling start 26.5's x86_64
  dyld_sim (helper ABI, root path, TLS) and run an Xcode-built x86_64 Foundation tool, then launchd_sim. If it
  passes (weeks): x86_64 builds of x86sim's arm64-only helpers (simshim, simfb, iosurfaced, metalhostd, install, HID,
  audio), an x86_64 dyld_sim cache built locally, the Metal client/server handshake for x86_64 processes. Expected
  (unmeasured): 2-5x for compute-heavy code, 1.5-3x for CPU-bound UI, shorter launches. Fidelity: Apple's x86_64
  reference on GitHub `macos-26-intel` (Xcode 26.6, iOS 26.5), with the arm64 reference kept to see what Apple itself
  changes across architectures.
- [ ] **H.264 decode through native FFmpeg** (frame threading) or the GPU's decoder through Mesa's VA-API over D3D12
  on WSL, bridged at the decoder entry point AVPlayer reaches, keeping Apple's demux, clock and presentation; only if
  the frame trace shows decode is the limit.
- [ ] **App-owned hot kernels compiled natively** (x86-64 Linux) and called from the translated app through
  libarm64jit's guest-to-native boundary; opt-in, coarse calls over flat buffers, outputs compared on identical
  inputs.
- [ ] **AOT trained for time to first appearance**: rank blocks by translation time before the first frame per byte of
  cache (the hot set asked 2,327 MB against a 1,736 MB slab).
- [ ] **Native implementations for selected Apple calls** where a profile shows inclusive time (libyuv for colour
  conversion, OpenBLAS for large Accelerate matrix calls, zlib-ng for DEFLATE), compared on strides, rounding and
  error paths.
- [ ] **Bare-metal Linux control** (native NVIDIA Vulkan, no Dozen/D3D12): the same scroll and video workloads, to
  measure what WSL2's graphics path costs before more Dozen work.

- [ ] External-SDK backend (xtool-style, the user's own Xcode, a licence notice, off by default), with apple-codesign
  for signing and idevice / go-ios / pymobiledevice3 for install, launch and debug over iOS 17+ tunnels.
- [ ] Or a remote-Mac backend: the same `ios` commands executed on a Mac (SSH / CI).
