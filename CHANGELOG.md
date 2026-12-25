# Changelog

All notable changes. Versions follow semantic versioning; dates are UTC.

## [Unreleased]

### Added
- x86Sim 0.20 (`scripts/x86sim-v020.sh`, [docs/x86sim.md](docs/x86sim.md), "x86Sim 0.20"): iOS 26.5 and 27.2 on one
  install, on the GPU, beside the 0.11.0 one. Two fixes for faults of the release are built in:
  `patches/x86sim/v020-dyld-sim-padding.diff` (no iOS 26.5 process started) and
  `patches/x86sim/v020-mtlvk-discrete-copyback.diff` (the screen stood still on a discrete GPU under WSL2).
- `ios native` and the x86sim backend read x86sim's version and leave the graphics driver to x86sim from 0.18 on.
- CI and the reference workflow offer GitHub's `xcode-27` image; their actions are at the current major versions.
- `ios debug` (LLDB: breakpoints on Swift / C / Objective-C lines, `bt`, `frame variable`, Swift `expr`) and the MCP
  tool `debug_app`, on isim's new image list for debuggers; the installer provides libpython 3.12 for Swift's LLDB.
- x86sim backend (opt-in, personal use): Apple's own iOS runtime on Linux; `ios bench run --keep-apps` and
  `--prebuilt` to run the apps Xcode built; Linux builds with Apple's SDK (`x86sim tool xcodebuild`, Metal files with
  `ORCHARD_X86SIM_METAL`). Never the default, nothing from Apple is published. [docs/x86sim.md](docs/x86sim.md)
- `ios native run / stop / x`: build on Linux with Apple's SDK, then install and launch on an x86sim phone
  (`orchard-<model>-<os>`, optional GPU); any x86sim command on that phone.
- `patches/`: orchard's patches to x86sim (iOS 26.5 runtimes, Swift Build setup on Debian/Kali, metal2vulkan on
  Vulkan 1.2) and to Mesa's Dozen driver (GPU rendering on WSL2), each under its project's licence.
