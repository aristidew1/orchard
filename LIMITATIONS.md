# Limitations

What orchard cannot do, why, and what would change that. "Legal" means a licence term, cited from the texts read on
2026-12-05 ([docs/audit/swift-toolchain-legal.md](docs/audit/swift-toolchain-legal.md) §4); this is not legal advice.

## Legal

| Limitation | Why | Consequence | Way forward |
|---|---|---|---|
| No Apple SDK, Xcode or simulator runtime in what orchard publishes | *Xcode and Apple SDKs Agreement* (EA2002, 06/08/2026): use only on Apple-branded computers running macOS (preamble, §2.2.A); no separate use of the SDKs and no running on non-Apple hardware (§2.5, §2.7); not enabling others to (§2.7) | The default simulator is isim's clean-room SDK and frameworks, not Apple's; binaries built by Xcode cannot run on it (isim's own `libswiftSwiftUI.dylib`, ObjC runtime, …). CI, releases and published numbers use isim only | Fidelity is measured against Xcode on Apple hardware |
| The x86sim backend (Apple's own runtime on Linux) is opt-in and personal | Running Apple's simulator runtime on non-Apple hardware is outside the agreement above. The owner of this setup accepts it for personal, experimental use | `--backend x86sim` is never the default; orchard never commits, uploads or redistributes Apple's files; the user downloads Apple's runtime and Xcode.xip themselves | See [ARCHITECTURE.md](ARCHITECTURE.md#backends) |
| No device builds (`iphoneos`/arm64), archives, IPA or App Store upload from Linux | needs Apple's SDK (above); App Store Connect requires builds made with current Xcode and SDK | `ios build -sdk iphoneos`, `ios archive`, `ios export` exit with status 2 and explain why | Build, sign and upload the same project with Xcode on a macOS CI runner ([docs/DEVICE.md](docs/DEVICE.md)); an opt-in external-SDK backend, at the user's own responsibility, is on the roadmap (M8) |
| No SF Pro / SF Symbols | Apple's font licence allows them only for Apple platforms' mock-ups and apps | isim now uses SF's *line metrics* (numbers, measured) on open fonts, so heights match iOS; glyph *widths* still differ (Adwaita Sans is narrower: "Hello, World!" 93.10 pt vs 97.19), and symbols are stand-ins | The residual is measured and reported, not hidden |
| Reference measurements on GitHub's macOS runners | Apple hardware running macOS: meets the hardware condition. GitHub's own licensing basis (minute-level VMs, while the macOS licence's §3 speaks of 24-hour leases) is not public | Low residual risk to this project | A self-owned Mac or a 24-hour-leased cloud Mac is the cleanest option |
| No disassembly of Apple binaries, no copying of Apple header or doc text | EA2002 §2.7; copyright | Clean-room work uses public documentation and black-box observation of our own apps only | — |

## Technical (today)

| Limitation | Detail | Roadmap |
|---|---|---|
| CPU rendering (isim) | isim draws with cairo/pango and runs Metal on the CPU (MSL translated to C++). WSL2 has no NVIDIA Vulkan driver; x86sim renders on the GPU through Mesa's Dozen (Vulkan on Direct3D 12) built with orchard's patches, or on lavapipe | M5 |
| No open MSL front end | metal2vulkan and Indium translate *compiled* Metal (AIR); only Apple's compiler produces AIR from `.metal` source | M5 |
| x86_64 simulator binaries only (isim) | isim builds and runs x86_64 iOS-simulator Mach-O; arm64-only XCFrameworks (common for binary SDKs) cannot run. x86sim is the reverse: arm64 Apple-SDK builds only | — |
| Swift pinned to 6.2.4 | isim's SDK modules are built with it; other Swift versions are refused | follows isim |
| LLDB: Objective-C expressions | `ios debug` works (breakpoints on Swift/C/ObjC lines, `bt`, `frame variable`, Swift `expr`/`po`); `po` of an ObjC object and ObjC message sends in expressions do not (LLDB's AppleObjC runtime plugin does not understand isim's runtime); Release builds carry no DWARF | M6 |
| Hot reload | `ios dev` rebuilds and relaunches; no in-process code injection | M6 |
| Inter-process XPC | isim has no real XPC between processes, which weakens extensions and widgets that rely on it | — |
| SwiftUI API shapes still differing | e.g. `ToolbarContent` (Apple: `associatedtype Body`), `CustomizableToolbarContent`, `TableColumnContent._makeContent`: they block the TCA examples | M2 |
| No Apple reference for iOS 27 | GitHub's `macos-26` image has Xcode 26.0–26.6 and iOS 26.2–26.5 runtimes, no Xcode 27. x86sim's iOS 27.2 results are unreferenced; orchard's iOS 26.5 port is what is compared with Apple | when GitHub adds Xcode 27 |
| x86sim needs the user's Xcode.xip | installing an app needs Apple's `CoreSimulatorBridge`, input needs `SimulatorHID`, and Linux builds need the iOS SDK: all from Xcode.xip (a free Apple ID; the user downloads it) | — |
| x86sim speed | translated arm64 code: first boots take minutes, launches seconds (iOS 26.5 runs without pre-translated images yet); the GPU does not shorten launches | M5 |
| CLDR data versions | formatters use the host's ICU (78.3, CLDR 48 on this host); iOS 18 has Apple's ICU 74 with Apple's own data edits: 17 formatter probes differ on data alone (e.g. `de_CH` grouping `'` vs `’`) | an ICU 74 host matches more |
| Flutter iOS builds | the `flutter` tool refuses to build for iOS on non-macOS hosts | M7 |
| SwiftUI performance | the full SwiftUI graph re-renders on invalidation (1.5–3 s per screen change on a large app, measured in the personal fork); animations are disabled in benchmarks | M5 |

## What the benchmark does not cover yet

- iPad and landscape runs (the workflow has the `device` input; no iPad reference has been run yet), Dynamic Type
  sizes other than the default in screenshots, right-to-left layouts.
- Accessibility parity beyond the tree used for automation.
- Energy, thermal, and GPU timings.
