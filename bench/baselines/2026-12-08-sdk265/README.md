# Xcode 26.6's SDK for iOS 26.5 Linux builds, 2026-12-08: evidence

Comparison files from `ios bench compare` (numbers and probe values of orchard's own corpus apps; no Apple files).

| File | Candidate | Reference |
|---|---|---|
| `x86sim-26-sdk265-swift633-vs-ref8-ios26.json` | 10 corpus apps built on Linux with Xcode 26.6's iOS 26.5 SDK and Swift 6.3.3, on Apple's iOS 26.5 runtime under x86sim: framework 99.7 (718 probes), tests 14/14, stability 38/38 | Xcode 26.6, iOS 26.5, `macos-26`, run 47753940263 |
| `x86sim-26-sdk265-swift633-vs-ref9-screens.json` | the same, Screens: 0.9993 | Xcode 26.6, run 47873262572 |
| `x86sim-26-sdk265-vs-ref8-ios26.json` | the whole corpus but Fluidity, Xcode 26.6's SDK with x86sim's Swift 6.4.2: framework 99.7, tests 0/14 (the Swift Testing target does not compile) | as above |

Performance numbers in these files come from a busy host (calibration 1.47 s and 1.85 s against 1.04 s) and are not
comparable. Details: [docs/x86sim.md](../../../docs/x86sim.md), "Another Xcode's SDK beside the registered one".
