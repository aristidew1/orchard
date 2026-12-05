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

## Next candidates (evidence in COMPATIBILITY.md / ROADMAP.md)

- `UIListContentConfiguration` / `UIBackgroundConfiguration` as Swift structs (ABI break).
- Cocoa / URL error descriptions, `UINavigationBar.frame`, `.full` date style: once the reference gives Apple's exact values.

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
