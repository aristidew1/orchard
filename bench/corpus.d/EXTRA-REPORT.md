# Extra corpus apps: isim results and gaps

Six new apps in `bench/corpus/` are registered in `bench/corpus.d/extra.toml`. Each one is an XcodeGen spec
(`project.yml`) plus its generated and committed `.xcodeproj`, written for Apple's SDK: Xcode 16/26, iOS Simulator,
deployment target iOS 17.0, iPhone only, bundle ids `dev.orchard.bench.<Name>`. All of them use Swift 5 mode
except Swift6Lab. **No Xcode reference exists yet.** Every statement below about Apple's behaviour is either an
API's presence in Apple's documentation snapshot (`isim/data/apple-api/apple-api.json.gz`, rows quoted as
`docPath | declaration | iOS availability`) or is marked as *expected*, to be confirmed by the macOS reference run.

isim used: `/root/work/isim/isim/out/bin/isim` 0.36.0, rebuilt from fixes2 (log EXIT=0) for the full run. ObjCMix
and Packages were re-run after the fixes3 rebuild (EXIT=0): results in `/var/tmp/orchard-results/corpus-extra-fixes3`.
Both still fail, now on the next gaps listed below.

Bench run: `scripts/ios bench run --backend isim --apps objcmix datakit metalprobe swift6lab packages resources
--run-id corpus-extra --no-compile-probes` with `ORCHARD_SCRATCH=/var/tmp`. Results were written to
`/var/tmp/orchard-results/corpus-extra` (WSL), not into the repo.

How gaps were found: isim stops at the first file that fails to build. To see past that point, each failing app was
also built from a scratch copy in `/var/tmp/orchard-diag/<App>`, with the missing declarations shimmed in that copy
only. That copy shows the later compile errors and whether the runtime implements the API. None of these shims are
in the committed apps.

| app | kind | isim build | isim run |
|---|---|---|---|
| objcmix | probe | **FAILED** (8 header gaps; `DISPATCH_APPLY_AUTO` since fixed in isim, 7 remain) | diag build: 108 probes, no crash; 2 runtime gaps |
| datakit | probe | ok (1.5 s, 0 warnings) | 59 probes ×2, stable, no crash; 2 wrong values |
| metalprobe | probe | ok | 14 probes ×2, stable, no crash; no gap seen |
| swift6lab | probe | ok, **0 errors** in Swift 6 mode | 34 probes ×2, stable, no crash; no gap seen |
| packages | probe | **FAILED** (static-library header phase; then a link error; `DERIVED_SOURCES_DIR` since fixed in isim) | diag build: 12 probes, no crash |
| resources | screens | ok | 6/6 shots (4 light + 2 dark), still, no crash; 1 runtime gap |

---

## 1. ObjCMix (`corpus/ObjCMix`, probe)

**What it covers.** An Objective-C UIKit app: `main.m`, AppDelegate and SceneDelegate in Objective-C, and a scene
manifest in `Info.plist` that is merged with `GENERATE_INFOPLIST_FILE`. It also has one Objective-C++ file
(`CxxProbes.mm`) and one plain C file (`cprobes.c`). `OPProbe.m` is the Objective-C version of ProbeCore: JSON is
built from C strings with a hand-written escaper (no NSJSONSerialization, no `-description`), and doubles are printed
as the shortest representation that round-trips.

The probes cover:
- **Objective-C runtime:** `class_getName`, superclasses and metaclasses, `respondsToSelector:`, protocols, sorted
  method, property and ivar lists, type encodings.
- **Method manipulation:** `method_exchangeImplementations` on a file-private class, `imp_implementationWithBlock`,
  `class_addMethod`, `objc_allocateClassPair`.
- **Associated objects:** retain, copy and assign policies, and release together with the host.
- **Exceptions:** `@try/@catch/@finally` with name, reason and userInfo; nested exceptions and rethrow;
  `NSRangeException`, `NSInvalidArgumentException` and `NSUnknownKeyException`.
