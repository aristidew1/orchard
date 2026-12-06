# Architecture

## Goal and constraint

Goal: clone an existing iOS project, then compile, run, debug and test it on Linux without changing its source, with
behaviour and rendering as close as possible to Xcode and the iOS Simulator.

Constraint that shapes everything: Apple's SDKs, Xcode and the iOS Simulator runtime may be installed and run only on
Apple-branded computers running macOS (*Xcode and Apple SDKs Agreement*, EA2002, §2.2.A, §2.5, §2.7; see
[LICENSES.md](LICENSES.md)). The most faithful technical option, running Apple's own frameworks on Linux, is therefore
not open to us. Neither is the next one, compiling against Apple's headers on Linux. Fidelity has to come from a
clean-room implementation and from **measuring it against the real thing on Apple hardware**.

## Layers

```
            people                AI agents (MCP)                CI
              │                         │                         │
        ┌─────▼─────────────────────────▼─────────────────────────▼──────┐
        │ orchard                                                        │
        │  ios CLI ── commands.py, sim.py (simctl-like devices), doctor  │
        │  MCP server ── mcp/server.py (mobile-mcp + XcodeBuildMCP names)│
        │  parity benchmark ── bench/ (corpus, runner, compare, scores,  │
        │                      dashboard)                                │
        │  backends ── isim (Linux)  |  xcode (macOS, reference only)    │
        └─────┬───────────────────────────────────────────────┬──────────┘
              │                                               │
   ┌──────────▼───────────────────────────┐     ┌─────────────▼─────────────────┐
   │ isim (clean-room, Apache-2.0)        │     │ Xcode + iOS Simulator         │
   │  isim build: xcodeproj/workspace/SPM │     │ on a macOS CI runner          │
   │   → Swift 6.2.4 + LLVM clang/lld 22  │     │ (Apple hardware): the oracle  │
   │   → x86_64 Mach-O, iossimulator      │     │ for every comparison          │
   │  isim-runtime: Mach-O loader, libSys,│     └───────────────────────────────┘
   │   own ObjC runtime, Swift runtime    │
   │   from swift.org sources             │
   │  frameworks: Foundation, UIKit,      │
   │   SwiftUI, CoreGraphics (cairo),     │
   │   CoreText (pango), Metal (CPU), …88 │
   │  headless or SDL3 window; control    │
   │   FIFO for scripting                 │
   └──────────────────────────────────────┘
```

### Backends

A backend implements `build`, `launch` (with screenshots, time-stamped output and resource sampling) and `test` behind
one interface (`orchard/backends/__init__.py`).

- **isim** (`backends/isim.py`) is the product. Every launch gets fresh device data (`ISIM_DATA`) and settings go
  through environment variables (`ISIM_DEVICE`, `ISIM_OS_VERSION`, `ISIM_SHOT_SCALE`, …), so runs are isolated and
  reproducible.
- **xcode** (`backends/xcode.py`) runs only on macOS. It drives `xcodebuild` and a dedicated simulator created with
  `simctl` (never the user's devices): fixed status bar, appearance, locale, time zone. It exists to produce the
  reference numbers.

- **x86sim** (`backends/x86sim.py`, opt-in, personal use only) runs apps on **Apple's own iOS simulator runtime**
  on Linux through [x86sim](https://github.com/x86sim/x86sim). x86sim is GPL-3.0: a Darling fork, an arm64 translator,
  and Metal on Vulkan or the CPU. It runs iOS 27.2 upstream, and iOS 26.5 with orchard's patches (`patches/x86sim`).
  - Behaviour is Apple's by construction. Against Apple's iOS 26.5 Simulator it measures 98.1 for framework
    compatibility, 99.1 for rendering and 100 for stability ([docs/x86sim.md](docs/x86sim.md)).
  - The licence boundary applies ([LIMITATIONS.md](LIMITATIONS.md)): never the default, nothing from Apple is ever
    published.
  - It runs arm64 apps built with Apple's SDK. The Xcode reference keeps the corpus apps it builds
    (`ios bench run --keep-apps`), and `ios bench run --backend x86sim --prebuilt <reference run>` runs those.
  - It also builds on Linux: `x86sim tool xcodebuild`, Apple's open-source Swift Build with Apple's iOS SDK from the
    user's Xcode.xip, and `.metal` files with Apple's Metal toolchain under Darling.
  - On WSL2, it renders on the GPU through Mesa's Dozen driver (Vulkan on Direct3D 12, patched in `patches/mesa`).

The backends make the same measurements with the same code, so a difference between them is a difference between
the toolchains, not between two harnesses. Timings are normalised by each host's calibration (the same Swift 6.2.4
type-checking `bench/perf/calibrate.swift`), because the reference runs on virtual Macs and the candidate on any
Linux machine.

### Debugging (`ios debug`)

isim's loader publishes the Mach-O images it maps the way dyld does (`dyld_all_image_infos`, and a notifier function
called after each batch of images), and Debug builds carry DWARF and the module's AST path (`-add_ast_path`), as in
Xcode. `isim debug` starts Swift 6.2.4's LLDB with a small script that adds each image from its file at its slide,
checked by LC_UUID: the debug map, dSYMs, unwind info and Swift reflection then work as on a Mac. `ios debug` and the
MCP tool `debug_app` wrap it (with libpython 3.12 from the orchard prefix on hosts that lack it).

