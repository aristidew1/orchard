# orchard's patches to isim

Branch `orchard/fixes` of a clean clone of `kolabs-dev/isim`, based on the tag `v0.36.0` (`a9d8a1b8`). On the
development host the clone is `/root/work/isim` in WSL; build it with
`scripts/build-isim.sh /root/work/isim orchard/fixes`. Each commit is one topic, carries a test in isim's suites and
updates the framework page, as isim's AGENTS.md asks, so it can be proposed upstream as one pull request.

| Commit | Topic | Evidence | Test | Status |
|---|---|---|---|---|
| `0568299b` | Foundation: `ListFormatter.string(from:)` (was `string(fromItems:)`); Swift literals for `NSArray`, `NSOrderedSet`, `NSDictionary` | compile probes `listformatter_string_from`, `nsdictionary_literal`; ProbeKit did not compile; Apple docs list `func string(from: [Any]) -> String?`, `init(arrayLiteral:)` (NSArray, NSOrderedSet), `init(dictionaryLiteral:)` (NSDictionary) | SwiftFoundationTest `literalAndNameChecks` | applied; ProbeKit builds |
| `0b21566d` | SwiftUI: `UIViewRepresentable` / `UIViewControllerRepresentable` are `@MainActor @preconcurrency` | compile probe `representable_nonisolated_init`; isim's other SwiftUI protocols already carry `@preconcurrency` | compile probe | applied; to be confirmed by the reference |
| `45748e7c` | Text: no automatic hyphen at intra-word line breaks | screenshot `controls-light`: "Bordere-d"; CoreText hyphenates only with a hyphenation factor (0 by default) | screens re-run | applied |
| `149c0f4f` | Status bar: fixed time with `ISIM_STATUS_TIME` (simctl `status_bar override --time`) | status bar showed the wall clock in every screenshot; the reference fixes 9:41 | `ui/test_status_time.py` (new) | applied |
| `4ec02c23` | Text: a width a rounding error short of the text's own does not wrap it; `test_coretext` expectation updated | screenshot `controls-light` after `45748e7c`: "Bordere/d", "Promine/nt" on two lines | `ui/test_coretext.py`, screens re-run | applied |
| `8c1d4a92` | Foundation: `URL(string:)` percent-encodes invalid characters (iOS 17 linking) | probe `foundation.url.space` = nil on isim; the reference gives `https://example.com/a%20b` | SwiftFoundationTest | applied; the host case is corrected by the next URL commit |
| `2d6697b5` | Text: drop the 1 pt wrap tolerance of `4ec02c23` | screenshot after `4ec02c23` still wraps; Apple's `.bordered` button is ~9 pt wider: the cause is the layout | screens re-run | applied (correction) |
| `d6cc7f58` | Foundation: NSSet array literal | compile probe `nsset_literal` compiles with Xcode 16.4 and 26.3 | SwiftFoundationTest | applied, validated |
| `3a81033e` | Dispatch: `DISPATCH_APPLY_AUTO` | corpus ObjCMix build error; ObjCMix builds with Xcode | build | applied |
| `7fff3fd2` | isim build: `DERIVED_SOURCES_DIR` for script phases | corpus Packages build error | build | applied |
| `139b5271` | Foundation: `URL(string:)` does not percent-encode an invalid host | the reference gives nil for `https://exa mple.com/`; `8c1d4a92` encoded it | SwiftFoundationTest | applied |

## Second round (2026-12-06): ten work branches, merged into `orchard/fixes`

Ten agents worked in parallel, one git worktree and branch each (`wt/<area>`, from `139b5271`), against the Apple
reference (Xcode 26.3, iOS 18.6). The integrator reviewed and merged them one by one, rebuilt and ran the full suite
after each group. The pushed head is `3bc656a7` (aristidew1/isim, branch `orchard/fixes`). Measured effect of each
branch on its own, before merging (the merged numbers are in [BENCHMARKS.md](../BENCHMARKS.md)):