- **ARC:** weak references zeroing; weak NSHashTable, NSMapTable and NSPointerArray; dealloc order.
- **Blocks:** `__block` capture versus capture by value, heap copies, block classes, recursion.
- **NSString formatting:** `%@` with nil, `%ld`, `%.2f` (including halfway ties), `%C`, `%S`, positional arguments,
  and `initWithFormat:locale:`.
- **Strings:** case mapping (including Turkish), Unicode, comparison and search.
- **KVC collection operators:** `@sum`, `@avg`, `@max`, `@min`, `@count`, `@distinctUnionOfObjects`,
  `@unionOfObjects`, `@unionOfArrays`, and scalar unwrapping.
- **`-description`** of NSArray, NSDictionary, NSData, NSNumber, NSDecimalNumber and others.
- **NSNumber:** `objCType`, equality and conversions.
- **NSScanner**, including `scanDecimal:`, and **NSCharacterSet** membership.
- **Concurrency:** `dispatch_once`, group, barrier, apply, target queues, queue-specific values, and
  NSOperationQueue dependencies.
- **NSError:** userInfo, default localized descriptions, the value provider, and errors returned by Foundation.
- **C++:** vector, string, stream and map; a C++ exception caught in C++ with RAII unwinding; rethrow and
  exception_ptr; an NSException caught by `catch(...)`; smart pointers; C++ ivars in an Objective-C class.
- **C:** CRC-32, FNV-1a, `snprintf`, `qsort`, `strtol`/`strtod`, libm and integer arithmetic.

Struct layout and architecture are reported under `info.` keys.

**isim build: FAILED.** The bench stops at the first error. Type-checking every file against isim's SDK
(`isim cc -fsyntax-only`) gives eight errors, all from declarations that Apple's SDK has and isim's headers lack:

| # | compiler error (isim) | Apple evidence |
|---|---|---|
| 1 | **Found and fixed in isim** (fixes3 rebuild; verified: the error is gone, 7 errors remain). `DispatchProbes.m:77:28: error: use of undeclared identifier 'DISPATCH_APPLY_AUTO'` | Apple's `dispatch/queue.h` defines `DISPATCH_APPLY_AUTO` whenever `DISPATCH_APPLY_AUTO_AVAILABLE` is set; isim's `dispatch/dispatch.h` is a single 322-line header without it. Row: `/documentation/dispatch/dispatch_apply_auto_available \| var DISPATCH_APPLY_AUTO_AVAILABLE: Int32` |
| 2 | `FoundationProbes.m:120:31: error: no visible @interface for 'NSString' declares the selector 'initWithFormat:locale:'` | `/documentation/foundation/nsstring/init(format:locale:_:) \| convenience init(format: NSString, locale: Locale?, any CVarArg...) \| iOS 8.0` |
| 3 | `FoundationProbes.m:362:31: error: no visible @interface for 'NSScanner' declares the selector 'scanDecimal:'` | `/documentation/foundation/scanner/scandecimal(_:) \| func scanDecimal(UnsafeMutablePointer<Decimal>?) -> Bool \| iOS 2.0` |
| 4 | `FoundationProbes.m:396:32: error: incompatible pointer types initializing 'NSMutableCharacterSet *' with an expression of type 'NSCharacterSet * _Nonnull'` | Apple redeclares the factory methods on NSMutableCharacterSet, returning `NSMutableCharacterSet *`; Swift therefore shows them as initializers: `/documentation/foundation/nsmutablecharacterset/init(range:) \| init(range: NSRange) \| iOS 2.0` |
| 5 | `FoundationProbes.m:406:89: error: no visible @interface for 'NSCharacterSet' declares the selector 'isSupersetOfSet:'` | `/documentation/foundation/nscharacterset/issuperset(of:) \| func isSuperset(of: CharacterSet) -> Bool \| iOS 2.0` |
| 6, 7 | `FoundationProbes.m:436:99` and `:468:59: error: use of undeclared identifier 'NSFilePathErrorKey'` | `/documentation/foundation/nsfilepatherrorkey \| let NSFilePathErrorKey: String \| iOS 2.0` |
| 8 | `RuntimeProbes.m:235:9: error: call to undeclared function 'objc_removeAssociatedObjects'` | `/documentation/objectivec/objc_removeassociatedobjects(_:) \| func objc_removeAssociatedObjects(Any) \| iOS 3.1`. isim's `libobjc.tbd` exports the symbol; only `objc/runtime.h` is missing the declaration. |

