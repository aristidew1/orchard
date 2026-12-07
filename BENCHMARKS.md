# Benchmarks

## Method

The same corpus runs on two backends with the same harness code:

- **candidate**: the Linux backend (isim), `ios bench run --backend isim`;
- **reference**: Xcode + Apple's iOS Simulator on a GitHub macOS runner (Apple hardware, as the Xcode licence
  requires), `.github/workflows/reference-macos.yml` → `ios bench run --backend xcode`.

`ios bench compare CANDIDATE --reference REFERENCE` writes `comparison-vs-<ref>.json`;
`ios bench dashboard` renders it.

### Controls for comparability

| Variable | How it is fixed |
|---|---|
| Device | iPhone 16 Pro (402×874 pt @3x) on both sides; screenshots at the native 3x scale (`ISIM_SHOT_SCALE=3`) |
| OS | iOS 18 (`--os 18` / the newest iOS 18 runtime); iOS 26 as a second lane |
| Locale, language, time zone | `-AppleLanguages (en) -AppleLocale en_US` as launch arguments on both sides; `ISIM_LANGUAGES`/`ISIM_LOCALE`; `TZ=UTC` |
| Animations | disabled by the apps (`-OrchardNoAnimations YES` → `UIView.setAnimationsEnabled(false)`); `ISIM_ANIMATIONS=0` |
| Status bar | `simctl status_bar override --time 9:41 …` on Apple; on isim the status bar is masked for the content score (no override exists yet) |
| Content | fixed dates (2024-02-29T13:45:30Z), no network, no randomness; values that legitimately differ live under `info.` keys and are not scored |
| Isolation | fresh device data per launch on isim; a dedicated simulator on Apple; builds in scratch copies, never in the repository |
| Stillness | two screenshots per screen (3.0 s and 3.8 s); a screen that changed between them is reported, not compared silently |

### Metrics and scores

| Score | Computed from | Needs reference |
|---|---|---|
| Compilation parity | corpus apps and compile probes that build where Xcode builds them | yes |
| Runtime parity | per-test outcome agreement (XCTest, Swift Testing, XCUITest) | yes (by-design expectations shown meanwhile, labelled) |
| Framework compatibility | probe agreement: equal / close (≤1e-6) = 1, near (≤0.5 pt or 1%) = 0.5, different / missing = 0, per framework | yes |
| Rendering parity | mean SSIM (Gaussian, skimage) of the content area (status bar and home indicator masked); also pixel-difference ratio, MAE, diff heat maps, full-frame SSIM; LPIPS when torch is installed | yes |
| Performance | geometric mean of min(1, reference/candidate) for clean build, incremental build, launch-to-first-appearance, peak RSS (hosts differ: indicative) | yes |
| Stability | repeated probe runs identical, screens rendered without crash and still | no |

Binary parity (platform, minimum OS, linked dylibs, exported and imported symbol overlap) and bundle parity (files,
Info.plist keys and values) are reported per app.

### Fluidity (reported beside the scores, not part of them)

The `fluidity` corpus app (`bench/corpus/Fluidity`, kind `fluidity`) measures how smooth an app feels, with
**animations enabled**. It runs one scenario per launch (`-OrchardFluidity <scenario>`), three launches per scenario:

| Scenario | What moves | Who does the work each frame |
|---|---|---|
| `animation` | 24 SwiftUI shapes, a moving capsule and a counter redrawn every frame (`TimelineView(.animation)`), plus a repeating SwiftUI animation | the app's main thread (SwiftUI update, layout, commit) and the render server |
| `core-animation` | 13 layers spun and faded by `CABasicAnimation`s | the render server only; the app's main thread sleeps |
| `scroll` | a 500-row `UITableView` (symbol + two labels per row) scrolled at a constant 1200 pt/s by the display link | the app (cell reuse and configuration, layout) and the render server |
| `input` | a full-screen pad that changes colour and counter on each touch-down; the harness taps it 10 times | the app's touch handling and the next frame |

