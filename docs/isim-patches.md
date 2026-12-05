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

## Next candidates (evidence in COMPATIBILITY.md / ROADMAP.md)

- `UIListContentConfiguration` / `UIBackgroundConfiguration` as Swift structs (ABI break).
- `URL(string:)` percent-encoding (iOS 17 linking behaviour).
- A fixed status-bar time for screenshots.
- The text placement rounding that still wraps "Bordered".

Not yet run for these patches: isim's full pytest suite (`isim/build.py test`), `OS_MATRIX=1`, `abi-check.py` and
`portability-check.py`. They are required before proposing the patches upstream.
