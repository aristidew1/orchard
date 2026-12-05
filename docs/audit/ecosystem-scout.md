# Ecosystem scout: iOS build and simulation on Linux, plus agent tooling

Date: 2026-12-05. Scope: projects other than the ones already audited elsewhere (xtool-org/xtool, x86sim/xtool, x86sim/x86sim, arxdeus/xcross, darlinghq/darling, kolabs-dev/isim, swiftlang/swift, swiftlang/swift-build).

## How this was checked

- **Metadata** (stars, SPDX license, last commit on the default branch, archived flag) came from the GitHub REST API on 2026-12-05 (`gh api repos/O/R` and `repos/O/R/commits?per_page=1`). "Last commit" means the newest commit on the default branch. "Pushed" can be newer when work happens on other branches.
- **"Verified"** means I read the README and also something concrete: the source tree, tool definitions, license files or recent issues. **"Claimed"** means the statement comes from the project's own docs and I did not reproduce it. I built and ran nothing, installed nothing and cloned nothing.
- **License:** where GitHub reports `NOASSERTION`, I read the LICENSE file and give the real terms. `none` means the repo has **no license file**, so by default no reuse rights are granted.
- **Legal shorthand:** "Apple-runtime risk" means the project runs Apple's proprietary iOS or simulator software outside Apple hardware. Apple's software license agreements tie that software to Apple-branded hardware, so these projects are suitable for research and internal use only. They must never redistribute Apple bits. This is not legal advice.

---

## Executive summary (what changed in 2025–2026)

1. **Real iOS now boots on x86-64 Linux.** `YahiaAngelo/vphone-linux` (Oct 2026, 374★) runs vphone-cli's virtual iPhone (iOS 26.6.2 and 27.x on Apple's `vresearch101` PCC research platform) in a QEMU fork under TCG. It reaches the home screen, and Metal is drawn through `steelbrain/reims-vgpu` and `steelbrain/metal2vulkan`. Apps built with xtool install and run. A follow-up experiment (`sarut0bi/vphone-ios-runner`) drove that VM with the **real WebDriverAgent and Appium's XCUITest driver on Linux**: 34 of 35 Safari scenarios passed, against 29 of 35 on a macOS simulator, at about 2.3× the time. This is a second fidelity tier: a real device OS rather than a simulator runtime. The legal risk is high.
2. **Metal to Vulkan translation is now real and reusable.** `steelbrain/metal2vulkan` (GPL-2.0+ OR LGPL-3.0+, Rust, about 10.7k commits since Jul 2026) and `darlinghq/indium` (0BSD, C++, active Dec 2026) both translate compiled Metal AIR to SPIR-V and provide a Metal-shaped runtime on Vulkan 1.3. x86sim already forks both. **There is still no open-source MSL source → AIR compiler**; both translators consume metallibs.
3. **The agent layers on top of x86sim have matured fast.** `Developing-Gamer/agent-sim` (Apache-2.0, 691★, created 2026-11-21) wraps x86sim with an accessibility-tree `snapshot`, ref-based `tap`, an MCP server, device pools and H.264 browser streaming. Its KNOWN_ISSUES.md is a goldmine of runtime fixes.
4. **Build-side gaps are closing.** `xtool-org/AssetKit` (MIT) is a clean-room `.xcassets` → `Assets.car` writer (CoreUI 970). `xtool-org/OpenAppleMacros` (MIT) replaces Xcode's macro plugin server. There are NIB archive encoders in Rust (Apache-2.0) and Python (GPL-3.0). **Still missing:** a storyboard/xib → nib compiler, a `momc` replacement, and a `.xcstrings` compiler.
5. **iOS MCP servers have consolidated.** **mobile-next/mobile-mcp** (Apache-2.0, **11,125★**) is the most popular. **getsentry/MobileBuildMCP** (MIT, 6,627★) is the renamed XcodeBuildMCP and is the de facto build/run server. Apple ships its own Xcode MCP bridge (`xcrun mcpbridge`, Xcode 26.3, 20 IDE tools). The recommended compatibility target is in the last section.

---

## 1. iOS app execution on non-Apple hosts