**isim run (diag build with these eight declarations shimmed): 108 probes, `ORCHARD-PROBE-DONE {"count":108}`, no
crash.**

Runtime gaps, both certain:
- `cxx.objcIvars` gives `"tracerLog":["dtor:"]`; expected `["ctor:box","dtor:box"]`. The C++ instance variable of
  an Objective-C class is never constructed: `.cxx_construct` does not run on alloc. Its destructor does run, on the
  unconstructed object. Clang emits `.cxx_construct`/`.cxx_destruct` for C++ ivars (`-fobjc-call-cxx-cdtors`), and
  Apple's runtime calls both from `class_createInstance`
  (`/documentation/objectivec/class_createinstance(_:_:) | iOS 2.0`).
- `scanner.decimal` gives `NSInvalidArgumentException: -[NSScanner scanDecimal:]: unrecognized selector`. The method
  is missing at runtime as well as in the header (row 3 above).

Values that are very likely different on Apple (*expected*, to be confirmed by the reference run):
- **`format.locale`:** isim gives `"1234.50"` for `initWithFormat:@"%.2f" locale:fr_FR`. Expected `"1234,50"`; the
  same applies to de_DE, and `%@` of `@1234.5` with fr is expected to be `"1234,5"`. isim ignores the locale.
- **`error.defaultDescriptions`:** isim prints the generic "The operation couldn’t be completed. (NSCocoaErrorDomain
  error 4.)". Apple's Foundation is expected to say "The file doesn’t exist." for code 4, "The file “missing.txt”
  couldn’t be opened because there is no such file." for code 260 with a path, and "The operation couldn’t be
  completed. No such file or directory" for POSIX 2.
  Row: `/documentation/foundation/nserror/localizeddescription | iOS 2.0`.
- **`error.fromFoundation`:** on isim, the userInfo of a failed `stringWithContentsOfFile:` read has no
  `NSUnderlyingError`. Apple is expected to include POSIX error 2 there.
- **`describe.dictionary`:** isim prints keys in insertion order (`b, a, c, …`) and does not quote `x y`. Apple sorts
  NSString keys in ascending order and quotes strings that contain spaces.
  Rows: `/documentation/foundation/nsdictionary/description(withlocale:) | iOS 2.0`.
  `describe.array` differs in the same way: no quoting, and nested collections are not indented.
- **`describe.numbers`:** isim prints `"3.1400000000000001"` and `"0.10000000149011612"`. Apple's
  `-[NSNumber description]` is expected to print `"3.14"` and `"0.1"`.
- **`number.objCType`:** isim gives `q` for `@'a'`, `@((short)7)` and `@7`, and `d` for `@1.5f`. Apple is expected
  to give `c`, `s`, `i` and `f`.
- **`runtime.exception.*` reasons:** isim names `-[NSArray …]` and `-[NSDictionary …]`. Apple names the concrete
  classes (`__NSArrayI`, `__NSArray0`, `__NSDictionaryM`, `__NSArrayM`), and its empty-array message reads
  "beyond bounds for empty array".
- **`charset.membership.symbol_emoji`:** isim gives false. U+1F600 is in Unicode category So, which
  `symbolCharacterSet` includes (`/documentation/foundation/nscharacterset/symbols`).
- **`describe.emptyCollections`:** isim prints the empty NSSet as `{()}`. Apple is expected to print `{(\n)}`.

---

## 2. DataKit (`corpus/DataKit`, probe)

