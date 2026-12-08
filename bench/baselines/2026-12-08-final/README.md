# x86sim path, iOS 26.5, final whole-corpus run of 2026-12-08: evidence

`x86sim-26-final-1208`: every corpus app built on Linux with orchard's defaults for an iOS 26 phone (Xcode 26.6's iOS
26.5 SDK and Swift 6.3.3), run on Apple's iOS 26.5 runtime under x86sim (deployed launcher with every patch, translator
with the dyld atlas, lavapipe), repeats 2, tests included. Comparison files from `ios bench compare` (numbers and probe
values of orchard's own corpus apps; no Apple files):

| File | Reference | Scores |
|---|---|---|
| `x86sim-26-final-1208-vs-ref8-ios26.json` | Xcode 26.6, iOS 26.5, `macos-26`, run 47753940263 (whole corpus) | framework 99.7 (718), rendering 98.7 (32), tests 14/14, compilation 12/14, stability 40/40, performance 45.1 |
| `x86sim-26-final-1208-vs-ref9-screens.json` | Xcode 26.6, run 47873262572 (Screens, drawn-frame wait) | rendering 99.9 (24) |
| `x86sim-26-final-1208-vs-ref10-ios26.json` | Xcode 26.6, run 48056229096 (MetalProbe, Swift6Lab after their probe fixes) | framework 100 (43) |

Scores and remaining differences: [docs/x86sim.md](../../../docs/x86sim.md).
