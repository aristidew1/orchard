# Compatibility

Statuses:

- **validated**: matches Xcode + iOS Simulator in a reference comparison;
- **partial**: works, with measured differences;
- **unsupported**: fails, or differs in a way that breaks apps;
- **untested**: not compared with the reference yet.

Reference: Xcode 26.3 (Swift 6.2.4, the same compiler as isim), iOS 18.6 simulator runtime, iPhone 16 Pro, on a GitHub
`macos-15` runner. Candidate: isim 0.36.0 plus orchard's patches (`orchard/fixes` at `3bc656a7`), WSL2. Evidence:
`bench/baselines/2026-12-06/comparison-final-vs-xcode26.3-ios18.6.json`; numbers in [BENCHMARKS.md](BENCHMARKS.md).
Last measured 2026-12-06.

## Build

| Feature | Status | Evidence |
|---|---|---|
| Swift / SwiftUI / UIKit app from `.xcodeproj` (`GENERATE_INFOPLIST_FILE`) | validated | ProbeKit, Screens build on both |
| Swift 6 language mode, strict concurrency | validated | Swift6Lab builds with 0 errors and 0 warnings on both |
| Metal shaders (`.metal` → `default.metallib`) | validated | MetalProbe builds on both |
| Storyboard, XIB, asset catalog, String Catalog | validated | Resources builds on both; French strings found at run time through `Bundle(path:)` |
| Objective-C / Objective-C++ / C app | validated (build) | ObjCMix builds on both (7 missing declarations added to isim's headers and runtime) |
| Core Data model (`momc`) + SwiftData | validated (build) | DataKit builds on both (`NSNumber.intValue` is Apple's `Int` on isim too) |
| SwiftPM remote packages + local package + static library + framework | validated | Packages builds on both; `-Swift.h` for Swift targets, `ditto` in script phases, `lgamma_r` |
| Workspaces with local packages, `Package@swift-X.swift`, `-package-name`, package traits | partial | the TCA examples resolve and compile their dependency graph on isim; they stop at SwiftUI's `ToolbarContent` shape |
| Swift macros from packages (swift-syntax plugins) | partial | TCA's dependencies with macros build on isim; TCA itself is not reached yet |
| Intent definitions (`.intentdefinition`) | validated (build) | SwiftUI-Kit's widget builds on both; classes generated in Xcode's file layout |
| Info.plist generation | partial | Xcode's keys isim can state truthfully are written (`CFBundleDevelopmentRegion`, `LSRequiresIPhoneOS`, `DTPlatformName`, scene manifest, launch screen); Xcode's `DT*` build metadata is deliberately not forged |
| Bundle layout | partial | `PkgInfo` written; no `_CodeSignature` (ad-hoc signing); no `.debug.dylib` / `__preview.dylib` split (Xcode 16+ Debug) |
| Binary ABI | unsupported (by design) | Apple's SDK binaries and isim's are different implementations: Xcode-built binaries cannot run on isim (they can on the opt-in x86sim backend) |
| Device builds, archives, IPA | unsupported on Linux | licence ([LIMITATIONS.md](LIMITATIONS.md)) |
| Kotlin Multiplatform framework (KGP `embedAndSignAppleFrameworkForXcode`, static or dynamic), x86sim path | partial | KotlinKit against Xcode 26.6 on `macos-26`: static frameworks with byte-identical machine code in all 312 objects, identical symbols (52,923 exported), header, module map and Info.plist; differences in DWARF, the recorded SDK version and the archive index. On Apple's iOS 26.5 and 27.2 runtimes (x86sim, with `patches/x86sim/symbolication-self-suspend.diff`), 81 / 81 scored probes identical to Apple's iOS 26.5 Simulator, Linux-built and Xcode-built app alike; Kotlin frames of the static framework name functions (Swift frames have file and line); Apple's full trace not measured. [docs/kotlin.md](docs/kotlin.md) |
| Flutter / React Native | untested | ROADMAP M7 |

## Real-world apps (pinned commits, `bench/corpus.d/realworld.toml`)

| App | Status | Evidence |
|---|---|---|
| SwiftUI-Kit (SwiftUI controls catalogue; watch and widget targets) | partial | builds and launches on both; first screen SSIM 0.861 (fonts, SF Symbols stand-ins) |
| clean-architecture-swiftui (SwiftUI, SwiftData, SPM) | validated (build) | builds on both |
| swift-composable-architecture 1.26.2 Todos, SyncUps | unsupported (isim) | build with Xcode; on isim they stop at `ToolbarContent` / `TableColumnContent` / `State` isolation differences (ROADMAP M2) |

## SDK surface (compile probes; Xcode 16.4 and 26.3 agree on all of them)

| API | Status |
|---|---|
| `ListFormatter.string(from:)` | validated |
| NSDictionary / NSArray / NSOrderedSet / NSSet Swift literals | validated |
| `UIViewRepresentable` created outside the main actor (Swift 5 mode) | validated |
| `NSCoder.string(for:)` overloads | validated |
| `NSNumber` Swift names (`intValue: Int`, `int32Value`, …; no `integerValue`) and exact `as?` bridging | validated |
| `NSStringFromCGRect` & co. unavailable in Swift | validated (Xcode's diagnostic reproduced) |
| `UIListContentConfiguration`, `UIBackgroundConfiguration` and 10 more are structs | validated (value semantics measured) |
| Kinds of other types (`Notification`, `UITrait*`, `DispatchSource`, Network) | unsupported: 139 kind mismatches left ([docs/audit/kind-mismatches.md](docs/audit/kind-mismatches.md)) |

## Behaviour (API probes; framework score 86.7 over 622 probes)

| Area | Agreement | Main differences left (Apple → isim) |
|---|---|---|
| Swift standard library | **100 %** | `tan(1.5)`: Apple's last digit is not the correctly rounded one; isim's is |
| CryptoKit | **100 %** | — |
| Swift concurrency, Observation, Combine (Swift6Lab) | **100 %** (34/34) | — |
| Metal compute (MetalProbe) | **100 %** (9 comparable) | the simulator rejects linear textures over shared buffers; isim allows them |
| SwiftPM targets (Packages) | **100 %** (12/12) | — |
| Core Data, SwiftData (DataKit) | 96.6 % (57/59) | `hasChanges` after `refresh(_:mergeChanges: false)`; the text of one SwiftData error |
| UIKit metrics | 90.5 % | segmented-control width and button widths (text widths); text-field height 34 vs 35; table header heights; SF Symbol sizes |
| Foundation | 89.0 % | CLDR data versions (host ICU 78 vs Apple's ICU 74 with Apple's edits: `de_CH` grouping `’`, `ja_JP` yen sign, Arabic and medium date patterns); `TimeZone(identifier: "UTC")` is "GMT" on Apple |
| Objective-C runtime and Foundation from Objective-C (ObjCMix) | 87.5 % (104) | `objCType` of literals (`c`, `s`, `i`… on Apple, `q`/`d` on isim); concrete class-cluster names in exception reasons; `dispatch.barrier` ordering not reproducible on isim |
| Core Graphics | 64.3 % | antialiasing coverage, gradient sampling, colour conversion precision (cairo vs Quartz) |
| System | 50 % | `SIMULATOR_*` keys isim cannot fill truthfully; the device name |
| SwiftUI layout | 49.1 % | glyph widths (the open fonts are narrower than SF Pro: "Hello, World!" 93.1 vs 97.2 pt); `Gauge`; `TextField` height; symbol sizes. Heights now match iOS's text metrics |

## Tests

| | Status |
|---|---|
| XCTest (pass, fail, skip, expected failure, async, expectations, `measure`) | validated: 9/9 outcomes match |
| Swift Testing (incl. parameterised) | validated: 3/3 |
| XCUITest | validated: 2/2 |

## Rendering (mean content SSIM 94.1 over 32 screenshots)

| Screens | Status |
|---|---|
| layout, shapes, canvas (geometry, gradients, strokes) | validated (SSIM 0.997–0.999) |
| tabs, materials light / dark | validated (0.983–0.987; blur differs on part of the pixels in materials) |
| colours light / dark | validated (0.976–0.978) |
| storyboard, XIB, asset catalog (Resources) | partial (0.963–0.984) |
| alert, sheet, UIKit navigation | partial (0.960–0.968: sheet detent height 437 vs 464 pt, dimming colour) |
| controls, lists, forms, tables, collections, SwiftUI navigation | partial (0.869–0.946: glyph widths, list row heights in dark mode; the `.bordered` buttons no longer wrap) |
| localization screen (Resources) | partial (0.852: the French strings are found now; SwiftUI `Grid` does not wrap long cells like iOS) |
| typography, symbols | partial (0.900: SF Pro and SF Symbols cannot be redistributed) |
| SwiftUI-Kit's first screen (real app) | partial (0.842 dark, 0.880 light) |
| status bar | validated (fixed 9:41, as `simctl status_bar override`) |

## Simulator features (through `ios` / MCP / isim script commands)

| Feature | Status |
|---|---|
| Touch, multi-touch, drag, keyboard, rotation, appearance, locale, location, push, deep links, VoiceOver simulation | available (isim); untested against the reference |
| Accessibility tree with refs | available; used by XCUITest (validated outcomes) and the MCP server |
| Screenshots | validated geometry at native 3x |
| App containers (`Containers/Bundle/Application/<UUID>`, `Data/Application/<UUID>`, `CFFIXED_USER_HOME`, `TMPDIR`) | validated (`system.paths` equal) |
| Logs, crash backtraces, device snapshots | available |
| LLDB debugging (`ios debug`): source breakpoints, `bt`, `frame variable`, Swift `expr` / `po` | available (verified on ProbeKit); Objective-C expressions unsupported |
| In-process hot reload | unsupported (ROADMAP M6) |
| Apple's own runtime (x86sim backend, opt-in, personal use) | partial, and the closest to Apple. Against Apple's iOS 26.5 Simulator, with every app built on Linux: framework 99.7 (718 probes, KotlinKit included), rendering 99.9 (Screens), tests 100 (14/14), compilation 85.7, stability 100, performance 45.1 (2026-12-08, Xcode 26.6's SDK and Swift 6.3.3). With the Xcode-built apps: framework 99.9. Remaining gaps: Kotlin frames of a static framework without file and line (Apple's not measured); AVPlayer video on 26.5; launches are slower (translated code). iOS 27.2 runs but has no Apple reference. [docs/x86sim.md](docs/x86sim.md) |
