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

## Status (2026-12-05) — read this first

Measured against **Xcode 26.3 (Swift 6.2.4) + iOS 18.6 Simulator** on GitHub's macOS runners; the candidate is isim
0.36.0 plus orchard's patches. Details: [BENCHMARKS.md](BENCHMARKS.md), [COMPATIBILITY.md](COMPATIBILITY.md).

| Score | Value | |
|---|---|---|
| Runtime parity (test outcomes) | **100** | 14/14 XCTest, Swift Testing and XCUITest outcomes match Xcode |
| Rendering parity (mean content SSIM) | **93.5** | 24 screens; geometry 0.997–0.999, text-heavy screens 0.86–0.93 (no SF Pro) |
| Framework compatibility (API probes) | **59.4** | 403 probes: Swift stdlib, CryptoKit, Swift concurrency 100 %; UIKit 71 %, Foundation 55 %, SwiftUI 34 % |
| Compilation parity | 92.9 | ProbeKit and Screens, and 6/7 compile probes. Corpus v2: Swift6Lab, MetalProbe and Resources build; ObjCMix and DataKit are blocked by isim gaps |
| Stability | 100 | 34/34 runs reproducible without crash |
| Performance | not comparable yet | 3-vCPU virtual Macs against a 20-thread laptop |

Not offered on Linux:

- **Device builds, archives and IPAs**: Apple's SDK is licensed for Apple hardware only ([LIMITATIONS.md](LIMITATIONS.md)).
- **GPU rendering**: isim renders on the CPU, and this WSL2 host has no Vulkan driver.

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

orchard is not affiliated with Apple. Apple, iOS, iPhone, Xcode, Swift, SwiftUI and UIKit are trademarks of Apple Inc.