| Branch | Measured on its own (Apple reference) | ABI |
|---|---|---|
| `wt/nsnumber` | NSNumber has Apple's Swift names (`intValue: Int`, `int32Value`, …; `integerValue` renamed with Xcode's diagnostic), exact `as?` bridging; ObjCMix builds (was 7 header errors) and 83 of 108 probes equal; `lgamma_r`; `NSStringFromCGRect` unavailable in Swift | 9 property descriptors allowlisted (key paths such as `\NSNumber.int32Value` must be rebuilt); old entry points kept with `@_silgen_name` |
| `wt/fmt` | 49 → 84 of 101 formatter / locale / calendar / time-zone probes equal; the 17 left are CLDR data (host ICU 78 vs Apple's ICU 74 with Apple's edits), documented, not hard-coded | none |
| `wt/fnd` | 22 probes fixed (Cocoa error texts, `NSError` description, collection descriptions, string case / encodings / folding / Finder order, URL, JSON, KVC, Decimal, NSExpression, main thread name, file attributes); correctly rounded `cbrt` / `sinh` (CORE-MATH, MIT) | none |
| `wt/text` | SwiftUI probes 34 % → 49 %, UIKit 71.5 % → 79.7 %; screens mean SSIM 0.935 → 0.944 (typography 0.854 → 0.892, colours 0.91 → 0.96); the controls screen's buttons no longer wrap; SF's line metrics on the bundled OFL fonts | none |
| `wt/uikit` | UIKit probes 71.5 % → 80.1 %: control sizes, `UINavigationBar` (y 56.33, h 44 / 96), safe area, 8-bit colour alphas, elevated dark colours, `UIDevice.orientation`; `CGPathGetPathBoundingBox` | none |
| `wt/structs` | `UIListContentConfiguration`, `UIBackgroundConfiguration` and 10 more are Swift structs over copy-on-write storage (value semantics measured equal); list metrics of iOS 18 | 34 UIKit overlay symbols allowlisted (Swift apps using these configurations must be rebuilt) |
| `wt/build` | Packages builds and its 12 probes equal Apple's (with `lgamma_r`); `-Swift.h` for every Swift target; `ditto` for script phases; PkgInfo and Xcode's Info.plist keys (never Xcode/SDK build metadata); app containers laid out like Apple's Simulator (`Containers/Bundle/Application/<UUID>`); French strings found through `Bundle(path:)` | none |
| `wt/data` | DataKit 52 → 57 of 59 equal: batch update expressions, Decimal attributes, the SQLite store's `BETWEEN` strictness (raises like iOS), SwiftData batch-delete rule | none |
| `wt/rw` | swiftui-kit builds and launches; clean-architecture-swiftui builds; the TCA examples resolve and build their package graph up to SwiftUI's `ToolbarContent` shape (left); workspace local packages, `-package-name`, intent class files, `SwiftData.Query<Element, Result>`, `EnvironmentalModifier`, schedulers in Dispatch | 91 symbols allowlisted (`@Query`, Combine scheduler move, CoreMotion rename) |
| `wt/lldb` | Source-level debugging with Swift 6.2.4's LLDB: the loader publishes its Mach-O images like dyld (`dyld_all_image_infos`), Debug builds carry DWARF and `-add_ast_path`; `isim debug`; breakpoints, `bt`, `frame variable`, Swift `expr`/`po` | none |

Integration commits on `orchard/fixes`:

- `7ba6ef38` build graph: overlays depend on every isim overlay they import (a fresh parallel build failed on GameKit → CryptoKit).
- `57917e28` merge of `wt/nsnumber`: it and `wt/fmt` both implemented `initWithFormat:locale:`; kept `wt/fmt`'s ICU engine with `wt/nsnumber`'s MRC-correct methods and `%@` through `descriptionWithLocale:`.
- `ffcd5e2e`, `b46dc13c`: test positions re-measured where two branches moved the same view (storyboard stack, notes line).
- `3bc656a7` Foundation: numbers use the locale's minimum grouping digits (es_ES "1234 12.345"), settled by a new Apple probe (`foundation.grouping.locales`) after the two branches disagreed.

Every commit, per branch:

### `wt/nsnumber`: SDK surface: NSNumber Swift names, Objective-C header gaps

- `8f87a45f` Foundation: NSNumber bridges to Swift integers, Double and Bool exactly
- `13fc00b8` objc: block reference counts latch at their maximum instead of wrapping
- `c4f8af94` Foundation: NSPointerArray -compact only after a NULL was stored
- `14ae25b6` Foundation: non-literal compare: is canonical and diacritic-insensitive
- `ece83dd0` Foundation: -[NSScanner scanDecimal:] and NSFilePathErrorKey
- `877ab2e4` Foundation: initWithFormat:locale: formats numbers for the locale
- `94380438` Foundation: NSCharacterSet over every Unicode scalar, on the General Category
- `80158c50` UIKit: NSStringFromCGRect / CGPoint / CGSize are NSCoder.string(for:) in Swift
- `e3b716a4` objc: run C++ ivar constructors on instance creation; declare objc_removeAssociatedObjects
- `ebcf42d9` libSystem: lgamma_r, lgammaf_r and lgammal_r
- `76e22153` Foundation: NSNumber's Swift names from Apple's API notes

### `wt/fmt`: Foundation formatters, locales, calendars, time zones

