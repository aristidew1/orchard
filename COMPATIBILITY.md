# Compatibility

Statuses:

- **validated**: matches Xcode + iOS Simulator in a reference comparison;
- **partial**: works, with measured differences;
- **unsupported**: fails, or differs in a way that breaks apps;
- **untested**: not compared with the reference yet.

Reference: Xcode 26.3 (Swift 6.2.4, the same compiler as isim), iOS 18.6 simulator runtime, iPhone 16 Pro, on a GitHub
`macos-15` runner (2026-12-05). Candidate: isim 0.36.0 plus orchard's patches (`orchard/fixes`), WSL2. Evidence:
`bench/results/<run>/comparison-vs-<reference>.json`; numbers in [BENCHMARKS.md](BENCHMARKS.md).

## Build

| Feature | Status | Evidence |
|---|---|---|
| Swift / SwiftUI / UIKit app from `.xcodeproj` (`GENERATE_INFOPLIST_FILE`) | validated | ProbeKit and Screens build on both |
| Swift 6 language mode, strict concurrency | validated | Swift6Lab builds with 0 errors and 0 warnings on both |
| Metal shaders (`.metal` → `default.metallib`) | validated | MetalProbe builds on both |
| Storyboard, XIB, asset catalog, String Catalog | validated (build) | Resources builds on both; French strings missing at run time (below) |
| Objective-C / Objective-C++ / C app | unsupported | ObjCMix builds with Xcode; isim lacks `initWithFormat:locale:`, `scanDecimal:`, `isSupersetOfSet:`, `NSFilePathErrorKey`, `objc_removeAssociatedObjects`; `characterSetWithRange:` has the wrong return type (bench/corpus.d/EXTRA-REPORT.md) |
| Core Data model (`momc`) + SwiftData | unsupported (isim) | DataKit builds with Xcode only with `NSNumber.intValue` (Apple's Swift name), which isim imports as `Int32` |
| SwiftPM remote packages + local package + static library + framework | unsupported (isim) | builds and runs with Xcode (12 probes); isim: no `-Swift.h` for a Swift-only static library, no `ditto`, no `lgamma_r` |
| `DISPATCH_APPLY_AUTO` | fixed (isim patch `3a81033e`) | ObjCMix build error |
| `DERIVED_SOURCES_DIR` in script phases | fixed (isim patch `7fff3fd2`) | Packages build error |
| Info.plist generation | partial | isim writes no `CFBundleDevelopmentRegion`, `LSRequiresIPhoneOS`, `DTPlatformName`, `UISceneConfigurations`; Xcode's `DT*` build metadata is deliberately not forged |
| Bundle layout | partial | isim writes no `PkgInfo`; no `_CodeSignature` (ad-hoc signing); no `.debug.dylib` split (Xcode 16+ Debug) |
| Binary ABI | unsupported (by design) | undefined-symbol overlap 0.56: Apple's SDK has value types where isim has classes (`UIListContentConfiguration`, `UICellAccessory.DisplayedState`), `CGFloat` in CoreGraphics, `__shared` parameters. Xcode-built binaries cannot run on isim |
| Device builds, archives, IPA | unsupported on Linux | licence ([LIMITATIONS.md](LIMITATIONS.md)) |
| Kotlin Multiplatform / Flutter / React Native | untested | ROADMAP M7 |

## SDK surface (compile probes; Xcode 16.4 and 26.3 agree on all of them)

| API | Status |
|---|---|
| `ListFormatter.string(from:)` | validated after patch `0568299b` |
| NSDictionary / NSArray / NSOrderedSet / NSSet Swift literals | validated after patches `0568299b`, `d6cc7f58` |
| `UIViewRepresentable` created outside the main actor (Swift 5 mode) | validated after patch `0b21566d` |
| `NSCoder.string(for:)` overloads | validated |
| `NSNumber` Swift names (`intValue: Int`, `int32Value`, …; no `integerValue`) | **unsupported**: isim has the Objective-C names (ROADMAP M2, top priority) |
| `NSStringFromCGRect` & co. unavailable in Swift | partial: isim exposes them, so non-portable code compiles |
| `UIListContentConfiguration`, `UIBackgroundConfiguration` are structs | **unsupported**: classes in isim (reference semantics, measured) |

## Behaviour (ProbeKit: 403 probes compared; framework score 59.4)

| Area | Agreement | Main differences (Apple → isim) |
|---|---|---|
| Swift standard library | **100 %** | — |
| CryptoKit | **100 %** | — |
| Swift concurrency, Observation, Combine (Swift6Lab) | **100 %** (34/34) | — |
| Metal compute (MetalProbe) | 100 % (5/5 comparable; 14 probes now run on Apple) | the simulator rejects linear textures over shared buffers; isim allows them |
| UIKit metrics | 71.5 % | text heights rounded to whole points (20.333 → 21); `UINavigationBar.frame` (y 56.33, h 44 → y 0, h 106); `UISwitch` 49×31 → 51×31; `UISegmentedControl` 89×31 → 96×32; compact `UIDatePicker` has no intrinsic size on Apple; list cell margins; Dynamic Type accessibility `largeTitle` 60 → 106; elevated dark backgrounds (0.11 grey → black) |
| Core Graphics | 64.3 % | antialiasing and gradient interpolation (cairo vs Quartz) |
| Foundation | 55.2 % | number formatters (24 probes), date formatters (17: `.full` uses "Eastern Standard Time", not "EST"), Cocoa error messages ("The file doesn’t exist."), nested `description` indentation, Arabic-Indic digits for `ar_EG`, `de_CH` grouping `’`, URL host with invalid characters (nil on Apple) |
| SwiftUI layout | 34.0 % | the same text rounding; buttons 51.67×34.33 → 51×35; `Gauge` 47 → 35 tall; default `VStack` spacing between texts; SF Symbols' widths (stand-in glyphs) |
| System | 20 % | the app runs in place rather than from `Containers/Bundle/Application/<UUID>`; `SIMULATOR_*` environment set; file attribute keys; the main thread's name ("" → "main") |

## Tests

| | Status |
|---|---|
| XCTest (pass, fail, skip, expected failure, async, expectations, `measure`) | validated: 9/9 outcomes match |
| Swift Testing (incl. parameterised) | validated: 3/3 |
| XCUITest | validated: 2/2 |

## Rendering (24 Screens + 6 Resources screenshots, mean content SSIM 93.5 / 94.1)

| Screens | Status |
|---|---|
| layout, shapes, canvas (geometry, gradients, strokes) | validated (SSIM 0.997–0.999) |
| tabs, materials light / dark | validated (≥ 0.98; blur differs on ~15 % of pixels in materials) |
| storyboard, XIB | partial (0.97–0.98) |
| alert, sheet, uikit-navigation | partial (0.96; sheet dimming colour differs) |
| controls, lists, forms, colours, tables, collections, navigation | partial (0.87–0.93: fonts, `.bordered` buttons ~9 pt narrower so labels wrap) |
| typography, symbols | partial (0.86–0.90: SF Pro and SF Symbols cannot be redistributed) |
| localization | partial (0.84: French strings missing on isim via `Bundle(path:)`) |
| status bar | validated after patch `149c0f4f` (fixed 9:41, as `simctl status_bar override`) |

## Simulator features (through `ios` / MCP / isim script commands)

| Feature | Status |
|---|---|
| Touch, multi-touch, drag, keyboard, rotation, appearance, locale, location, push, deep links, VoiceOver simulation | available (isim); untested against the reference |
| Accessibility tree with refs | available; used by XCUITest (validated outcomes) and the MCP server |
| Screenshots | validated geometry at native 3x |
| Logs, crash backtraces, device snapshots | available |
| LLDB debugging, in-process hot reload | unsupported (ROADMAP M6) |