Each frame scenario warms up for 2 s, then records every `CADisplayLink` frame for 5 s inside the app. The harness
(`orchard/bench/fluidity.py`, the same code for every backend) computes:

- **fps** over the window, **frame time p50 / p95 / p99**;
- **hitches**: frames longer than twice the display's frame duration (the link's `targetTimestamp - timestamp`), the
  longest frame, frames dropped and the hitch time ratio (ms of lateness per second);
- **main-thread busy time per frame**: how long the main run loop was awake, i.e. the app's own work;
- on x86sim, also the frames the phone's **display delivered** in the same window (`x86sim fps`). The app's display
  link cannot see a render server that falls behind; this counter can.

For `input`, the app records the touch event's timestamp, its delivery to the view (**event → touch**), the Core
Animation commit of the change (**touch → commit**) and the first display-link callback after that commit, read from
the clock (**touch → frame**: the frame that carries the change starts). The link's own target timestamp is kept as
`touch_to_display_est_ms` for information only: Apple's Simulator calls display links back about one frame after their
timestamp (17 ms) and x86sim right after it (1 ms), so that estimate does not compare across backends. Wall-clock times
(the host's clock on both sides) give the harness **tap → touch**: from the start of its tap command to the delivery.
The first touch of each launch is reported apart, as it pays for the code's first use. None of these see the render
server: on x86sim the display counter above says how many of the app's frames reach the screen.

How each backend taps: x86sim with `x86sim tap X Y` (SimulatorHID, as a click in Apple's Simulator). `simctl` has no
tap, so on the Xcode side the backend posts a CoreGraphics mouse click at the centre of Simulator.app's window; that
needs the macOS permission to post events, and taps that do not arrive are recorded as such, never estimated.

`ios bench compare` writes a `fluidity` section (per metric: candidate, reference, ratio where 1.0 means as smooth as
Apple's Simulator; and a summary with the fps ratios, hitches, input latency and launch time) and the dashboard shows
it next to the six scores. The fluidity app is left out of the six scores, so they stay comparable with earlier runs.
On x86sim, `ORCHARD_X86SIM_PHONE=<name>` runs a benchmark on a phone of its own when another run uses the default one.

## Results

### 2026-12-05 — baseline, upstream isim 0.36.0 (release tarball)

Host: WSL2 Kali on Windows 11, Intel Core Ultra 7 255HX (20 threads), 15 GB given to WSL.

| | |
|---|---|
| Corpus builds | 1/2. **ProbeKit fails**: `ListFormatter.string(from:)` is named `string(fromItems:)` in isim |
| Compile probes | 2/5 pass (ListFormatter name, NSDictionary literal and representable isolation fail) |
| Screens | 24/24 rendered, still, no crash; about 4.2 s per launch, 130–155 MB peak RSS |
| Stability | 24/24 |
| Parity scores | untested (no reference) |

### 2026-12-05 — isim 0.36.0 + orchard patches (`orchard/fixes`, 3 commits)

| | |
|---|---|
| Corpus builds | **2/2**. ProbeKit clean 3.5 s, incremental 2.5 s; Screens clean 1.1 s, incremental 0.9 s |
| ProbeKit | 408 probes, done, none threw, identical in 2 runs; launch to first appearance ≈ 0.33 s; peak RSS 162 MB |
| Tests | exit 65 (one intentional failure); 13/14 outcomes as designed; the 14th (a parameterised Swift Testing test) was missed by the harness's parser, fixed since |
| Screens | 24/24 rendered, still, no crash; launch to appearance ≈ 0.19 s; 137 MB median peak RSS |
| Compile probes | 4/5 (`NSSet` literal remains; whether Apple has it is for the reference to decide) |
| Stability | 25/25 |
| Parity scores | untested (no reference) |

### 2026-12-05 — Apple reference runs (GitHub `macos-15`, Apple M1 virtual machine, 3 vCPU)

| Run | Toolchain | Corpus result |
|---|---|---|
| ref 1 | Xcode 16.4, Swift 6.1.2, iOS 18.6 runtime | Screens built (24.2 s, two architectures), 24/24 screenshots. ProbeKit failed: `.greatestFiniteMagnitude` is ambiguous for Swift 6.1 on x86_64 (corpus bug, fixed) |
| ref 2 | Xcode 26.3, **Swift 6.2.4** (the same compiler as isim), iOS 18.6 | Screens 24/24. ProbeKit failed: one expression too slow to type-check against Apple's SDK, and `NSStringFromCGRect` is unavailable in Swift (corpus bugs, fixed; the second is also an isim gap) |
| ref 5 | Xcode 26.3, iOS 18.6 | DataKit, MetalProbe (14 probes), Packages (12 probes) build and run. DataKit raised `NSInvalidArgumentException` after 23 probes: `BETWEEN %@` with an `NSArray` is invalid for Core Data's SQLite store (corpus bug, fixed; isim accepts it) |
| ref 4 | Xcode 26.3, iOS 18.6, corpus v2 | ObjCMix (108 probes), Swift6Lab (34), Resources (6 shots) ran. DataKit failed: `integerValue` is renamed `intValue` in Swift (corpus bug, fixed; isim gap). MetalProbe stopped after 8 probes: the simulator rejects linear textures over shared buffers (fixed). Packages: Xcode's script sandbox rejects XcodeGen's header-copy phase (fixed) |

Every compile probe was decided by the reference:

| Probe | Xcode 16.4 | Xcode 26.3 | isim 0.36.0 | isim + patches |
|---|---|---|---|---|
| `ListFormatter.string(from:)` | ok | ok | fail | ok |
| NSDictionary / NSArray / NSOrderedSet literals | ok | ok | fail | ok |
| NSSet literal | ok | ok | fail | ok (patch `d6cc7f58`) |
| representable created outside the main actor | ok | ok | fail | ok |
| `NSNumber.intValue` is `Int`, `int32Value` is `Int32` | ok | ok | fail | **fail** (ROADMAP M2) |
| `NSCoder.string(for:)` overloads (UIEdgeInsets, CGAffineTransform) | n/a | pending (ref 3) | ok | ok |

### 2026-12-05 — isim + patches against Xcode 26.3

| Score | Value | Detail |
|---|---|---|
| Rendering parity | **93.5** | mean content SSIM over 24 Screens screenshots. Geometry is near-identical (layout 0.999, canvas 0.997, shapes 0.997); materials 0.98 (blur differs on ~15 % of pixels); text-heavy screens 0.86–0.93 (fonts are not SF Pro); `.bordered` buttons are ~9 pt narrower than Apple's, so their labels wrap |
| Rendering parity (Resources) | 94.1 | storyboard 0.979, XIB 0.972, asset catalog 0.94, localization 0.84 (French strings missing on isim) |
| Framework compatibility, Swift6Lab | **100 %** (34/34) | actors, task groups, async streams, continuations, Observation, Combine, typed throws behave exactly as on iOS |
| Framework compatibility, MetalProbe | 100 % (5/5 comparable) | compute kernels give bit-identical results |
| Framework compatibility, ObjCMix | 0 % (0/104) | the app does not build on isim: 7 missing Foundation / runtime declarations (EXTRA-REPORT.md) |
| Compilation parity | 80.4 | 3/4 apps and 6/7 compile probes build where Xcode builds them (the failing probe: NSNumber's Swift names) |
| Binary parity (Screens) | undefined-symbol overlap 0.56 | Apple's binary references `UIListContentConfiguration` and `UICellAccessory.DisplayedState` as Swift value types, `CGFloat` from the CoreGraphics module and `TimeZone(identifier: __shared String)`: the ABI differences that make Xcode-built binaries unable to run on isim |
| Bundle parity (Screens) | files 0.67, Info.plist keys 0.52 | isim writes no `PkgInfo`, `CFBundleDevelopmentRegion`, `LSRequiresIPhoneOS`, `DTPlatformName`, `UISceneConfigurations`. Xcode's `DT*` build metadata is deliberately not forged |
| Performance | not comparable | reference hosts are 3-vCPU virtual Macs building cold module caches; candidate is a 20-thread laptop. Absolute numbers are in the comparison JSON |
| Stability | 100 | 34/34 runs reproducible without crash |

Dashboards are written to `bench/results/<run>/dashboard.html`. Runs are regenerated, not committed; curated runs go
to `bench/baselines/`.

### 2026-12-06 — ten isim branches merged, against Xcode 26.3 (full corpus + real-world apps)

- **Reference** `ref-final-ios18`: run 47582358652 (Xcode 26.3, iOS 18.6, `macos-15`, 5 probe runs per app, host
  calibration 3.08 s) with ProbeKit and the compile probes from run 47608877977 (the same setup, with the new
  `foundation.grouping.locales` probe). The corpus apps Xcode built are kept (`--keep-apps`).
- **Candidate** `final-isim`: isim `orchard/fixes` `3bc656a7`, WSL2 Kali, 20 threads, 5 probe runs per app.
- Evidence: `bench/baselines/2026-12-06/` (comparison JSON, embedded dashboard, both runs' metadata).

| Score | Value | Detail |
|---|---|---|
| Compilation | 91.7 | 10/12 apps build where Xcode builds them (the 8 corpus apps; SwiftUI-Kit and clean-architecture-swiftui; the two TCA examples fail on SwiftUI's `ToolbarContent` shape), 7/7 compile probes |
| Runtime | 100 | 14/14 test outcomes match Xcode |
| Framework | 86.7 | 622 probes (59.4 on 2026-12-05, ProbeKit alone) |
| Rendering | 94.1 | mean content SSIM over 32 screenshots |
| Performance | 98.5 | 37 ratios normalised by host calibration (candidate 1.61 s on an idle host, reference 3.08 s), capped at 1; the normalised build and launch ratios are 2–39 in isim's favour |
| Stability | 97.4 | 37/38; ObjCMix `dispatch.barrier` differs between runs on isim (stable on Apple) |

Per app:

| App | Build | Probes equal | Screens (mean SSIM) |
|---|---|---|---|
| ProbeKit | ok | 83.3 % of 404 (2026-12-05: 59.4 %) | — |
| DataKit | ok (was blocked by NSNumber) | 96.6 % of 59 | — |
| ObjCMix | ok (was 7 header errors) | 87.5 % of 104 | — |
| Packages | ok (was blocked) | 100 % of 12 | — |
| MetalProbe | ok | 100 % of 9 comparable | — |
| Swift6Lab | ok | 100 % of 34 | — |
| Screens | ok | — | 0.945 (24) |
| Resources | ok | — | 0.954 (6; French strings now found) |
| SwiftUI-Kit (real app) | ok | — | 0.861 (2) |
| clean-architecture-swiftui | ok | — | build only |
| TCA Todos / SyncUps | fail | — | build only |

ProbeKit by area: Swift 100 %, CryptoKit 100 %, UIKit 90.5 % (71.5 %), Foundation 89.0 % (55.2 %), Core Graphics
64.3 %, System 50 % (20 %), SwiftUI 49.1 % (34 %). What is left, and why, is in [COMPATIBILITY.md](COMPATIBILITY.md);
the per-branch measurements are in [docs/isim-patches.md](docs/isim-patches.md).

Also run on 2026-12-06:

- **iOS 26 lane** (`macos-26`, Xcode 26.6, iOS 26.5; `ref7-ios26`): the whole corpus and the real-world apps build and
  run on Apple's side. Its apps (arm64, Apple SDK) are what the x86sim lane runs.
- **x86sim lane, iOS 26.5** (`x86sim-26`: `--backend x86sim --prebuilt ref7-ios26`, Apple's iOS 26.5 runtime under
  x86sim 0.11.0 with orchard's patches, CPU rendering, compared with `ref7b-ios26`, the same corpus re-run with the
  screenshots timed from the app's first appearance):

  | Score | Value | Detail |
  |---|---|---|
  | Framework | 98.1 | 621 probes: DataKit, Packages, Swift6Lab 100 %; ProbeKit 99.5 % of 403; ObjCMix 99.0 % of 104; MetalProbe 0 of 9 comparable (no Metal device in apps on iOS 26.5) |
  | Rendering | 99.1 | 32 screenshots: Screens 0.988 (24), Resources 0.9999 (6), SwiftUI-Kit 1.000 (2) |
  | Stability | 100 | 38/38 |
  | Compilation, runtime, performance | untested | Xcode-built apps; no test runs; no calibration on the x86sim side |

- **x86sim Linux builds** (`x86sim tool xcodebuild`, Apple's iOS 27.2 SDK from the user's Xcode.xip): all 8 corpus apps
  build; MetalProbe's shaders with Apple's Metal toolchain under Darling (its `default.metallib` has Xcode's five
  functions and versions). Linux-built and Xcode-built apps on the same device:
  ProbeKit 99.8 % of 403 probes identical, DataKit / Packages / Swift6Lab 100 %, ObjCMix 99.0 %.
- **x86sim on iOS 27.2** boots and runs the Screens app (`x86sim-27b`) and the Linux-built corpus apps; no iOS 27 Apple
  reference exists on GitHub's images yet, so nothing on 27.2 is scored.

### 2026-12-07 — fluidity: x86sim iOS 27.2 against Apple's iOS 26.5 Simulator

The new `fluidity` app (method above), Xcode 26.6 on `macos-26` (`ref-fluid2-ios26`) against the same app built on
Linux and run on x86sim iOS 27.2 on the CPU (`fluid-x86sim-27b`; medians of 3 launches; the host was shared with up to
five other phones, load 15-40). Not scored; the full table and the analysis are in
[docs/x86sim.md](docs/x86sim.md#fluidity-how-smooth-it-feels-measured-2026-12-07).

| | Apple | x86sim 27.2 CPU | x86sim, quietest launch |
|---|---|---|---|
| SwiftUI animation: fps in the app / on screen | 60.0 / — | 46.8 / 39.5 | 59.6 / 56.4 |
| SwiftUI animation: hitches in 5 s; main thread per frame | 0; 2.75 ms | 27; 17.5 ms | 1; 9.6 ms |
| Core Animation only: fps on screen | — (60 in the app) | 55.0 | 59.0 |
| Table scroll at 1200 pt/s: fps in the app / on screen | 60.0 / — | 55.8 / 19.8 | 59.6 / 31.2 |
| Touch → next frame (p50) | 15.2 ms | 13.1 ms | 12.2 ms |
| HID event → touch delivered (p50) | 12.1 ms | 44.3 ms | 33.1 ms |
| Launch to first appearance | 1.8 s | 38.9 s | 31.6 s |

What limits it: scrolling is capped by compositing on lavapipe (26-38 ms per frame); SwiftUI animation by translated
main-thread code (3.5-9× Apple's time per frame, 95 % guest code in x86sim's profile); the GPU path on WSL (Dozen) is
slower than lavapipe (about 40 ms per frame whatever it draws). On iOS 26.5, Apple's own version
(`fluid-x86sim-26`, load 13-23): animation 58.6 fps in the app and 58.2 on screen, Core Animation 59.0 on screen,
scroll 54.3 in the app and 29.1 on screen, launch 17.0 s; taps did not reach that phone yet.

The x86sim results, the recipe and the remaining differences are in [docs/x86sim.md](docs/x86sim.md).

## Running the reference

The workflow needs this repository on GitHub. macOS minutes are free on public repositories and limited on private
ones (GitHub bills macOS at 10× the Linux rate against the free allowance). The artifact contains only measurements
and screenshots of the corpus apps: no Xcode-built binaries and no Apple files. The legal review
([docs/audit/swift-toolchain-legal.md](docs/audit/swift-toolchain-legal.md) §4.4) asks for exactly this.

```bash
gh workflow run "reference (Xcode + iOS Simulator)" -f runner=macos-15 -f os=18
gh run download --name reference-xcode-ios18 --dir bench/results/reference-xcode-ios18
ios bench compare bench/results/<candidate> --reference bench/results/reference-xcode-ios18
```