- `15930c1e` Foundation tests: Apple's spacing for fr_FR percent and de_DE temperature
- `538029f7` Foundation: DateIntervalFormatter's skeleton is the date formatter's pattern
- `f3824a35` Foundation: MeasurementFormatter on ICU's unit patterns and display names
- `182ee086` Foundation: ByteCountFormatStyle chooses units as Foundation's format style
- `1956efa9` Foundation: localized numbers in String(format:locale:) and localizedStringWithFormat
- `0546cb2b` Foundation: Calendar's week follows its locale
- `595e90ac` Foundation: TimeZone abbreviations, names and GMT offsets as Foundation's
- `50ec3e3c` Foundation: DateFormatter uses ICU for every locale
- `025fc985` Foundation: NumberFormatter formats with ICU as CFNumberFormatter does
- `29b0c864` Runtime: host ICU calls for configured number formats and locale data strings

### `wt/fnd`: Foundation behaviour: errors, descriptions, strings, URL, JSON, KVC, libm

- `069ebe70` libSystem: correctly rounded cbrt and sinh (CORE-MATH)
- `75c2afcc` Foundation: main thread name, NSFileImmutable / NSFileAppendOnly
- `187b41c8` Foundation: decimal KVC averages, Decimal to Double, NSExpression and base64 lines as on iOS
- `8811fcce` Foundation: JSON numbers as iOS writes them
- `1bbde3f7` Foundation: relative URLs keep their base; URL path operations keep the rest; scheme case; percent encoding
- `670815ad` Foundation: string case, encodings, width folding, transforms and Finder order as on iOS
- `a2ec1413` Foundation: collection and Locale descriptions as on iOS
- `5dd28395` Foundation: error texts as on iOS (NSError providers and description, file errors, URLError)

### `wt/text`: Text metrics and SwiftUI layout

- `a57560c4` isim tests: frames and positions with iOS's text metrics
- `3b6f86d9` SwiftUI: one-line texts keep plain text; rich text runs sized on the pixel grid
- `5d57a768` SwiftUI: a detent sheet's content is centred in the card
- `8ba107f8` SwiftUI: borderless buttons draw their label in the tint
- `899ea900` SwiftUI: a stack placed in its own size keeps its views' ideal sizes
- `1edbff4c` SwiftUI: text sized like iOS (text-style fonts, pixel grid, line spacing, stacked texts)
- `fdf2d27b` UIKit: text sizes on the pixel grid, unrounded string sizes, font leading per line
- `a310d55c` UIKit: UIFont metrics and Dynamic Type sizes from San Francisco and iOS's tables
- `4e7f9cbd` isim fonts: San Francisco's line metrics for the bundled UI fonts

### `wt/uikit`: UIKit controls, colours, bars and safe area; Core Graphics

- `9dca3b0a` docs: UIKit and CoreGraphics rows for the iOS 18 metrics, safe area model and path bounds
- `a9353d4b` UIKit: an active search bar takes the navigation bar's place below the status bar
- `3a92bb71` UIKit: UITableView self-sizes by default; plain tables pad their section headers by 22 pt
- `9f1e7f8b` UIKit: setDefaultContentInsets() stays in UIButtonConfiguration's extras category
- `39390a61` CoreGraphics: arcs end exactly on the axes; CGPathGetPathBoundingBox leaves control points out
- `a286af17` UIKit: the safe area as UIKit computes it: bars as content overlay, the navigation bar below the status bar
- `b0acff79` UIKit: Auto Layout frame sizes in whole pixels
- `ab0ac283` UIKit: iOS 18 control metrics (switch, segmented control, slider, page control, compact date picker, large buttons)
- `5278ec77` UIKit: UIView is opaque by default and its layer rounds continuously (iOS 18)
- `92a758e5` UIKit: UIDevice.orientation is unknown until orientation notifications are on
- `3429e128` UIKit: semantic colours with Apple's 8-bit alphas, dark link, elevated and contrast levels

### `wt/structs`: UIKit configuration types as Swift structs

- `c1b34dc1` UIKit: list content configuration defaults and content view margins of iOS 18
- `c8c3d26e` UIKit: configuration types are Swift structs, as on iOS

### `wt/build`: isim build, bundles and app containers

- `01262c91` Runtime: SIMULATOR_ARCHS, SIMULATOR_BOOT_TIME and SIMULATOR_LEGACY_ASSET_SUFFIX
- `49274555` Runtime: app containers laid out like Apple's Simulator
- `38684722` isim build: Info.plist keys and PkgInfo as Xcode writes them
- `4704cd9c` Foundation: CFBundleNumericVersion in Bundle.infoDictionary
- `43cccbb2` Foundation: Bundle lookups and localizations as Core Foundation does them
- `19fa75b4` isim build: the generated Objective-C header for every Swift target
- `83ba201f` isim build: ditto for script phases