- Real-world corpus apps fetched from git at pinned commits (`bench/corpus.d/realworld.toml`: SwiftUI-Kit,
  clean-architecture-swiftui, swift-composable-architecture's Todos and SyncUps); new kinds `launch` and `build`.
- Host calibration (`bench/perf/calibrate.swift`): the performance score normalises timings by each host's speed and
  stays untested without a calibration on both sides. Probe runs default to 5 (medians).
- Reference workflow: `device` input (iPad and other presets), apps kept for the x86sim lane.
- ProbeKit probe `foundation.grouping.locales`.
- isim patches, second round (`orchard/fixes`, [docs/isim-patches.md](docs/isim-patches.md)): ten branches covering
  NSNumber's Swift names and the Objective-C header gaps, Foundation formatters and behaviour, text metrics and
  SwiftUI layout, UIKit controls and colours, value-type configurations, the build tool and app containers, Core Data,
  real-world-app compatibility and LLDB support.
- `xcrun` / `xcodebuild` shims (`scripts/shims/`) for scripts written for macOS: `simctl`, `swiftc`, `clang`,
  `--show-sdk-path`, `build`, `test`, `-list`, `-showBuildSettings`. Device builds and unknown tools fail with an
  explicit reason.
- `ios bench dashboard --embed`: one self-contained HTML file.
- MCP protocol unit tests; shim unit tests.
- isim patches (branch `orchard/fixes`): `ISIM_STATUS_TIME` (a fixed status-bar time, like
  `simctl status_bar override --time`); `URL(string:)` percent-encodes invalid characters (iOS 17 linking, as Apple
  documents), while `encodingInvalidCharacters: false` stays strict; text offered a width a rounding error short of
  its own no longer wraps.

### Fixed
- `ios bench`: a phone that publishes no frame during a Fluidity run is reported (`display: no frames`) instead of
  ending the run with a `KeyError`.
- The x86sim backend no longer stops with a `PermissionError` for a user who cannot read `/root`.
- `ios native run` on a phone that is already up sends it home instead of rebooting it: 4-5 s instead of 35 s. When it
  has to reboot a phone, it stops it first: with x86sim 0.20 a plain `start` left the command waiting for minutes.
- `ORCHARD_X86SIM_NICE` also finds the GPU helper of x86sim 0.18 and later, whose socket folder has a new name.
- xcode backend: no `-sdk` flag (it forced the iOS SDK on embedded watchOS targets); build-only apps use the generic
  simulator destination; `-skipMacroValidation` / `-skipPackagePluginValidation` for packages with macros.
- `scripts/env.sh` no longer exports `LD_LIBRARY_PATH` (it broke isim's `XMLParser`); the toolchain's libxml2 is
  given to build steps only.
- Swift Testing parameterised results are parsed.
- `scripts/bg.sh` keeps jobs started from WSL alive.
- x86sim backend: iOS 26.5 builds resolve Swift packages with the Swift they compile with (6.3.3), and build-only
  apps are built for the run's iOS: TCA's Todos and SyncUps build (compilation 14 of 14 against Xcode 26.6).
- `patches/x86sim/fp16-convert.diff`: the translator's FEAT_FP16 interpreter no longer goes through libgcc's
  soft-float conversions: BGRA video frames 2.1-2.6x faster on iOS 26.5 and 27.2, bit for bit the same.
- `patches/x86sim/fp16-dynarmic.diff`: dynarmic translates the FEAT_FP16 vector instructions of VideoToolbox's BGRA
  conversion (FADD, FSUB, FMUL, FMAX, FMIN, FCVTZU / FCVTZS, UCVTF / SCVTF; FMLA / FMLS inline) with the same results
  and FPSR as its exact FP library: BGRA video frames 57-59 fps on iOS 26.5 and 27.2 (30-36 before), identical
  frames. Also fixes dynarmic's FCVTZU of a negative value that rounds to zero (IXC, not IOC, as on Arm).
- x86sim IPC spin (`patches/x86sim/ipc-reply-spin.diff`, `scripts/x86sim-ipc-spin.sh`): a darlingserver call's
  reply is polled for before the calling thread sleeps, and darlingserver polls for the next call before it sleeps.
  Each Mach trap paid two wake-ups of an idle vCPU; VieLift's list drags on iOS 27.2 go from 37-41 to 56-60 frames
  per second (the VM's CPU during the drag up by a third, for 50 % more frames), Settings' push / pop animations from
  46-50 to 58-62. Not on iOS 26.5: once its AOT image held its libraries, Settings' drags gained nothing from the
  spins and hitched more; `X86SIM_IPCSPIN_SKIP` leaves a Darling tree's darlingserver original.
- x86sim AOT image by heat (`patches/x86sim/aot-app-heat.diff`, in `scripts/x86sim-deploy.sh`): app chunks compete
  with the system libraries for the shared AOT image by heat, both ways. Installs had pushed UIKitCore, SwiftUI,
  Foundation and most other libraries out of the iOS 27.2 and 26.5 images (774 MB and 1086 MB of app chunks, most of
  them never run); after a full rebuild, cold launches on iOS 27.2 translate 1-2K blocks instead of 330-380K (0.1 s
  instead of 2.5-2.9 s) and settle in 3.0-4.6 s instead of 5.4-7.7 s.

## [0.1.0] - 2026-12-05

### Added
- Audit of existing projects and their licences (`docs/audit/`); isim chosen as the simulator backend.
- Parity benchmark: `ios bench run | compare | dashboard`, with isim (Linux) and xcode (macOS reference) backends.
  The six headline scores stay `null` / untested without a reference run.
- Corpus v1: ProbeKit (408 API-behaviour probes; XCTest, Swift Testing and XCUITest targets with designed outcomes),
  Screens (18 deterministic screens, 6 also in dark mode); compile probes.
- `ios` CLI: `doctor`, `setup`, `sdk list`, `device list`, `simulator create|boot|shutdown|erase|delete|snapshot|list`,
  `install`, `uninstall`, `build`, `run`, `dev`, `test`, `screenshot`, `record`, `logs`, `ui`, `tap`, `swipe`, `type`,
  `send`, `openurl`. `debug`, `archive` and `export` exit with status 2 and the reason.
- MCP server `orchard-mcp`: 38 tools, with mobile-mcp and XcodeBuildMCP tool names.
- `scripts/install.sh` (idempotent, `--dry-run`, `--from-source`), `scripts/build-isim.sh`, CI workflows (unit
  tests; Xcode reference on macOS runners).
- isim patches on `orchard/fixes`: ListFormatter `string(from:)`; NSArray / NSOrderedSet / NSDictionary Swift
  literals; `@preconcurrency` on UIViewRepresentable and UIViewControllerRepresentable; no Pango auto-hyphens at
  intra-word breaks.
