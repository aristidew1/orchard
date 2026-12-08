# orchard

An open-source iOS build and simulation environment for Linux (Windows through WSL2), **measured against Xcode and
Apple's iOS Simulator** instead of assumed to match them.

orchard is the layer that was missing on top of existing projects:

- **`ios`**, one command line for the whole loop: `doctor`, `setup`, simulators (`simctl`-style devices),
  `build`, `run`, `dev`, `test`, `screenshot`, `record`, `logs`, `ui`, `tap`, and more.
- **A parity benchmark.** A corpus of deterministic apps runs on the Linux backend and on Xcode + iOS Simulator (a
  macOS CI runner, which is Apple hardware). The comparison scores builds, API behaviour, tests, rendering,
  performance and stability, and the dashboard shows the result.
- **An MCP server** (`orchard-mcp`). Agents can build, run, observe, tap, read logs and test. Its tool names are
  compatible with mobile-mcp and XcodeBuildMCP.
- **Patches to the simulator backend** that the benchmark justifies, kept as reviewable, upstreamable commits.

The simulator backend is [isim](https://github.com/kolabs-dev/isim) (Apache-2.0), chosen after auditing the
alternatives (see [docs/audit](docs/audit) and [ARCHITECTURE.md](ARCHITECTURE.md)). It is a clean-room iOS SDK, set of
frameworks and Mach-O runtime for Linux. It is the only candidate that is both lawful to ship and already runs real
UIKit/SwiftUI apps on Linux.

## Status (2026-12-06) — read this first

Measured against **Xcode 26.3 (Swift 6.2.4) + iOS 18.6 Simulator** on GitHub's macOS runners; the candidate is isim
0.36.0 plus orchard's patches (`orchard/fixes` at `3bc656a7`, ten work branches merged on 2026-12-06). Details:
[BENCHMARKS.md](BENCHMARKS.md), [COMPATIBILITY.md](COMPATIBILITY.md); the dashboard is
`bench/baselines/2026-12-06/dashboard-final.html` (one self-contained file).

| Score | 2026-12-05 | **2026-12-06** | |
|---|---|---|---|
| Framework compatibility (API probes) | 59.4 | **86.7** | 622 probes in 6 apps: Swift stdlib, CryptoKit, Swift concurrency, Metal compute, SwiftPM probes 100 %; DataKit 96.6 %, UIKit 90.5 %, Foundation 89 %, ObjCMix 87.5 %, SwiftUI 49 % |
| Runtime parity (test outcomes) | 100 | **100** | 14/14 XCTest, Swift Testing and XCUITest outcomes match Xcode |
| Rendering parity (mean content SSIM) | 93.5 | **94.1** | 32 screenshots: geometry 0.997–0.999; Resources 0.954; SwiftUI-Kit (a real app) 0.861 |
| Compilation parity | 92.9 | **91.7** | now 12 apps: all 8 corpus apps (ObjCMix, DataKit and Packages newly), 2 of 4 real-world apps, 7/7 compile probes |
| Stability | 100 | **97.4** | 37/38 reproducible; ObjCMix `dispatch.barrier` ordering varies between runs on isim |
| Performance | not comparable | **98.5** | now normalised by each host's speed (same compiler, same file); capped at parity: isim builds and launches the corpus faster than Xcode + Simulator |

What changed on 2026-12-06, in short: NSNumber has Apple's Swift names; formatters, errors and descriptions follow
Foundation; text is sized like iOS; UIKit controls and bars have iOS 18's metrics; configuration types are structs;
Packages, ObjCMix and DataKit build; app containers are laid out like Apple's Simulator; **`ios debug` works with
LLDB**; real-world apps are in the corpus.

### Highest fidelity: Apple's own runtime (x86sim, opt-in, personal use)

The **x86sim backend** runs the app on Apple's own iOS simulator runtime on Linux, through
[x86sim](https://github.com/x86sim/x86sim). orchard adds:

- a port to iOS 26.5;
- touch input, Metal for apps and the fidelity fixes, all as patches in [patches/](patches);
- pre-translated code for iOS 26.5;
- GPU rendering on WSL2;
- Linux builds with Apple's SDK, including Metal shaders, Kotlin Multiplatform cores ([docs/kotlin.md](docs/kotlin.md))
  and App Shortcuts.

Measured on 2026-12-08 against Apple's iOS 26.5 Simulator (Xcode 26.6, `macos-26`). Every app was built on Linux
(Xcode 26.6's SDK and Swift 6.3.3, orchard's defaults for iOS 26) and run on Apple's iOS 26.5 runtime:

| Score | x86sim, iOS 26.5 | |
|---|---|---|
| Framework compatibility | **99.7** | 718 probes, KotlinKit (Kotlin Multiplatform) included: 81/81 |
| Rendering parity | **99.9** | Screens, 24 screenshots |
| Runtime parity (tests) | **100** | 14/14 XCTest, Swift Testing and XCUITest outcomes |
| Compilation parity | **85.7** | 12/14 apps. The TCA examples' own pins fail under Swift 6.4 |
| Stability | **100** | 40/40 |
| Performance | **45.1** | builds as fast as Xcode's; launches slower (translated code) |

With the very apps Xcode built (runtime alone), framework compatibility is 99.9.

Kotlin cores built by `ios kotlin` have the same machine code, symbols and generated header as a Mac build.
App Shortcuts training files are byte-identical to Xcode's.

The constraints:

- Apple licenses its runtime, SDK and Xcode for Apple hardware only, so this path is for the user's own machine.
- The user downloads Apple's files themselves.
- `--backend x86sim` is never the default.
- orchard publishes nothing from Apple.

Everyday use: `ios native run -project MyApp.xcodeproj -scheme MyApp --os 26` builds the app on Linux with Apple's
SDK, then starts an iPhone on iOS 26.5, installs the app and launches it. The phone renders on the GPU by default
when Mesa's Dozen and the patched mtlvk are installed (iOS 26.5: scroll 52.8 fps on screen against 43.3 on the CPU,
touch-to-frame p95 22.8 against 41.5 ms; `--cpu` for lavapipe). `ios native x screenshot shot.png` runs any
x86sim command on that phone. Details, recipe and limits: [docs/x86sim.md](docs/x86sim.md). Patches:
[patches/](patches).

Not offered on Linux:

- **Device builds, archives and IPAs**: Apple's SDK is licensed for Apple hardware only ([LIMITATIONS.md](LIMITATIONS.md)).
- **GPU rendering with isim**: isim renders on the CPU. x86sim renders on the GPU on WSL2 through Mesa's Dozen driver
  with orchard's patches.

No compatibility is claimed without a reference measurement. [COMPATIBILITY.md](COMPATIBILITY.md) separates what is
validated, partial, unsupported and untested.

## Quick start (Ubuntu / Debian / WSL2, x86-64)

```bash
git clone <this repo> orchard && cd orchard
scripts/install.sh            # isim release (checksum-verified), Swift 6.2.4, LLVM >= 21, Python venv; --dry-run to preview
. scripts/env.sh              # PATH for this shell
ios doctor                    # what this host can do, measured
```

Build and run an app:

```bash
ios build -project MyApp.xcodeproj -scheme MyApp          # products in ./build; last line: done: <path>.app
ios simulator create phone --model iphone16pro --os 18
ios run --app build/MyApp.app --device phone --session     # keeps running for the commands below
ios screenshot shot.png --device phone
ios ui --device phone                                     # accessibility tree with @eN refs
ios tap @e7 --device phone
ios logs --device phone -f
ios test -project MyApp.xcodeproj -scheme MyApp           # XCTest, Swift Testing, XCUITest; exit 65 on failures
ios dev -project MyApp.xcodeproj -scheme MyApp            # rebuild + relaunch on every change
ios debug build/MyApp.app -o "b ContentView.swift:30" -o run   # LLDB: breakpoints, bt, frame variable
```

Run the parity benchmark:

```bash
ios bench run --backend isim                                         # Linux candidate
# reference: run .github/workflows/reference-macos.yml, then download its artifact into bench/results/
ios bench compare bench/results/<candidate> --reference bench/results/<reference>
ios bench dashboard bench/results/<candidate>/comparison-vs-<reference>.json
```

Use it from an agent (Claude Code, Cursor, …):

```json
{ "mcpServers": { "orchard": { "command": "/opt/orchard/bin/orchard-mcp" } } }
```

## Documents

| | |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | layers, components, why isim, the legal boundary |
| [ROADMAP.md](ROADMAP.md) | prioritised work, by measured impact |
| [COMPATIBILITY.md](COMPATIBILITY.md) | per-feature status: validated / partial / unsupported / untested |
| [BENCHMARKS.md](BENCHMARKS.md) | methodology, metrics, how to reproduce, results so far |
| [LIMITATIONS.md](LIMITATIONS.md) | what is impossible or blocked, and why, precisely |
| [LICENSES.md](LICENSES.md) | licences of every component; Apple's agreements |
| [CONTRIBUTING.md](CONTRIBUTING.md) · [AGENTS.md](AGENTS.md) | how to work on it (people and AI agents) |
| [CHANGELOG.md](CHANGELOG.md) | versions |
| [docs/audit/](docs/audit) | the audits of existing projects this design rests on |
| [docs/isim-patches.md](docs/isim-patches.md) | orchard's patches to isim, with the evidence for each |
| [docs/x86sim.md](docs/x86sim.md) · [patches/](patches) | the x86sim path (Apple's own runtime, personal use): measurements, recipe, patches |
| [docs/kotlin.md](docs/kotlin.md) | Kotlin Multiplatform frameworks built on Linux by the Kotlin Gradle plugin (`ios kotlin`), measured against a Mac |

orchard is not affiliated with Apple. Apple, iOS, iPhone, Xcode, Swift, SwiftUI and UIKit are trademarks of Apple Inc.