### Simulator devices (`sim.py`)

A device is a directory: `device.json`, `data/` (the isim device data), `control` (FIFO) and `device.log`. Booting
starts `isim boot` (home screen) or `isim run App.app` (one app) in its own session. Commands go through the FIFO;
results come back as files (`shot`, `dump`). This is what `ios simulator …`, `ios screenshot/ui/tap/logs` and the MCP
server use.

### The parity benchmark (`orchard/bench`, `bench/`)

- `bench/corpus/*` are ordinary Xcode projects (XcodeGen specs, with the generated `.xcodeproj` committed so both sides
  build the very same file). Each one is deterministic: fixed dates, locales and time zones, no network, animations
  disabled by the app itself.
  - **probe** apps print `ORCHARD-PROBE {"k":…,"v":…}` lines. The JSON emitter is written without Foundation, so the
    output channel never depends on what is being measured.
  - **screens** apps show one screen per launch for screenshots.
  - **launch** and **build** apps are real-world open-source apps, fetched from git at a pinned commit (never
    vendored; `bench/corpus.d/realworld.toml`): launched without any orchard argument and shot, or compiled only.
- `bench/compile-probes/*` are snippets compiled one by one. They isolate SDK-surface differences (a missing
  conformance, a wrong Swift name) that would otherwise make a whole app fail.
- `runner.py` → results directory. `compare.py` → comparison + six scores. `dashboard.py` → static HTML.
- **Rule: a score that needs a reference is `null`/"untested" until there is one.**

### MCP server (`orchard/mcp/server.py`)

Stdio JSON-RPC, no dependencies, protocol 2025-06-18. It offers two tool families:

- mobile-mcp names (`mobile_*`), with `device` and element refs `@eN`;
- XcodeBuildMCP names (`session_set_defaults`, `build_run_sim`, `snapshot_ui`, `tap`, …).

Agents written for either server work unchanged. Action tools can return the screen afterwards
(`screenshot_after`).

## Why isim (and not the others)

Summarised from [docs/audit](docs/audit):

| Candidate | What it is | Verdict |
|---|---|---|
| **isim** (Apache-2.0) | clean-room SDK + frameworks + Mach-O runtime; builds Xcode projects; 208 samples, pytest suites | **base**: lawful, runs UIKit/SwiftUI apps on Linux and WSL2 today. Upstream stalled after 0.36.0 (2026-11-10). |
| x86sim (GPL-3.0) | runs Apple's real arm64 simulator runtimes through a Darling fork + JIT; Metal via metal2vulkan | not the default (it needs Apple's runtime and Xcode parts on non-Apple hardware); since 2026-12-06 the opt-in, personal-use backend for the highest fidelity ([docs/x86sim.md](docs/x86sim.md)) |
| vphone-linux | boots real iOS in QEMU | excluded: runs Apple's iOS off Apple hardware |
| Darling (GPL-3.0) | macOS translation layer | no iOS simulator support; a design reference for Mach IPC/XPC |
| xtool (MIT) | builds/signs/installs iOS apps from Linux with Apple's SDK from a user-supplied Xcode.xip | not the default (licence); its xcodeproj→PIF converter and signing code are reusable |
| swift-build (Apache-2.0) | Xcode's build engine, runs on Linux | adopt later as the build engine; it cannot read .xcodeproj without a PIF converter |

## Device builds, signing, distribution

Building for `iphoneos` needs Apple's SDK, which cannot be used on Linux under its licence. The compliant route is the
one isim documents: develop and test on Linux, then build, sign and upload the same project with Xcode on a macOS CI
runner. An opt-in external-SDK backend (xtool-style, the user's own responsibility) is on the roadmap but is not
enabled by default. See [LIMITATIONS.md](LIMITATIONS.md).

## Repositories

- `orchard` (this repository): CLI, benchmark, MCP server, docs, installer, CI.
- isim patches: the `orchard/fixes` branch of a clean clone of `kolabs-dev/isim` at v0.36.0. Each commit is one topic,
  with its evidence and a test, ready to be proposed upstream ([docs/isim-patches.md](docs/isim-patches.md)). They
  are kept separate from the personal fork's work in progress.
