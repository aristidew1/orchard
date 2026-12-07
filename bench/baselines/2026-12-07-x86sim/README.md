# x86sim path, 2026-12-07: evidence

Comparison files from `ios bench compare` (numbers and probe values of orchard's own corpus apps only; no screenshots,
no Apple files). Diff-image paths inside them point to local result folders that are not committed.

| File | Candidate | Reference |
|---|---|---|
| `x86sim-26-linux-vs-ref8-ios26.json` | the whole corpus built on Linux, run on Apple's iOS 26.5 runtime under x86sim with orchard's patches | Xcode 26.6, iOS 26.5, GitHub `macos-26`, run 47753940263 |
| `x86sim-26-linux2-vs-ref8-ios26.json` | Shortcuts and Screens, rebuilt after the App Intents deployment | same |
| `x86sim-26-linux2-vs-ref9-screens.json` | Screens | Xcode 26.6, run 47873262572 (drawn-frame wait) |
| `x86sim-26-kotlin-vs-ref8-ios26.json` | KotlinKit built on Linux (`ios kotlin`), iOS 26.5, translator with `symbolication-self-suspend.diff` | same |
| `x86sim-27-kotlin-vs-ref8-ios26.json` | the same on Apple's iOS 27.2 runtime | same (iOS 26.5: no iOS 27 reference yet) |
| `x86sim-26-kotlin-pre-vs-ref8-ios26.json` | KotlinKit as Xcode 26.6 built it (`--prebuilt`), iOS 26.5, runtime alone | same |
| `x86sim-26-final-vs-ref8-ios26.json` | the Xcode-built apps (`--prebuilt`), runtime alone | Xcode 26.6, run 47753940263 |

Scores and the remaining differences are in [docs/x86sim.md](../../../docs/x86sim.md).