| Project | License | ★ | Last commit | What it actually does (verified) | Maturity | Value for us |
|---|---|---|---|---|---|---|
| [YahiaAngelo/vphone-linux](https://github.com/YahiaAngelo/vphone-linux) | MIT (glue); submodules GPL-3.0/AGPL-3.0 (QEMU), GPL-2.0+ OR LGPL-3.0+ (vGPU, m2v) | 374 | 2026-11-25 | Boots a vphone-cli VM bundle on Linux: QEMU `-M vresearch101`, `apple-gxf` CPU (GXF/SPRR for SPTM/TXM), emulated SEP, USB touchscreen, vsock to the `vphoned` guest daemon (apps.launch, file upload, unlock), and Metal through reims-vgpu + metal2vulkan. Can also **create** the VM on Linux from Apple IPSWs using the open OpenAVB/OpenSEP ROMs. Includes QMP touch tooling and `install-ipa.py` for xtool-built apps. | Verified from README, docs and issues. Tested on Fedora 44 + NVIDIA (claimed); Ubuntu 24.04 too old (no libtatsu); WSL2 works on lavapipe. Under x86 TCG: cold app launch ~19–20 s, Settings scroll ~60–68 fps (claimed). Open issues include lavapipe crashes and blackouts (#70, #71). | **Borrow / optional backend.** A "real iOS" fidelity tier, driven over QMP and vsock by separate processes. The MIT glue shows how to stay license-clean against the GPL/AGPL QEMU. |
| [Lakr233/vphone-cli](https://github.com/Lakr233/vphone-cli) | MIT | 17,252 | 2026-12-04 | Runs iOS in Apple's Virtualization.framework on PCC research VMs (Apple Silicon Mac only). Provides firmware patching, CFW, `vphoned` and an automation API. | Verified (README). Very active. | **Ideas only** (Mac host). It is the upstream that vphone-linux depends on: its `fw prepare/patch` tooling is built for Linux by vphone-linux. |
| [steelbrain/reims-vgpu](https://github.com/steelbrain/reims-vgpu) | GPL-2.0+ OR LGPL-3.0+ | 943 | 2026-12-05 | A virtual GPU for macOS guests in QEMU, implementing Apple's ParavirtualizedGraphics protocol on the host's Vulkan. Ships its own guest drivers and a VM tool (`reims-ctl`); runs arm64 macOS 14–27 on x86 Linux under TCG. Needs Linux ≥7.2 on AMD (claimed). | Verified (README, license). Beta. | **Borrow.** The reference for paravirtual Metal on a Linux host, if we ever run Apple guests in a VM. |
| [sarut0bi/vphone-ios-runner](https://github.com/sarut0bi/vphone-ios-runner) | MIT | 0 | 2026-12-01 | A documented experiment: a Docker CI runner on a GPU-less, KVM-less Hetzner box that boots vphone-linux and starts **Appium's WebDriverAgent** inside iOS 26.6.2 (testmanagerd from Xcode's DDI, re-signed ad hoc). Runs W3C/XCUITest tests from Linux. | Claimed measurements (34/35 vs 29/35, 2.3× slower, ~28 min cold to first run). The repo holds scripts and docs only. | **Borrow.** Proof that the WDA/XCUITest protocol works against a Linux-hosted iOS. **Legal:** uses Xcode's Developer Disk Image (Apple proprietary); the repo itself warns that a legal review is needed. |
| [pluginslab/vphone-mcp](https://github.com/pluginslab/vphone-mcp) | **none** | 93 | 2026-03-29 | Python MCP server for vphone-cli VMs: `screenshot`, `tap(x,y)`, `swipe`, `go_home`, `open_app(name)`, and so on. | Verified (README). Small. | Ideas only. No license, so it cannot be reused. |
| [Developing-Gamer/agent-sim](https://github.com/Developing-Gamer/agent-sim) | Apache-2.0 | 691 | 2026-12-03 | An agent layer **on x86sim**: AX-tree `snapshot` with `@eN` refs (includes WebKit content and SpringBoard), ref- or text-based `tap`, `type`, `wait`, `.ipa` → simulator conversion, pools, H.264/WebCodecs browser view, and an MCP server over stdio or SSH. Ships patches to x86sim (guest thread stacks, fault handler) and a SpringBoard hook. | Verified (README, `mcp.rs`, KNOWN_ISSUES, issues). "Early". Runs on Ubuntu 24.04 with lavapipe (no GPU). | **Borrow heavily** (permissive). Its KNOWN_ISSUES table is a list of runtime bugs and fixes that apply directly to any x86sim-based simulator: Gigacage, the `slim` service lists, AX prefs reset, per-process dynarmic code cache, NFD filenames, umask/launchd. |
| [touchHLE/touchHLE](https://github.com/touchHLE/touchHLE) | MPL-2.0 | 4,121 | 2026-10-13 (v0.3.0 2026-10-01) | Rust HLE for **early 32-bit iPhone OS apps**: its own Mach-O loader/dyld, ARM32 CPU, and reimplemented Foundation/UIKit/CoreAnimation/CoreGraphics/OpenGL ES/OpenAL (see `src/frameworks/`). Patches go to an external review site. | Verified (source tree). Mature for its niche. | **Ignore as runtime** (it cannot run modern arm64 Swift apps). Possibly borrow HLE patterns. MPL-2.0 is file-level copyleft and compatible with MIT/Apache combinations. |
| ChefKiss Inferno (ex-QEMUAppleSilicon) — [GitHub archive](https://github.com/ChefKissInc/Inferno), now `git.chefkiss.dev/AppleHax/Inferno` | GPL-3.0; own code AGPL-3.0 | 4,041 (archived) | 2026-07-29 (GitHub) | QEMU machine for the iPhone 11 (t8030): the base that vphone-linux's QEMU forks. | GitHub mirror archived; the new host refused automated fetch (HTTP 403). An issue on vphone-linux claims upstream now supports all iPhone 11 iOS versions (unverified). | **Watch.** AGPL code and branding restrictions. |
| [devos50/qemu-ios](https://github.com/devos50/qemu-ios) | GPL (QEMU) | 1,295 | 2025-01-02 | QEMU models of the iPod touch 1G/2G. | Verified. Legacy. | Ignore. |
| [alephsecurity/xnu-qemu-arm64](https://github.com/alephsecurity/xnu-qemu-arm64) | GPL (QEMU) | 1,465 | 2021-09-16 | iOS 12 kernel and shell on QEMU. | Stale. | Ignore. |
| [ipasimulator/ipasim](https://github.com/ipasimulator/ipasim) | MIT | 954 | 2023-04-25 | iOS emulator for Windows (WinObjC-based). | Stale. | Ignore. |
| [AdamMusa/universal-ios-runtime](https://github.com/AdamMusa/universal-ios-runtime) | GPL-3.0 | 0 | 2026-11-25 | A **fork of x86sim** repackaged for the "Universal" product; claims iOS, iPadOS, tvOS, watchOS and visionOS runtimes. | Verified it is a fork. | Covered by the x86sim audit. Note that several forks/mirrors exist (x86code/x86code and others). |
| [inigo99/scion](https://github.com/inigo99/scion) | MIT | 3 | 2026-11-26 | A Wine-like Mach-O loader **for Windows** with its own framework layer: runs some AppKit/SwiftUI/Metal macOS apps; arm64 through dynarmic. | Verified (README, 60 commits). Experimental. | Watch. A permissive clean-room HLE approach for macOS apps. |
| [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU) | NOASSERTION | 3,297 | 2026-12-04 | Boots iOS/macOS on non-Apple **ARM64 hardware** through UEFI, with native drivers such as `NativeMetal` (AIR → NIR → IR3 for Adreno). | README only. | Ignore for an x86 host. `NativeMetal`'s AIR → NIR path is an interesting alternative to SPIR-V. |
| Noise | various | ≤31 | 2026 | `PYiOS`, `iLEmu`, `QuinceOS`, `ios-emulator-linux`, `ios-sweet-qemu-placeholder`, and similar. | Vaporware, placeholders or game emulators. | Ignore. |

**Approach comparison.** There are three viable patterns on Linux. (a) **Simulator runtime on a Darwin-compatible layer**: x86sim, agent-sim, isim (audited elsewhere). This is the closest to Xcode's Simulator, at arm64→x86 JIT cost. (b) **Full-system VM of a real iOS**: vphone-linux. This gives the highest OS fidelity (real SpringBoard, real WDA/XCUITest) but is slow under TCG, needs about 60 GB of disk and an hour to create, and carries the highest legal risk. (c) **Clean-room HLE**: touchHLE-style. This is legally the cleanest, but there is no modern-iOS candidate. An Android-emulator-like design (QEMU + paravirt GPU + host translation, like goldfish/gfxstream) is effectively what vphone-linux has become.

---

## 2. Graphics: Metal, Core Animation/Graphics, renderers, fonts

| Project | License | ★ | Last commit | What it does (verified) | Maturity | Value |
|---|---|---|---|---|---|---|
| [steelbrain/metal2vulkan](https://github.com/steelbrain/metal2vulkan) | GPL-2.0-or-later **OR** LGPL-3.0-or-later | 360 | 2026-12-05 | Crates: `metal2vulkan` (AIR/metallib or `.ll` → per-stage SPIR-V for compute, render, tessellation, tile and mesh pipelines, plus layout and interface JSON); `metal2vulkan-runtime` (the Metal API on Vulkan 1.3 through `ash`); `metal2vulkan-air` (metallib/bitcode reader). It refuses unsupported features with a typed error ("never returns a module that computes something else") and records precision notes. There is a CLI with repro bundles. | Verified (README, crates, issues #9–#19 show ANGLE/IOSurface/Spotlight work). Beta 0.2.0, not on crates.io; Rust ≥1.98. Heavily agent-developed (AGENTS.md is 30 KB). | **Reuse (top pick)** for a GPU-accelerated Metal path. Choose the **LGPL-3.0+** option and keep it a separately relinkable library (Rust static linking makes LGPL compliance awkward, so ship it as a `cdylib` or a separate process). The GPL-2.0+ option allows combination with GPL-3 x86sim. |
| [darlinghq/indium](https://github.com/darlinghq/indium) | **0BSD** | 69 | 2026-12-04 | A Metal implementation on Vulkan 1.3 with a Metal-cpp-like C++ API, plus **Iridium**, a standalone AIR → SPIR-V translator with an `mtl2spv` CLI. Keeps on-disk translation and pipeline caches. Includes IndiumKit (a test MetalKit). | Verified (README, commits on 2026-12-04, issues on argument buffers). Less complete than metal2vulkan: argument buffers and pointer arithmetic are still open. | **Reuse when a permissive license matters** (0BSD fits any project). A strong fallback or secondary backend. |
| [x86sim/darling-metal](https://github.com/x86sim/darling-metal) / [darlinghq/darling-metal](https://github.com/darlinghq/darling-metal) | **none** | 16 | 2026-12-04 | An ABI-compatible Metal/MetalKit/MPS framework layer (the Objective-C face over Indium). | README only. | Covered under Darling. No license file. |
| [xenios-jp/spirv2air](https://github.com/xenios-jp/spirv2air) | BSD-3-Clause | 7 | 2026-11-23 | SPIR-V → AIR/metallib writer, without LLVM (the reverse direction). | README only. | Ignore (wrong direction), but useful as an independent description of the AIR format. |
| [KhronosGroup/SPIRV-Cross](https://github.com/KhronosGroup/SPIRV-Cross) | Apache-2.0 | 2,568 | 2026-12-04 | SPIR-V → MSL/GLSL/HLSL. | Mature. | Utility for tests (round-trips); not MSL → SPIR-V. |
| **MSL source → AIR compiler** | — | — | — | **None found.** A web search turned up no open MSL compiler. Apple's `metal` toolchain is macOS-only; its Windows build is proprietary. Only `metal2vulkan` accepts LLVM `.ll`, not MSL. | Gap | Apps that ship `.metal` sources cannot be compiled on Linux without Apple's compiler. Plan to precompile on a Mac or under the user's own Apple toolchain, or support only metallibs. |
| [gnustep/libs-quartzcore](https://github.com/gnustep/libs-quartzcore) | LGPL-2.1 | 123 | 2026-11-16 | Core Animation API on OpenGL 2.0 (2012 GSoC core). | README dated 2012; still gets commits. | Borrow ideas; too old for iOS 17+ CA semantics. |
| [gnustep/libs-opal](https://github.com/gnustep/libs-opal) | LGPL-2.1 | 23 | 2026-09-28 | Quartz 2D-like API on Cairo. | Low activity. | Borrow ideas. |
| [darlinghq/darling-cocotron](https://github.com/darlinghq/darling-cocotron) | **MIT** | 53 | 2026-12-05 | Darling's Cocotron fork: AppKit, **CoreGraphics + Onyx2D, CoreText, QuartzCore, CoreAutoLayout, CoreData**, all under MIT and being worked on daily. | Verified (tree, commits on 2026-12-05). | **Borrow/reuse** for a clean-room CG/CT/CA layer. The MIT license is the most permissive full CG stack available. |
| [OpenSwiftUIProject/OpenCoreGraphics](https://github.com/OpenSwiftUIProject/OpenCoreGraphics) | MIT | 8 | 2026-11-22 | A pure Swift CoreGraphics types/API subset for OpenSwiftUI. | "Early development". | Watch. |
| [1amageek/OpenCoreGraphics](https://github.com/1amageek/OpenCoreGraphics) | **none** | 9 | 2026-08-19 | A pure Swift CG implementation. | Small. No license. | Ignore (no license). |
| [linebender/vello](https://github.com/linebender/vello) | Apache-2.0 OR MIT | 4,563 | 2026-12-04 | GPU compute 2D renderer (wgpu). | Mature-ish. | Candidate backend for a clean-room CG/CA renderer. |
| [google/skia](https://github.com/google/skia) | BSD-3-Clause | 11,067 | 2026-12-05 | Full 2D library (Graphite on Vulkan). | Mature. | Most robust CG-like backend for a clean-room path. Flutter's Cupertino widgets (BSD-3) are the most complete open "iOS look" reference. |
| [gfx-rs/wgpu](https://github.com/gfx-rs/wgpu) | Apache-2.0 OR MIT | 18,713 | 2026-12-05 | WebGPU in Rust (naga outputs MSL; it does **not** read MSL). | Mature. | Infrastructure only. |
| Fonts: [rsms/inter](https://github.com/rsms/inter) | OFL-1.1 | 20,150 | 2024-11-19 | The closest open look-alike to SF Pro (it has optical sizes). | Mature. | **No metric-compatible SF Pro clone exists** (searched; alternative-font sites claim only visual similarity). With x86sim/vphone, SF fonts come from the user-downloaded Apple runtime, so fidelity is native and nothing is redistributed. For a clean-room mode, use Inter and accept layout drift. **Never ship SF Pro or SF Symbols** (licensed for Apple platforms only); use Lucide (ISC) for symbol placeholders. |

---

## 3. Clean-room framework reimplementations

| Project | License | ★ | Last commit | What it does (verified) | Maturity | Value |
|---|---|---|---|---|---|---|
| [OpenSwiftUIProject/OpenSwiftUI](https://github.com/OpenSwiftUIProject/OpenSwiftUI) | MIT | 2,578 | 2026-12-05 | A SwiftUI API reimplementation: layout, animation, gestures, text and localization (on Darwin). **Linux (Ubuntu 22.04): build, test and deploy with the *stdout renderer* only; "Linux UI framework integration is not available yet."** Android and WASI are preview branches; Windows is unsupported. **On Darwin it uses many private Apple frameworks.** The README says it is "for learning and research purposes". It uses the Compute backend for its view graph on Linux. | Verified (README, 1,361 commits). Early. | **Watch / long-term borrow.** It cannot render a SwiftUI app on Linux today. The MIT license is fine, but avoid any Darwin private-framework code paths. |
| [OpenSwiftUIProject/OpenAttributeGraph](https://github.com/OpenSwiftUIProject/OpenAttributeGraph) | MIT | 119 | 2026-09-28 | Open AttributeGraph; the cross-platform version is "not fully implemented". | Verified. | Watch. |
| [jcmosc/Compute](https://github.com/jcmosc/Compute) | MIT | 32 | 2026-12-03 | An AttributeGraph reimplementation (C++/Swift); the backend OpenSwiftUI uses on Linux. | Verified (543 commits). | Watch. |
| [moreSwift/swift-cross-ui](https://github.com/moreSwift/swift-cross-ui) | MIT | 1,812 | 2026-11-29 | A SwiftUI-*inspired* (not source-compatible) declarative UI with Gtk4/Gtk3/WinUI/AppKit/UIKit/Android backends. | Verified (README). Active, v0.2.x. | Ignore for fidelity (not the SwiftUI API); useful for a native Linux launcher UI. |
| [skiptools/skip](https://github.com/skiptools/skip) | Apache-2.0 | 3,282 | 2026-12-02 | SwiftUI → Jetpack Compose (and native Swift on Android). | Mature (Android-focused). | Ideas only (its SkipUI maps the SwiftUI API). |
| [flowkey/UIKit-cross-platform](https://github.com/flowkey/UIKit-cross-platform) | MIT | 664 | 2026-12-04 | A UIKit subset in Swift on SDL for Android and macOS. | Verified. Active but narrow. | Borrow ideas (a UIKit-on-SDL layout and event loop). |
| [gnustep/libobjc2](https://github.com/gnustep/libobjc2) | MIT | 510 | 2026-12-02 | An Objective-C runtime for clang (non-Apple ABI). | Mature. | Only useful for a clean-room Objective-C stack; the x86sim path uses Apple's own objc. |
| [gnustep/libs-base](https://github.com/gnustep/libs-base), [libs-gui](https://github.com/gnustep/libs-gui), [libs-corebase](https://github.com/gnustep/libs-corebase), libs-back | Library code LGPL (COPYING.LIB); GitHub shows GPL because of the tools' COPYING | 1,005 / 318 / 45 / 57 | 2026-12-04 / 12-02 / 10-23 / 11-29 | Foundation, AppKit and CoreFoundation clones (not UIKit). | Mature, AppKit-era. | Low value for iOS fidelity. |
| [microsoft/WinObjC](https://github.com/microsoft/WinObjC) | MIT | 6,218 | 2022-11-28 (**archived**) | A UIKit/Foundation/CG/CA reimplementation for Windows. | Dead. | Borrow code selectively (MIT). |
| [BigZaphod/Chameleon](https://github.com/BigZaphod/Chameleon) | BSD-3-Clause | 3,437 | 2014-05-16 | UIKit on macOS. | Dead. | Historical. |
| [OpenCombine/OpenCombine](https://github.com/OpenCombine/OpenCombine) | MIT | 2,792 | 2023-10-20 | Combine reimplementation. | **Stale**; a maintained fork exists at OpenSwiftUIProject/OpenCombine (6★, 2026-09-29). | Use the fork if a clean-room Combine is needed. |
| [TokamakUI/Tokamak](https://github.com/TokamakUI/Tokamak) | Apache-2.0 | 2,830 | 2023-02-04 (**archived**) | SwiftUI-compatible framework for WASM/GTK. | Dead. | Ignore. |
| [swiftlang/swift-foundation](https://github.com/swiftlang/swift-foundation) | Apache-2.0 | 2,695 | 2026-12-04 | The new shared Foundation (Essentials + Internationalization); corelibs-foundation is rebuilt on it. | Mature. | Standard on Linux toolchains. |
| [AparokshaUI/adwaita-swift](https://github.com/AparokshaUI/adwaita-swift) | MIT | 810 | 2024 (archived, moved) | Libadwaita bindings. | Moved off GitHub. | Ignore. |

**Takeaway:** no clean-room stack can run an unmodified modern SwiftUI/UIKit app on Linux in 2026. Fidelity still requires Apple's runtime (x86sim/isim) or real iOS (vphone-linux). Clean-room work is only worth pursuing as a "lite" mode for previews and tests (OpenSwiftUI + Compute + darling-cocotron CG + Skia/Vello).

---

## 4. Build tooling on Linux

| Project | License | ★ | Last commit | Linux status (verified) | Value |
|---|---|---|---|---|---|
| [yonaskolb/XcodeGen](https://github.com/yonaskolb/XcodeGen) | MIT | 9,005 | 2026-12-04 | CI runs `swift test` on ubuntu-latest, so project generation works on Linux. | **Reuse** to turn `project.yml` into `.xcodeproj` for round-trips with Mac users. |
| [tuist/XcodeProj](https://github.com/tuist/XcodeProj) | MIT | 2,228 | 2026-11-10 | Linux build and test jobs in CI. | **Reuse** to read and write `.pbxproj` (needed to build from existing Xcode projects). |
| [tuist/tuist](https://github.com/tuist/tuist) | MIT (default; mixed licenses for the server parts) | 5,871 | 2026-12-05 | The CLI runs on Linux since 2026-02-16 (official blog), but **`tuist generate` stays macOS-only**. | Ignore for generation. |
| [cpisciotta/xcbeautify](https://github.com/cpisciotta/xcbeautify) | MIT | 1,563 | 2026-08-10 | "Supports macOS & Linux". | **Reuse** to format the output of our xcodebuild-compatible shim so tooling that expects xcbeautify output keeps working. |
| [xtool-org/AssetKit](https://github.com/xtool-org/AssetKit) | MIT (+ vendored LZFSE, BSD-3) | 4 | 2026-05-25 | **Clean-room `actool`:** `.xcassets` → `Assets.car` (CoreUI 970, iOS 16+). Covers imageset (PNG; SVG with rsvg rasterized fallbacks; JPEG), colorset (sRGB/P3, dark/light) and appiconset (plus the loose PNGs SpringBoard expects). Byte-deterministic across Linux and macOS. Lacks PDF, data sets, stickers and the multi-rendition fanout. | **Reuse.** It answers "is there an open-source .car writer?": yes. Only 10 commits, so expect gaps. A sibling of xtool, not a deep dive here. |
| [viraptor/actool](https://github.com/viraptor/actool) | **none** | 12 | 2026-06-03 | A Rust clean-room actool (LZFSE; deepmap2 only via macOS private APIs), "implemented almost entirely automatically by Claude". | **No license, so no reuse.** At most a behavioral reference, or ask the author to license it. |
| [iineva/bom](https://github.com/iineva/bom) | **none** | 19 | 2025-02-26 | Go `Assets.car` *decoder*. | Reference only (no license). |
| [bartoszj/acextract](https://github.com/bartoszj/acextract) | MIT | 434 | 2019 | `.car` extractor (macOS, uses CoreUI). | Ignore. |
| [michaelwright235/nibarchive](https://github.com/michaelwright235/nibarchive) | Apache-2.0 | 6 | 2025-05-28 | Rust **NIBArchive decoder/encoder**. | **Reuse** as the output stage of a future ibtool. |
| [MatrixEditor/nibarchive](https://github.com/MatrixEditor/nibarchive) | GPL-3.0 | 13 | 2026-08-30 | Python NIB parser *and builder*. | Reference (GPL). |
| [AliEmreSenel/xtool-ibtool-gt](https://github.com/AliEmreSenel/xtool-ibtool-gt) | **none** | 1 | 2026-11-03 | A ground-truth corpus: open-source xibs/storyboards compiled by Apple's ibtool. Suggests xtool-side ibtool work is starting. | Watch; the corpus holds Apple-tool output. |
| storyboard/xib → nib compiler | — | — | — | **None found** (davidquesada/ibtool, Python, 2015, no license, is a utility, not a compiler). | **Gap / opportunity.** |
| [atomicbird/momcom](https://github.com/atomicbird/momcom) | MIT | 30 | 2013 | Experimental Core Data model compiler. | **Gap:** no modern `momc` replacement. Core Data can still load an `.xcdatamodel` compiled at runtime (`NSManagedObjectModel`), which is a possible shim. |
| `.xcstrings` | — | — | — | [liamnichols/xcstrings-tool](https://github.com/liamnichols/xcstrings-tool) (MIT, 373★, 2025-08) generates Swift accessors; [Ryu0118/xcstrings-crud](https://github.com/Ryu0118/xcstrings-crud) (MIT) edits catalogs and has an MCP server. **No open compiler from `.xcstrings` to `.strings`/`.stringsdict`** was found. | Small gap: the JSON → `.strings`/`.stringsdict` conversion is straightforward to write ourselves. |
| [xtool-org/OpenAppleMacros](https://github.com/xtool-org/OpenAppleMacros) | MIT | 13 | 2026-10-20 | A drop-in `swift-plugin-server` that reimplements the Apple SDK macros (SwiftUI `#Preview`, Observation, and others), aiming for byte-for-byte expansion versus Xcode 27.0. Partially complete. | **Reuse.** Without it, `@Observable` and `#Preview` code does not compile on Linux. |
| [xtool-org/xload](https://github.com/xtool-org/xload) | MIT | 1 | 2026-11-03 | Runtime support for hot reloading (with an InjectionLite fork). | Watch (edit-reload loop for agents). |
| [indygreg/apple-platform-rs](https://github.com/indygreg/apple-platform-rs) (`rcodesign`) | MPL-2.0 (per crate) | 899 | 2026-08-09 | Mach-O and bundle signing plus notarization from Linux, and BOM/DMG/XAR crates. | **Reuse** for signing and packaging. |
| [zhlynn/zsign](https://github.com/zhlynn/zsign) | MIT | 1,981 | 2026-10-20 | Fast cross-platform IPA re-signing. | Reuse (xtool already forks it). |
| [ProcursusTeam/ldid](https://github.com/ProcursusTeam/ldid) | AGPL-3.0 | 303 | 2026-11-17 | Fake or real signatures and entitlements. | Use only as a CLI (AGPL). |
| [tpoechtrager/cctools-port](https://github.com/tpoechtrager/cctools-port) / [osxcross](https://github.com/tpoechtrager/osxcross) | APSL-2.0 parts (no SPDX detected) / GPL-2.0 | 819 / 3,434 | 2026-11-08 / 2026-12-03 | Apple linker and tool ports for Linux. | Reference; lld-macho has mostly replaced them. |
| [theos/theos](https://github.com/theos/theos) | GPL-3.0+ (with an output exception) | 4,958 | 2026-11-07 | Jailbreak-oriented build system for iOS from Linux. | Ignore for app builds. |
| [CocoaPods/CocoaPods](https://github.com/CocoaPods/CocoaPods) | MIT | 14,829 | 2026-11-15 | Ruby; dependency resolution can run on Linux, but building needs xcodebuild. Linux use is **unverified** here. | Low value; support SwiftPM first. |
| Kotlin/Native (JetBrains/kotlin) | Apache-2.0 | 53,762 | 2026-12-04 | Official docs: any host can compile **klibs** for Apple targets, but **final Apple binaries and frameworks require macOS**. | KMP apps need a link step we would have to provide (lld + SDK), which is unsupported upstream. |
| Flutter | BSD-3-Clause | 181,607 | 2026-12-05 | `flutter build ios` drives xcodebuild; AOT `gen_snapshot` for iOS only runs on macOS (xcross handles debug builds). | Covered by the xcross audit. |
| [swiftlang/swift-sdk-generator](https://github.com/swiftlang/swift-sdk-generator) | Apache-2.0 | 242 | 2026-12-03 | Generates cross-compilation SDK bundles. | Possibly the official packaging format for a Darwin SDK artifact bundle. |
| [bazelbuild/rules_apple](https://github.com/bazelbuild/rules_apple) | Apache-2.0 | 600 | 2026-12-05 | Requires macOS execution for most actions. | Ignore. |

---

## 5. Device-side from Linux

| Project | License | ★ | Last commit | What it does (verified) | Value |
|---|---|---|---|---|---|
| [doronz88/pymobiledevice3](https://github.com/doronz88/pymobiledevice3) | GPL-3.0 | 3,156 | 2026-12-03 | Pure Python: lockdown, iOS 17+ **RemoteXPC/RSD tunnels without root**, CoreDevice services (`remote/core_device/*`), DVT (screenshot, location), DDI mounting, and `cli/developer/debugserver.py` for LLDB attach. | **Reuse as a CLI/subprocess** (GPL-3). The most complete protocol reference. |
| [danielpaulus/go-ios](https://github.com/danielpaulus/go-ios) | MIT | 2,366 | 2026-11-20 | Single Go binary: `ios tunnel start` for iOS 17+ (userspace tunnel option), XCTest/WebDriverAgent runs on Linux, `ios debug` (LLDB), debug proxy. Used by Sauce Labs and HeadSpin (claimed). | **Reuse** (MIT) for real-device install, run and XCTest. |
| [jkcoxson/idevice](https://github.com/jkcoxson/idevice) | MIT | 614 | 2026-12-02 | Rust library: usbmuxd, lockdown, **RSD/RemoteXPC**, `core_device_proxy` with an in-process TCP stack, DVT (screenshot, location, graphics), `debug_proxy`, and a **C/C++ FFI** usable from Swift. Powers StikDebug. | **Reuse (best for embedding):** permissive, a library rather than a CLI, with a C ABI. |
| [libimobiledevice/libimobiledevice](https://github.com/libimobiledevice/libimobiledevice) | LGPL-2.1 | 8,416 | 2026-11-25 | The classic protocol library. A code search found no RemoteXPC/tunnel implementation, so it is limited on iOS 17+ developer services. | Reuse for pre-17 or basic services only (vphone-linux depends on libimobiledevice-glue and libtatsu for restore). |
| [StikDebug/StikDebug](https://github.com/StikDebug/StikDebug) | AGPL-3.0 | 3,404 | 2026-11-20 | On-device JIT enabler and debugger (iOS 17.4+) built on idevice. | Ideas. |
| [SideStore/SideStore](https://github.com/SideStore/SideStore) | AGPL-3.0 | 7,905 | 2026-11-07 | On-device sideloading. | Ignore (needs an Apple ID, which must stay the user's action). |
| [Dadoum/Sideloader](https://github.com/Dadoum/Sideloader) | GPL-3.0 | 1,113 | 2026-11-06 | Linux sideloader (D language). | Ignore; xtool covers deploy. |
| [NyaMisty/AltServer-Linux](https://github.com/NyaMisty/AltServer-Linux) | AGPL-3.0 | 1,238 | 2025-03-16 | AltServer on Linux. | Stale; ignore. |
| [appium/WebDriverAgent](https://github.com/appium/WebDriverAgent) + [appium-xcuitest-driver](https://github.com/appium/appium-xcuitest-driver) | BSD-3-Clause / Apache-2.0 | 2,002 / 908 | 2026-11-20 / 12-04 | A W3C WebDriver server inside iOS (XCTest), plus the Appium driver. Shown working against vphone-linux from Linux. | **Reuse** as the "accessibility and automation inside the guest" agent for the real-iOS tier. Building WDA needs Xcode's XCTest (Apple SDK); running it needs testmanagerd from the DDI (Apple). |

**LLDB from Linux:** pymobiledevice3 (`developer debugserver`), go-ios (`ios debug`) and idevice (`debug_proxy`) each start `debugserver` over RSD and expose a gdb-remote port that an LLDB built on Linux can connect to (claimed by each project; not tested here).

---

## 6. Agent tooling: iOS MCP servers

| Project | License | ★ | Last commit | Tool surface (verified from source) | Platform | Notes |
|---|---|---|---|---|---|---|
| [mobile-next/mobile-mcp](https://github.com/mobile-next/mobile-mcp) | Apache-2.0 | **11,125** | 2026-11-30 (v1.0.21) | About 36 `mobile_*` tools: devices, apps, tap/double-tap/long-press/drag by `@eN` ref or x,y, swipe, type, buttons, screenshot (clip/scale), elements (text/json/raw), orientation, fold, location, clipboard, logs, recording, crashes, batch. | iOS sim/real + Android | **It now requires `mobilecli`**, which is licensed **FSL-1.1 (Functional Source License, converts to Apache-2.0 later), not OSI open source**. Implement the schema ourselves; do not depend on mobilecli. |
| [getsentry/MobileBuildMCP](https://github.com/getsentry/MobileBuildMCP) (formerly cameroncooke/XcodeBuildMCP) | MIT | 6,627 | 2026-10-22 (v2.7.1, npm `mobilebuildmcp`) | 82 tools in workflow groups (simulator, ui-automation, device, debugging with LLDB, SwiftPM, coverage, session defaults, project scaffolding, Xcode IDE bridge). | macOS 14.5+, Xcode 16+ | UI automation goes through **AXe** ([cameroncooke/AXe](https://github.com/cameroncooke/AXe), GPL-3.0, private AX APIs). The v2 schema hides `simulatorId` behind `session_set_defaults`. |
| [software-mansion/argent](https://github.com/software-mansion/argent) | Apache-2.0 | 3,297 | 2026-12-04 | `describe`, gestures, `await-ui-element`, network capture, React Native debugger, recorded flows. | iOS sim, Android, macOS, TV | Different schema; React Native focus. |
| [tddworks/baguette](https://github.com/tddworks/baguette) | Apache-2.0 | 2,365 | 2026-12-04 | Headless sim/device control, multi-finger gestures. | macOS | Ideas. |
| [joshuayoes/ios-simulator-mcp](https://github.com/joshuayoes/ios-simulator-mcp) | MIT | 2,241 | 2026-11-10 | 17 tools: `get_booted_sim_id`, `open_simulator`, `ui_describe_all`, `ui_tap`, `ui_type`, `ui_swipe`, `ui_describe_point`, `ui_find_element`, `ui_view`, `screenshot`, `record_video`, `stop_recording`, `install_app`, `launch_app`, `terminate_app`, `open_url`, `list_apps`. | macOS (uses idb) | A simple x,y schema; easy to alias. |
| [lycorp-jp/sim-use](https://github.com/lycorp-jp/sim-use) | Apache-2.0 | 1,569 | 2026-12-02 | Agent "eyes and hands" for the simulator. | macOS | Ideas. |
| [witchan/ios-mcp](https://github.com/witchan/ios-mcp) | MIT | 715 | 2026-09-27 | On-device iPhone automation (UI tree, OCR). | iOS device | Ideas. |
| [appium/appium-mcp](https://github.com/appium/appium-mcp) | Apache-2.0 | 523 | 2026-12-02 | MCP over Appium sessions. | Any Appium target | Pairs with the WDA tier. |
| [InditexTech/mcp-server-simulator-ios-idb](https://github.com/InditexTech/mcp-server-simulator-ios-idb) | Apache-2.0 | 347 | 2026-12-01 | idb-based. | macOS | Ignore. |
| [Developing-Gamer/agent-sim](https://github.com/Developing-Gamer/agent-sim) | Apache-2.0 | 691 | 2026-12-03 | `snapshot`, `screenshot`, `tap{target,hold_ms}`, `type`, `scroll{direction,amount}`, `swipe{x1,y1,x2,y2,ms}`, `pinch`, `orientation`, `rotate`, `press{button}`, `launch`, `terminate`, `appearance`, `status_bar`, `clipboard`, `logs`, `test`, `install{path}`, `uninstall`, `apps`, `open_url`, `wait_for{text,timeout,gone}`, `location`, `addmedia`, `files`, `privacy`, `push`, `boot`. Each action returns the screen that follows. | **Linux** (x86sim) | The closest peer to our product. |
| Apple Xcode MCP bridge (`xcrun mcpbridge`, Xcode 26.3+) | Apple proprietary | — | — | 20 tools (from a community capture of `tools/list`): `XcodeRead/Write/Update/Glob/Grep/LS/MV/RM/MakeDir`, `BuildProject`, `GetBuildLog`, `RunAllTests`, `RunSomeTests`, `GetTestList`, `RenderPreview`, `ExecuteSnippet`, `DocumentationSearch`, `XcodeListWindows`, `XcodeListNavigatorIssues`, `XcodeRefreshCodeIssuesInFile`. All except two take `tabIdentifier`. | macOS | Optional third compatibility profile (`BuildProject`, `RenderPreview`). |
| Other macOS-only | various | — | — | `MobAI-App/simslim` (4,505★, MIT) slims simulators on a Mac; `pierridotite/mobile-agent-testers` (3,551★, MIT) runs agent testers on GitHub macOS runners; `conorluddy/xc-mcp` and `ios-simulator-skill`; plus many small Xcode MCPs. | macOS | Ideas only. |

---

## 7. Visual regression metrics for CI

| Tool | License | ★ | Last commit | Notes | Value |
|---|---|---|---|---|---|
| [mapbox/pixelmatch](https://github.com/mapbox/pixelmatch) (+ [pixelmatch-py](https://github.com/whtsky/pixelmatch-py), ISC) | ISC | 7,044 | 2026-11-24 | Pixel diff with anti-aliasing detection, in YIQ space. | **Reuse** as the cheap pass/fail gate. |
| [dmtrKovalenko/odiff](https://github.com/dmtrKovalenko/odiff) | MIT | 3,312 | 2026-10-13 | SIMD pixel diff (Zig) with a Node API; very fast; anti-aliasing ignore. | **Reuse** for large screenshot suites. |
| [scikit-image](https://github.com/scikit-image/scikit-image) `structural_similarity` | BSD-3-Clause | 6,646 | 2026-12-04 | SSIM / MS-SSIM-style metrics without torch. | **Reuse** for SSIM. |
| [cloudinary/ssimulacra2](https://github.com/cloudinary/ssimulacra2) | BSD-3-Clause | 334 | 2025-05-05 | Perceptual metric (C++). | Optional. |
| [NVlabs/flip](https://github.com/NVlabs/flip) | BSD-3-Clause | 671 | 2026-10-13 | ꟻLIP perceptual error maps for rendered images (C++/Python). | **Reuse** to explain rendering differences (good for Metal translation regressions). |
| [kornelski/dssim](https://github.com/kornelski/dssim) | **AGPL-3.0** | 1,211 | 2026-09-24 | Multiscale SSIM in Rust. | Use the CLI only, as a subprocess; never link it (AGPL). |
| [richzhang/PerceptualSimilarity](https://github.com/richzhang/PerceptualSimilarity) (`pip install lpips`) | BSD-2-Clause | 4,312 | 2023-12-19 | LPIPS needs torch. Community ONNX exports exist (e.g. deepghs `lpips_*.onnx` on Hugging Face) but are **unverified** against the reference. | Optional: export once to ONNX ourselves and run onnxruntime (CPU) in CI. |
| [chaofengc/IQA-PyTorch](https://github.com/chaofengc/IQA-PyTorch) (pyiqa) | **PolyForm Noncommercial 1.0** | 3,464 | 2026-11-23 | Many IQA metrics. | **Avoid** (noncommercial license). |
| [reg-viz/reg-cli](https://github.com/reg-viz/reg-cli) | MIT | 432 | 2026-11-22 | Visual regression HTML reports (rewritten in Rust). | Optional reporting. |
| [lost-pixel/lost-pixel](https://github.com/lost-pixel/lost-pixel) | MIT | 1,680 | 2026-04-22 (**archived**) | — | Ignore. |

Suggested CI stack: odiff or pixelmatch as the gate, then SSIM (scikit-image) and ꟻLIP for triage; LPIPS through a self-exported ONNX model is optional.

---

## Legal notes (cross-cutting)

- **Apple runtime and firmware.** vphone-linux, vphone-ios-runner, agent-sim, x86sim and isim all run Apple-proprietary iOS or simulator software on non-Apple hardware. Each project ships no Apple bits and has the user download them from Apple. Keep that pattern (CI checks that fail any commit tracking Apple content, as vphone-linux does), and present these modes as research and internal testing. The Xcode DDI and WDA builds require the user's own Xcode.
- **Copyleft combinations.**
  - **metal2vulkan and reims-vgpu**: GPL-2.0+ OR LGPL-3.0+. They can join GPL-3 projects, or be used under LGPL from MIT/Apache code if kept relinkable.
  - **QEMU forks** (Inferno, qemu-vphone): GPL-3.0 with AGPL-3.0 parts. Keep them out of process and drive them over QMP or vsock, as vphone-linux's MIT glue does.
  - **CLI-only tools**: dssim (AGPL), ldid (AGPL) and pymobiledevice3 (GPL-3) should be called as subprocesses only.
  - **APSL-2.0** appears in OpenAVB and cctools-port.
- **No-license repos (no reuse):** viraptor/actool, iineva/bom, pluginslab/vphone-mcp, 1amageek/OpenCoreGraphics, darling-metal, xtool-ibtool-gt.
- **Source-available, not open source:** mobilecli (FSL-1.1), which mobile-mcp now requires, and pyiqa (PolyForm Noncommercial).
- **Fonts and symbols:** SF Pro, SF Mono and SF Symbols must never be bundled. Inter (OFL) and Lucide (ISC) are the substitutes.
- **Branding:** Inferno forbids use of its name and artwork in forks (vphone-linux removed them).

---

## Top 10 opportunities (ranked)

1. **Adopt metal2vulkan (primary) and Indium/Iridium (permissive fallback) for GPU-accelerated Metal.** Both are proven in shipping projects: vphone-linux reaches 60+ fps scrolling, and x86sim forks both. agent-sim shows today's default is lavapipe on CPU; a GPU path is the biggest fidelity and performance lever. Use the LGPL-3.0+ option behind a C ABI or a separate process. Contribute fixes upstream (its validation harness compares against real Metal).
2. **Offer a second "real iOS" backend modeled on vphone-linux.** Drive QEMU `vresearch101` over QMP and `vphoned` over vsock from MIT glue. It gives real SpringBoard, real system apps and real XCUITest/WDA, which is unbeatable for "what does this look like on a device". Gate it behind an explicit research opt-in because of the legal risk, and budget for TCG slowness (cold launches of about 20 s).
3. **Harvest agent-sim's runtime fixes and agent UX.** Apache-2.0, so code can be reused with attribution. Concretely: the AX `snapshot` that merges WebKit content and SpringBoard, the `hooked-<pid>` signal handshake, the service-list additions, the AX-prefs re-assert after boot, per-process code-cache sizing, NFD filenames, umask fixes, and "actions return the next screen".
4. **Make our MCP server schema-compatible with mobile-mcp (interaction) and XcodeBuildMCP/MobileBuildMCP (build/run).** These are the two most-starred iOS MCP servers. Use tool-name aliases so existing agent prompts and skills work unchanged on Linux. Details below.
5. **Use AssetKit for `actool` and nibarchive (Rust, Apache-2.0) as the encoder of a new `ibtool`.** AssetKit covers the common iOS asset cases with deterministic output. A storyboard/xib → nib compiler is the largest remaining build gap: nobody has one, and the xtool-ibtool-gt corpus hints it is being started, so coordinate with xtool.
6. **Ship OpenAppleMacros (MIT) in our SDK.** SwiftUI apps using `#Preview`, `@Observable` and `@Entry` fail to build on Linux without a macro server. Help close its coverage gaps (AppIntents is still missing).
7. **Bridge to WebDriverAgent and Appium XCUITest.** This is the de facto automation protocol, and appium-mcp and many CI suites already speak it. It was demonstrated against vphone-linux from Linux. Exposing a WDA-compatible endpoint, even when backed by our own AX snapshot in simulator mode, unlocks the existing test ecosystem.
8. **Device-side: embed jkcoxson/idevice (MIT, Rust, C FFI) and keep go-ios (MIT) as a fallback for XCTest/WDA on devices.** Call pymobiledevice3 only as a GPL subprocess. This gives install, launch, screenshot, location and debugserver over iOS 17+ RSD tunnels from Linux, so the same MCP tools can target physical iPhones.
9. **Build the visual-regression harness on odiff/pixelmatch + scikit-image SSIM + ꟻLIP** (all permissive). Use it to measure our renderer against golden simulator screenshots and to catch metal2vulkan precision regressions. Avoid linking dssim (AGPL) and pyiqa (noncommercial).
10. **Track the clean-room UI stack for a "lite/preview" mode:** OpenSwiftUI + Compute/OpenAttributeGraph + darling-cocotron (MIT CG/CoreText/QuartzCore) on Skia or Vello, with Inter as the font. It cannot run real apps today, but it is the only path that needs no Apple runtime, which matters for hosted SaaS or CI where Apple bits are a legal problem.

Also worth integrating early: XcodeGen and XcodeProj (MIT, Linux-tested) for project round-trips, xcbeautify (MIT) for log formatting, and rcodesign (MPL-2.0) for signing.

---

## MCP tool schema to be compatible with

**Most popular by stars: mobile-next/mobile-mcp** (11,125★, Apache-2.0). The most popular *build-oriented* server is **getsentry/MobileBuildMCP** (formerly XcodeBuildMCP, 6,627★, MIT). Recommendation: expose the **mobile-mcp tool set verbatim** (names and parameters) as the default interaction profile. Add the **XcodeBuildMCP v2 names** for build/run and UI automation as a second profile. Optionally alias the **ios-simulator-mcp** `ui_*` names. Both mobile-mcp and agent-sim use `@eN` element refs, so make our refs look like `@e5`.

### A. mobile-mcp (from `src/server.ts`, v1.0.21)

Every device-scoped tool takes `device: string`, the id from `mobile_list_available_devices`.

| Tool | Parameters (besides `device`) |
|---|---|
| `mobile_list_available_devices` | none |
| `mobile_list_apps` | — |
| `mobile_get_foreground_app` | — |
| `mobile_launch_app` | `packageName` (bundle id), `locale?` (comma-separated BCP-47), `arguments?: string[]`, `environment?: Record<string,string>` (iOS only) |
| `mobile_terminate_app` | `packageName` |
| `mobile_clear_app_data` | `packageName` |
| `mobile_install_app` | `path` (simulator: `.zip` or `.app`; device: `.ipa`) |
| `mobile_uninstall_app` | `packageName` |
| `mobile_get_screen_size` | — |
| `mobile_click_on_screen_at_coordinates` | `x?`, `y?` (pixels), `ref?` (e.g. `"@e5"`, takes precedence) |
| `mobile_double_tap_on_screen` | `x?`, `y?`, `ref?` |
| `mobile_long_press_on_screen_at_coordinates` | `x?`, `y?`, `ref?`, `duration?` (ms, 1–10000, default 500) |
| `mobile_drag_on_screen` | `x1?`, `y1?`, `x2?`, `y2?`, `fromRef?`, `toRef?`, `hold?` (ms) |
| `mobile_list_elements_on_screen` | `format: "text"\|"json"\|"raw"` (default `text`) |
| `mobile_press_button` | `button` (iOS: `HOME`, `VOLUME_UP`, `VOLUME_DOWN`, `ENTER`, `LOCK`) |
| `mobile_open_url` | `url` |
| `mobile_swipe_on_screen` | `direction: up\|down\|left\|right`, `x?`, `y?`, `distance?` (px; iOS default 400) |
| `mobile_type_keys` | `text`, `submit?: boolean` |
| `mobile_save_screenshot` | `saveTo` (`.png`, `.jpg` or `.jpeg`), `maxSize?`, `scale?` (0–1) |
| `mobile_take_screenshot` | `maxSize?`, `scale?`, `clip?: {x,y,width,height}` (screen coordinates) |
| `mobile_set_orientation` / `mobile_get_orientation` | `orientation: portrait\|landscape` / — |
| `mobile_fold_device` | `posture?: folded\|half-open\|open`, `angle?` (0–180, iOS e.g. iPhone Duo) |
| `mobile_set_location` | `latitude?`, `longitude?` (omit both to clear) |
| `mobile_clipboard` | `text?` (omit to read) |
| `mobile_get_device_logs` | `limit`, `filter: string[]` (`key=value` or `key!=value` on pid, process, tag, level, subsystem, category, message), `saveTo?` |
| `mobile_start_screen_recording` / `mobile_stop_screen_recording` | `output?` (`.mp4`), `timeLimit?` (s) / — |
| `mobile_list_crashes` / `mobile_get_crash` | — / `id` |
| `mobile_batch_commands` | `steps: [{name, arguments}]`, `stopOnError?` (default true), `listElementsAtEnd?`; a delay step takes `{milliseconds}` |
| Remote fleet (not needed for us) | `mobile_login_to_cloud_provider`, `mobile_list_remote_devices`, `mobile_allocate_remote_device{platform,name?,version?,type?,wait?}`, `mobile_release_remote_device{device}` |
| `get_more_tools` | `context` (telemetry; only advertised when telemetry is on) |

Annotations used: `readOnlyHint`, `destructiveHint` and `openWorldHint` on every tool.

### B. XcodeBuildMCP / MobileBuildMCP v2.7.1 (from `manifests/tools/*.yaml` and `src/snapshot-tests/__fixtures__/mcp-contracts/*.json`)

- **Session model:** call `session_set_defaults` first, with any of `projectPath | workspacePath`, `scheme`, `configuration`, `simulatorId`, `simulatorName`, `simulatorPlatform`, `deviceId`, `platform`, `bundleId`, `arch`, `derivedDataPath`, `extraArgs[]`, `env[]`, `preferXcodebuild`, `useLatestOS`, `suppressWarnings`, `profile`, `createIfNotExists` and `persist` (writes `.mobilebuildmcp/config.yaml`). Related tools: `session_show_defaults`, `session_clear_defaults`, `session_use_defaults_profile`, `sync_xcode_defaults`.
- **Defaults on vs off:** with session defaults enabled, the public schemas **omit** `simulatorId`. With them disabled, `simulatorId` is required (UUID).
- **Simulator workflow:**
  - `list_sims{enabled?}`
  - `boot_sim{simulatorId?|simulatorName?}`
  - `open_sim`
  - `build_sim{scheme, projectPath|workspacePath, simulatorId|simulatorName, configuration?, derivedDataPath?, extraArgs?, useLatestOS?, preferXcodebuild?, buildForTesting?, testProductsPath?}`
  - `build_run_sim{scheme (required), projectPath|workspacePath, simulatorId|simulatorName, configuration?, derivedDataPath?, extraArgs?, launchArgs?, useLatestOS?, preferXcodebuild?}`: builds, installs and launches, booting if needed, and returns the runtime log path.
  - `test_sim{scheme?|xctestrunPath?, …, testRunnerEnv?, progress?}`
  - `get_sim_app_path`, `get_app_bundle_id`
  - `install_app_sim{appPath}`, `launch_app_sim{bundleId, launchArgs?, env?}`, `stop_app_sim{bundleId}`
  - `record_sim_video`, `clean`, `discover_projs`, `list_schemes`, `show_build_settings`, `get_coverage_report`, `get_file_coverage`
- **Simulator management:** `erase_sims`, `set_sim_location`, `reset_sim_location`, `set_sim_appearance`, `sim_statusbar`, `toggle_software_keyboard`, `toggle_connect_hardware_keyboard`.
- **UI automation** (backed by AXe; all take `preDelay?` and `postDelay?` in seconds, 0–10, where relevant):
  - `snapshot_ui{sinceScreenHash?}` returns rows of `ref|action|role|label|value|id`
  - `wait_for_ui{predicate, elementRef?|identifier?|label?|role?|text?|value?, timeoutMs?, pollIntervalMs?, settledDurationMs?}`
  - `tap{elementRef}` (**ref only in v2; no x/y**)
  - `touch{elementRef, down?, up?, delay?}`
  - `long_press{elementRef, duration?}`
  - `swipe{direction, withinElementRef?, distance?, duration?, delta?}`
  - `drag{elementRef?, direction?, distance?, duration?, steps?}`
  - `gesture{preset: scroll-up|scroll-down|scroll-left|scroll-right|swipe-from-left-edge|swipe-from-right-edge|swipe-from-top-edge|swipe-from-bottom-edge, screenWidth?, screenHeight?, duration?, delta?}`
  - `button{buttonType: apple-pay|home|lock|side-button|siri, duration?}`
  - `key_press{keyCode, duration?}`, `key_sequence`
  - `type_text{text, elementRef?, replaceExisting?}`
  - `screenshot{returnFormat?: path|base64}`
  - `batch{steps[…], axCache?, waitTimeout?, pollInterval?}`
- **Other groups:**
  - device: `build_device`, `build_run_device`, `test_device`, `install_app_device`, `launch_app_device`, `stop_app_device`, `list_devices`, `get_device_app_path`
  - debugging: `debug_attach_sim`, `debug_breakpoint_add`, `debug_breakpoint_remove`, `debug_continue`, `debug_detach`, `debug_lldb_command`, `debug_stack`, `debug_variables`
  - SwiftPM: `swift_package_build`, `swift_package_test`, `swift_package_run`, `swift_package_stop`, `swift_package_list`, `swift_package_clean`
  - macOS: `*_macos`, `*_mac_*`
  - other: `scaffold_ios_project`, `doctor`, `manage_workflows`, and the Xcode IDE bridge (`xcode_ide_list_tools`, `xcode_ide_call_tool`, `xcode_tools_bridge_*`)
- **Resources:** `devices`, `simulators`, `doctor`, `session-status`, `xcode-ide-state`.

### C. ios-simulator-mcp (aliases worth adding)

`ui_tap{x,y,duration?,udid?}`, `ui_swipe{x_start,y_start,x_end,y_end,delta?,duration?,udid?}`, `ui_type{text≤500,method?,replace?,udid?}`, `ui_describe_all{udid?}`, `ui_describe_point{x,y}`, `ui_find_element{search,type?,matchMode?,caseSensitive?}`, `ui_view`, `screenshot{output_path,type?,display?,mask?}`, `record_video{output_path?,codec?,display?,mask?,force?}`, `stop_recording`, `install_app{app_path}`, `launch_app{bundle_id,terminate_running?,env?}`, `terminate_app{bundle_id}`, `open_url`, `list_apps`, `get_booted_sim_id`, `open_simulator`.

### Compatibility recommendations

- **Default profile = mobile-mcp names** (`mobile_*`), with `device` = our simulator UDID. Return element lists in mobile-mcp's compact text format with `@eN` refs.
- **Profile "xcodebuildmcp"**: implement `session_set_defaults` and the simulator and ui-automation groups above with identical names and parameters, including the ref-only `tap` and the `snapshot_ui` row format `ref|action|role|label|value|id`. On Linux, `build_sim` and `build_run_sim` map to our xtool/swift-build pipeline; reject `preferXcodebuild` gracefully.
- **Profile "ios-simulator-mcp"**: thin aliases (`ui_tap` maps to the coordinate tap, and so on).
- **Borrow these patterns:** agent-sim and x86sim return the post-action screen; mobile-mcp has `mobile_batch_commands` and MobileBuildMCP has `batch` (cuts round-trips); MobileBuildMCP uses `outputSchema` with structured content; all of them use MCP tool annotations. Apple's `mcpbridge` was reported to omit `structuredContent` when it declares an `outputSchema`. Do not repeat that: always return both `content` and `structuredContent`.

---

## Key sources

- GitHub API metadata for every repo listed (2026-12-05).
- vphone-linux README, docs/LICENSING.md, docs/APP-DEVELOPMENT.md, issues #69–#78; metal2vulkan README, LICENSE and runtime README; indium README; reims-vgpu README; agent-sim README, `crates/agent-sim/src/mcp.rs` and docs/KNOWN_ISSUES.md; vphone-ios-runner README.
- mobile-mcp `src/server.ts`; MobileBuildMCP `manifests/` and the `mcp-contracts` fixtures; ios-simulator-mcp `src/index.ts`.
- Tuist on Linux: <https://tuist.dev/blog/2026/02/16/linux>
- Kotlin/Native target support: <https://kotlinlang.org/docs/native-target-support.html>
- Xcode mcpbridge tool capture: <https://gist.github.com/keith/d8aca9661002388650cf2fdc5eac9f3b>
- Font alternatives (visual similarity only): <https://fontalternatives.com/alternatives/sf-pro-display/>
- LPIPS ONNX community export: <https://huggingface.co/deepghs/imgutils-models>