**What it covers.** Core Data with `DataKit.xcdatamodeld`:
- Two entities, Author and Book, with a to-many relationship (Cascade) and its inverse (Nullify).
- Attributes of type Boolean, Binary, Date, URI, UUID, String, Decimal, Double, Integer 16 and Integer 32.
- One fetch index (`byGenreAndTitle`) and one uniqueness constraint (`isbn`).
- Xcode-generated classes (`codeGenerationType="class"`).
- A fresh SQLite store in the temporary directory, with fixed dates throughout.

The Core Data probes cover:
- The model: entities, attribute types, relationships, indexes and constraints.
- An attribute round trip through a background context.
- Counts, including `countResultType` and object-ID results.
- Sort descriptors: binary, case-insensitive, multi-key, and a key path with nil values.
- `fetchLimit`, `fetchOffset` and `fetchBatchSize`.
- 13 Book and 7 Author predicates: BEGINSWITH, CONTAINS[cd], LIKE, MATCHES, BETWEEN, IN, SUBQUERY, `@count`,
  `@sum`, Decimal and Date comparisons, and compound predicates.
- Dictionary results with group-by (`count:`, `sum:`, `max:`) and distinct results.
- Key-path aggregates.
- NSFetchedResultsController sections and index titles.
- Temporary versus permanent object IDs and the did-save notification.
- Refreshing faults.
- Uniqueness constraints under the error merge policy and under object-trump.
- NSBatchUpdateRequest, NSBatchInsertRequest and NSBatchDeleteRequest.
- Delete rules.

SwiftData (iOS 17): `@Model` Trip and Stop with `@Attribute(.unique)` and a cascading `@Relationship`, an in-memory
`ModelContainer`, and `FetchDescriptor` with `#Predicate` (Double, String, Date and compound predicates),
`SortDescriptor`, limit and offset. The probes also cover relationships, the unique upsert, cascade delete,
`delete(model:where:)` and rollback.

**isim build: ok.** isim's momc compiles the model into its own format and generates four Swift files.
**isim run: 59 probes on each of 2 runs, stable, no crash.**

Runtime gaps (the expected values follow from the fixed data):
- **`coredata.batch.update`:** isim gives `{"updated":2,"pages":[10,10]}`; expected `[220,160]`.
  `propertiesToUpdate = ["pages": NSExpression(format: "pages + 10")]` is evaluated as the constant 10 instead of
  per row. Row: `/documentation/coredata/nsbatchupdaterequest/propertiestoupdate | var propertiesToUpdate: [AnyHashable : Any]? | iOS 8.0`.
  This also changes `coredata.batch.delete` (isim 5 deleted; expected 3) and `coredata.deleteRules`
  (isim `graceBooks` 1; expected 3).
- **`coredata.predicate.author[rating > 4.5]`:** isim returns all four authors; expected
  `["Ada Lovelace","Grace Hopper"]`. The ratings are 4.75, 4.9, 4.5 and 4.2, and the predicate is
  `rating > %@` with `NSDecimalNumber(string: "4.5")` on a Decimal attribute. The similar `price >= 20` predicate is
  correct on isim.

