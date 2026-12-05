# Compatibility

Statuses:

- **validated**: matches Xcode + iOS Simulator in a reference comparison;
- **partial**: works, with measured differences;
- **unsupported**: fails, or differs in a way that breaks apps;
- **untested**: not compared with the reference yet (it may well work);
- **observed**: measured on the Linux backend alone. It is not a parity claim.

Until the first reference run ([BENCHMARKS.md](BENCHMARKS.md)), nothing can be *validated*. Every row says where its
evidence is. Backend: isim 0.36.0 plus orchard's patches (`orchard/fixes`), iPhone 16 Pro, iOS 18 emulation, on WSL2
(Kali, Intel Core Ultra 7 255HX).

## Build

| Feature | Status | Evidence |
|---|---|---|
| Swift app from `.xcodeproj` (XcodeGen-generated, `GENERATE_INFOPLIST_FILE`) | observed | corpus ProbeKit, Screens build (3.5 s / 1.1 s clean) |
| XCTest unit tests hosted in the app | observed | 9/9 ProbeKitTests outcomes as designed |
| Swift Testing (`@Test`, parameterised) | observed | 3/3 |
| XCUITest | observed | 2/2 (`tapButton`, label assertions) |
| Objective-C / C / C++ / Objective-C++ | untested in the corpus | corpus v2 (ObjCMix) in progress |
| SwiftPM dependencies, local packages, resources | untested in the corpus | corpus v2 (Packages) |
| Storyboard, XIB, asset catalog, String Catalog | untested in the corpus | corpus v2 (Resources) |
| Core Data model (`momc`), SwiftData | untested in the corpus | corpus v2 (DataKit) |
| Metal shaders (`.metal` → metallib) | untested in the corpus | corpus v2 (MetalProbe); isim compiles MSL to C++ for the CPU |
| Device builds (`iphoneos`, arm64), archives, IPA, App Store upload | unsupported on Linux | licence: [LIMITATIONS.md](LIMITATIONS.md) |
| Kotlin Multiplatform / Flutter / React Native | untested | ROADMAP M7 |

## SDK surface (does iOS code compile unchanged?)

| API | Status | Evidence |
|---|---|---|
| `ListFormatter.string(from:)` | fixed (was unsupported) | compile probe; Apple docs `func string(from: [Any]) -> String?`; isim patch 0568299b |
| `NSDictionary` / `NSArray` / `NSOrderedSet` Swift literals | fixed (was unsupported) | compile probe; Apple docs `init(dictionaryLiteral:)`, `init(arrayLiteral:)`; same patch |
| `NSSet` Swift array literal | unsupported, pending reference | compile probe `nsset_literal`; not in Apple's documentation snapshot |
| `UIViewRepresentable` / `UIViewControllerRepresentable` created outside the main actor (Swift 5 mode) | fixed, pending reference | compile probe; isim patch 0b21566d |
| `UIListContentConfiguration`, `UIBackgroundConfiguration` are structs | **unsupported** (classes in isim) | Apple docs list them as `struct`; probe `uikit.valueSemantics.*` gives `["changed","changed"]` on isim |
| `UIButton.Configuration` is a struct | observed correct | probe `uikit.valueSemantics.UIButtonConfiguration` = `["original","changed"]` |
| `NSNumber.intValue` is `Int32` | observed correct | compile probe |

## Behaviour (probes; values in `bench/results/<run>/probekit/probes.json`)

| Area | Status | Notes |
|---|---|---|
| Probe run | observed | 408 probes, none threw, identical across runs |
| `URL(string:)` with invalid characters | suspected unsupported | isim → `nil`; Apple documents percent-encoding for apps linked on iOS 17+ |
| Cocoa / URL error `localizedDescription` | suspected partial | isim: generic "The operation couldn’t be completed. (NSCocoaErrorDomain error 4.)" |
| `UINavigationBar.frame` | suspected partial | isim y = 0, height 106 (includes the status bar) |
| Screen, scale, safe areas (402×874 @3x, 62/34) | observed | |
| Control intrinsic sizes (UISwitch 51×31, UIStepper 94×32, …) | observed | to compare |
| Semantic colours (light/dark) | observed | systemBlue = (0, 0.4784, 1) |
| Formatters (date, number, list, measurement, relative) | observed | to compare; `.full` time style shows "EST" |
| JSON / property lists / keyed archives | observed | `JSONEncoder` escapes `/` as `\/`, like Apple's |
| Sandbox paths, `SIMULATOR_*` environment | observed | bundle runs in place (not under `Containers/Bundle/Application`) |

## Rendering (screenshots in `bench/results/<run>/screens/screens/`)

| Screen group | Status | Notes |
|---|---|---|
| 18 screens light + 6 dark | observed | rendered, no crash, still between 3.0 s and 3.8 s |
| Status bar | partial | real clock time; needs a fixed-time override (ROADMAP M4) |
| Controls | partial | "Bordered" label wrapped by a rounding error (auto-hyphen fixed; wrap remains) |
| Sheets | partial | content not centred |
| SF Symbols | partial | stand-in glyphs (Apple's symbols cannot be redistributed); multicolour missing |
| Typography | untested | fonts are not SF Pro (licence); metrics emulated |

## Simulator features (through `ios` / MCP / isim script commands)

| Feature | Status |
|---|---|
| Touch, multi-touch, drag, pinch, rotate | observed (isim script commands) |
| Keyboard input, hardware keys | observed |
| Rotation, appearance, locale, location, push notifications, deep links | observed (isim) |
| Accessibility tree with refs, VoiceOver simulation | observed |
| Screenshots | observed; video = periodic screenshots + ffmpeg |
| Logs and crash backtraces | observed |
| Device-data snapshots and restore | observed (`ios simulator snapshot`) |
| LLDB debugging | unsupported (ROADMAP M6) |
| In-process hot reload | unsupported (rebuild + relaunch instead) |