### `wt/data`: Core Data and SwiftData

- `45aee09c` SwiftData: a batch delete that would nullify a mandatory inverse fails, as on iOS
- `86563caa` Foundation: an exception raised in a Swift async function no longer crashes recording its call stack
- `861ee7a1` CoreData: the SQLite store raises for BETWEEN with an array of values, as iOS does
- `a0af8ab1` Foundation: a {...} literal in a predicate format is an aggregate expression
- `59681952` CoreData: NSBatchUpdateRequest computes expression values from each row
- `da4b788b` CoreData: Decimal attributes are NSDecimalNumber, as on iOS
- `a9e98b1c` Foundation: NSPredicate(format:_:) passes an object argument as itself

### `wt/rw`: Real-world apps (SwiftUI-Kit, clean-architecture-swiftui, TCA examples)

- `0c916365` SwiftUI: Text("literal") prefers the LocalizedStringKey initializer
- `f628b971` Foundation: StringProtocol.contains(_:)
- `77eb9cdb` isim build: package targets at the package's own deployment target
- `ee98e1a8` SwiftData: Query<Element, Result> and the @Query macros
- `8c7da43b` SwiftUI: API surface of real-world apps (EnvironmentalModifier, iOS 13 forms, NavigationView columns)
- `6508ecdd` Dispatch, Foundation, Combine: the schedulers where Apple's SDK declares them
- `f665d40c` SwiftUI: withAnimation and withTransaction are not isolated to the main actor
- `e4f9940e` CoreLocation: CLRegionState is frozen, like the imported NS_ENUM
- `d57773aa` CoreMotion: CMDeviceMotion.SensorLocation, CMFallDetectionEvent
- `2f14d921` Foundation: StringProtocol.appending(_:), NSExceptionName as a struct
- `9cd83508` Darwin: os_unfair_lock with import Darwin, and a MachO module
- `f1db44ab` isim build: Swift packages as Xcode and SwiftPM build them
- `122ae30b` isim build: intent classes in Xcode's file layout

### `wt/lldb`: Debugging with LLDB

- `dfe6bf47` isim debug: LLDB with isim's support; isim run --wait-for-debugger
- `d19a0b9f` isim build: debug information for Swift in Debug; the module's path for LLDB (-add_ast_path)
- `b969ede9` Loader: list the Mach-O images for debuggers, as dyld does; ISIM_WAIT_FOR_DEBUGGER

## Regression check (2026-12-05, WSL2 Kali, Swift 6.2.4, LLVM 22)

| Run | Result |
|---|---|
| Full isim suite with the three commits above | 1331 passed, 23 failed, 12 errors, 40 skipped (4 min 20 s) |
| The 34 failing tests rerun on pristine v0.36.0 (worktree `/root/work/isim-base`) | 21 failed, 12 errors, **1 passed** |

The only test that passes on v0.36.0 and fails with the patches is `ui/test_coretext.py`. Its "break word 5
char 11" expectation counted the hyphen Pango used to insert, which CoreText never draws. Without it, 12 characters
fit in 120 pt with isim's font, and the test is updated with that explanation (next commit). Every other failure is
the same on pristine v0.36.0. They come from this host: PDF, CoreImage, camera and video libraries, WebKitGTK,
network, and Kali's libxml2 2.16 (Swift 6.2.4's `swift-package` needs `libxml2.so.2`; `XMLParser`'s error code for a
malformed document differs).

Still to run before proposing upstream: `OS_MATRIX=1`, `abi-check.py`, `portability-check.py`, and the suite on
isim's CI image (Ubuntu 24.04).

## Regression check (2026-12-06, the ten branches merged, `80527896` + `3bc656a7`)

| Run | Result |
|---|---|
| Full isim suite (`ISIM_TEST_JOBS=8`) | 1360 passed, 25 failed, 12 errors, 44 skipped (5 min 27 s) |
| `abi-check.py` | OK (deliberate breaks allowlisted, above) |
| `portability-check.py` | OK (43 items left for other hosts) |

Compared with the 2026-12-05 baseline, four failures are new, all environmental on this host: three new
`test_build_local_packages` tests run `swift-package`, which needs `libxml2.so.2` (they pass with
`LD_LIBRARY_PATH=/opt/libxml2/lib`), and `test_web` (WebKitGTK). Every other failure is on the baseline list (PDF,
CoreImage, camera, media, network, WebKit, XMLParser with Kali's libxml2, de_CH grouping with host ICU 78 data).