Bundle parity: isim writes its own `.momd` format (documented in isim's `docs/COREDATA.md`), not Apple's binary
`.mom`, so bundle listings will differ by design.

---

## 3. MetalProbe (`corpus/MetalProbe`, probe)

**What it covers.**
- `MTLCreateSystemDefaultDevice`. The device name, GPU families and thread limits are reported under `info.` keys.
- `Shaders.metal` in the target, compiled by the build into `default.metallib`. The probe checks the function names
  and types.
- Compute kernel `add_multiply` on float arrays: exact dyadic results, plus 0.1·i + 1/3 rounding, compared against
  the CPU.
- Integer kernel `hash_reduce`: xorshift and an atomic sum.
- A render pipeline drawing one triangle into an offscreen 32×32 `.bgra8Unorm` texture, once with interpolated
  colors and once with a flat color. The probe reports the FNV-1a checksum, coverage, sample pixels and an ASCII mask.
- Readback goes from a private render target, through a blit into a shared buffer, to `getBytes` on a linear texture
  created over that buffer. This path works whatever texture storage modes the simulator supports.
- The texture descriptor's properties.
- An on-screen `MTKView` with a delegate renderer. The probe reports its pixel format, sample count and that it drew.

**isim build: ok.** isim compiles the shader to "Metal on the CPU" (`default.metallib.dylib`).
**isim run: 14 probes on each of 2 runs, stable, no crash.** The device is `"isim CPU"`. Compute results match the
CPU, the triangle covers 288 pixels (exactly the triangle's area), `getBytes` matches the blit readback, and the
MTKView drew.

**No isim gap observed.** Pixel values from interpolation can still differ from a real GPU; the reference run will
show.

---

## 4. Swift6Lab (`corpus/Swift6Lab`, probe)

**What it covers.** `SWIFT_VERSION 6.0` with `SWIFT_STRICT_CONCURRENCY complete`. The work runs in nonisolated
code, and only Sendable results reach the main actor.

The probes cover:
- **Actors:** an actor counter hammered by a task group; a typed-throws actor method and an actor-to-actor transfer;
  an `isolated` parameter; a custom `@globalActor`.
- **Task groups:** results sorted so the order is deterministic, a throwing group, and a discarding group.
- **`async let`.**
- **Async streams:** `AsyncStream`, `AsyncStream.makeStream` with `bufferingNewest`, `AsyncThrowingStream`, and
  stream transforms.
- **Cancellation:** `Task.sleep` throwing CancellationError, `withTaskCancellationHandler`, `checkCancellation`, and
  `cancelAll` on a group.
- **Continuations:** checked, checked-throwing, unsafe, and `resume(with:)`.
- **`@TaskLocal` inheritance:** structured child, `Task {}`, and `Task.detached`.
- **Main actor:** a `@MainActor` view model, `MainActor.assertIsolated`, and `MainActor.run`.
- **Observation:** `@Observable` with `withObservationTracking`, covering one-shot notification, untracked and
  ignored properties, computed properties, collections, and two models.
- **Combine:** PassthroughSubject with map, filter and collect; CurrentValueSubject with `removeDuplicates`; scan,
  reduce, zip, merge, flatMap and the other listed operators; combineLatest; error operators; custom demand.
- **Typed throws:** `catch` infers the error type; propagation; generic `throws(E)`; `throws(Never)`; async typed
  throws.
- **Locks:** `OSAllocatedUnfairLock` and an `@unchecked Sendable` class, plus `Mutex` and `Atomic` from
  Synchronization behind `if #available(iOS 18.0, *)`.

**isim build: ok, zero errors and zero warnings** in Swift 6 mode (isim's Swift 6.2.4).
**isim run: 34 probes on each of 2 runs, stable, no crash.** All values match Swift's semantics: for example
`task.locals` gives `["req-42","req-42","req-42","none","none"]`, and `sync.mutex` gives count 20, sum 2470,
20 atomic hits.

**No isim gap observed.** Compatibility with Apple's compilers:
- Typed-throws inference in `do`/`catch` is in the Swift 6.0 release notes.
- The `@TaskLocal` macro is part of Swift 6.0.
- `LabJournal` has an explicit `nonisolated init()`, so its creation does not depend on how the implicit initializer
  of a global-actor-isolated class is inferred.

---

## 5. Packages (`corpus/Packages`, probe)

**What it covers.**
- **Remote packages with `exactVersion`:** `apple/swift-collections` 1.1.4 (OrderedCollections, DequeModule,
  HeapModule) and `apple/swift-algorithms` 1.2.0 (Algorithms, which depends on swift-numerics). They are pinned in
  `Packages.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved` (version 2; swift-numerics 1.1.1).
- **Local package `Packages/LocalKit`:** a Swift target over a C target, `CLocalMath`, whose public header is in
  `include/`, plus processed resources reached through `Bundle.module`.
- **App-level static library `StaticUtils`** (Swift).
- **Dynamic framework `DynKit`**, embedded in the app, with its own Info.plist values and a resource.

Probes print results from each one, plus the app's `Frameworks/` folder and its `*.bundle` listing.

**isim build: FAILED.** The packages are fetched and pinned correctly. Four isim gaps then appear in turn:

1. **XcodeGen's "Copy Swift Objective-C Interface Header" phase fails.** XcodeGen adds this phase to every Swift
   static library: it copies `$(DERIVED_SOURCES_DIR)/$(SWIFT_OBJC_INTERFACE_HEADER_NAME)` with `ditto`. isim fails
   with:
   `isim build: error: StaticUtils: script phase "Copy Swift Objective-C Interface Header": Build input file cannot be found: '/StaticUtils-Swift.h'`.
   - (a) **Found and fixed in isim** (fixes3 rebuild; verified: the input now resolves to
     `…/build/obj/StaticUtils/DerivedSources/StaticUtils-Swift.h`). isim did not
     define the build setting `DERIVED_SOURCES_DIR`. Xcode defines it (the same folder as `DERIVED_FILE_DIR`; it
     appears in `xcodebuild -showBuildSettings`). Build settings are not in the API documentation snapshot.
     **This fix alone will not unblock Packages:** (b) and (c) below still fail the same phase.
   - (b) With that setting shimmed, the input is still missing:
     `Build input file cannot be found: '…/obj/StaticUtils/DerivedSources/StaticUtils-Swift.h'`. isim emits
     `<Module>-Swift.h` only for targets that have C sources or are frameworks (`isim-build.py`, around line 2487).
     Xcode emits it for every Swift target, because `SWIFT_INSTALL_OBJC_HEADER` defaults to YES.
   - (c) With the inputs shimmed, the script fails: `Script-….sh: 1: ditto: not found` (exit 127). isim provides no
     `ditto` for script phases.
2. **Link error from swift-numerics** (which swift-algorithms depends on):
   `ld64.lld: error: undefined symbol: lgammaf_r`, `…lgammal_r`, `…lgamma_r`. The shims in swift-numerics'
   `_NumericsShims.h` call the reentrant `lgamma*_r` functions. isim's `libSystem.tbd` exports only `_lgamma`,
   `_lgammaf` and `_lgammal`. On Apple platforms the reentrant versions are part of libm. The CoreGraphics overlay's
   sign-returning lgamma is built on them:
   `/documentation/coregraphics/lgamma(_:) | func lgamma(CGFloat) -> (CGFloat, Int) | iOS 7.0`.
   The same link also warns `auto-linked framework not found for -framework CoreFoundation`.

**isim run (diag build with the header phase neutralized and the three `lgamma*_r` functions shimmed): 12 probes, no
crash, all values as expected:**
- OrderedDictionary, OrderedSet, Deque and Heap results are correct.
- Algorithms: chunks, windows, combinations, permutations, product, uniqued, `min(count:)`, rotate, partition and
  trimming are correct.
- LocalKit: `gcd` 21, `adler32("Wikipedia")` 300286872, C version string, `Bundle.module` named
  `LocalKit_LocalKit.bundle` containing `greeting.json` and `notes.txt`.
- StaticUtils works.
- DynKit: `dev.orchard.bench.DynKit` 3.1 (9), resource found, embedded as `Frameworks/DynKit.framework`.

---

## 6. Resources (`corpus/Resources`, screens)

**What it covers.** A SwiftUI and UIKit app with four screens.
- **`storyboard`:** `Showcase.storyboard` is valid Interface Builder XML (Xcode 15 tools format). Its initial view
  controller has a custom class, two outlets and an action. A vertical `UIStackView` holds an SF Symbol image view
  with a tint and size constraints, a title label, a secondary label, a count label and a button. The stack view is
  centered with constraints to the safe area.
- **`xib`:** `CardView.xib` is a `UIView` card with a custom class, outlets, `layer.cornerRadius` as a user-defined
  runtime attribute, an SF Symbol and Auto Layout. It is loaded with `UINib`.
- **`assets`**, shown in light and dark: `Assets.xcassets` has:
  - an AppIcon (single 1024 px);
  - AccentColor, set as the global accent;
  - `Brand`, a color with a dark-appearance variant;
  - `Swatch`, an image set with 1x, 2x and 3x PNGs. `make_images.py` generates them deterministically with Pillow;
    the number of corner dots shows which scale was picked.
- **`localization`:** `Localizable.xcstrings` has en and fr, including a plural variation (French one, many and
  other), plus `en.lproj` and `fr.lproj` `InfoPlist.strings`. The screen shows the current-locale strings (the
  harness launches in English) next to the French strings read from `Bundle(path: <app>/fr.lproj)`. It also shows a
  `LocalizedStringResource` with a fr locale.

**isim build: ok.** isim's storyboard, nib, asset and strings compilers all ran.
**isim run: 6/6 screenshots (storyboard, xib, assets and localization in light; assets and storyboard in dark), all
still, no crash.** The storyboard, XIB (outlets connected), assets (3x swatch picked, Brand resolved light
0.900/0.300/0.200 and dark 1.000/0.600/0.400) and the current-locale strings all render correctly.

Runtime gap:
- **Every French cell reads `<missing>`.** `Bundle(path: Bundle.main.path(forResource: "fr", ofType: "lproj"))` is
  non-nil, but its `localizedString(forKey:value:table:)` returns the `value` argument. The built
  `fr.lproj/Localizable.strings`, `fr.lproj/Localizable.stringsdict` and `fr.lproj/InfoPlist.strings` do contain the
  French entries ("Bonjour le monde !", "Ressources", and so on). Rows:
  `/documentation/foundation/bundle/init(path:) | init?(path: String) | iOS 2.0` and
  `/documentation/foundation/bundle/localizedstring(forkey:value:table:) | iOS 2.0`.

Found while developing, not exercised by the final app:
- isim lacks `LocalizedStringResource.init(_:table:locale:bundle: Bundle, comment:)`. The compiler reports
  `cannot convert value of type 'Bundle' to expected argument type 'LocalizedStringResource.BundleDescription'`.
  Row: `/documentation/foundation/localizedstringresource/init(_:table:locale:bundle:comment:)-8o153 | init(String.LocalizationValue, table: String?, locale: Locale, bundle: Bundle, comment: StaticString?) | iOS 16.0`.
  The app now passes `LocalizedStringResource.BundleDescription.main`. The reason is Apple-side safety, not isim:
  that overload may be newer than Xcode 16's SDK, and in an SDK that has both overloads a bare `.main` would be
  ambiguous.

On isim, the `resource` row shows the English text for the fr locale; Apple's result is left to the reference run.
isim compiles resources into its own formats (`isim-storyboard.plist`, `isim-nib.plist`, `isim-assets/`), so bundle
listings will differ from Apple's (`Assets.car`, compiled `.nib` files, binary `.strings`).

---

## Apple-SDK decisions that could not be tested here

- **ObjCMix:** the scene configuration lives in `ObjCMix/Info.plist` (`UISceneDelegateClassName = SceneDelegate`),
  merged by `GENERATE_INFOPLIST_FILE`. `INFOPLIST_KEY_UIApplicationSceneManifest_Generation` is deliberately not set.
- **DataKit:** the code relies on Xcode codegen types, for example a Decimal attribute becomes
  `NSDecimalNumber?`. Generated `fetchRequest()` calls go through typed helpers, because the generated method is
  overloaded with NSManagedObject's untyped one. `ModelContainer(for:migrationPlan: nil, configurations:)` selects
  the iOS 17 initializer explicitly; the variadic `configurations:` form without a migration plan is iOS 18 only.
  Swift arrays passed to `NSPredicate(format:)` are cast `as NSArray`, because Array is not `CVarArg`.
- **MetalProbe:** no shared-storage textures are used as render targets, so the code also works where the simulator
  does not support shared textures.
- **Packages:** when no reference run has resolved the packages yet, `Package.resolved` pins swift-numerics 1.1.1.
  It satisfies swift-algorithms' requirement (`from: 1.0.0`).
- **Resources:** non-localized UI strings use `Text(verbatim:)`, so Xcode's string extraction does not add keys to
  the catalog. The catalog's own keys have `extractionState: manual`.
