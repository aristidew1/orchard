# Limitations

What orchard cannot do, why, and what would change that. "Legal" means a licence term, cited from the texts read on
2026-12-05 ([docs/audit/swift-toolchain-legal.md](docs/audit/swift-toolchain-legal.md) §4); this is not legal advice.

## Legal

| Limitation | Why | Consequence | Way forward |
|---|---|---|---|
| No Apple SDK, Xcode or simulator runtime on Linux | *Xcode and Apple SDKs Agreement* (EA2002, 06/08/2026): use only on Apple-branded computers running macOS (preamble, §2.2.A); no separate use of the SDKs and no running on non-Apple hardware (§2.5, §2.7); not enabling others to (§2.7) | The simulator is isim's clean-room SDK and frameworks, not Apple's; binaries built by Xcode cannot run on it (isim's own `libswiftSwiftUI.dylib`, ObjC runtime, …) | Fidelity is measured against Xcode on Apple hardware |
| No device builds (`iphoneos`/arm64), archives, IPA or App Store upload from Linux | needs Apple's SDK (above); App Store Connect requires builds made with current Xcode and SDK | `ios build -sdk iphoneos`, `ios archive`, `ios export` exit with status 2 and explain why | Build, sign and upload the same project with Xcode on a macOS CI runner ([docs/DEVICE.md](docs/DEVICE.md)); an opt-in external-SDK backend, at the user's own responsibility, is on the roadmap (M8) |
| No SF Pro / SF Symbols | Apple's font licence allows them only for Apple platforms' mock-ups and apps | Text metrics and symbol glyphs differ from iOS; rendering parity has a floor here | Metric-closest open fonts; the residual is measured and reported, not hidden |
| Reference measurements on GitHub's macOS runners | Apple hardware running macOS: meets the hardware condition. GitHub's own licensing basis (minute-level VMs, while the macOS licence's §3 speaks of 24-hour leases) is not public | Low residual risk to this project | A self-owned Mac or a 24-hour-leased cloud Mac is the cleanest option |
| No disassembly of Apple binaries, no copying of Apple header or doc text | EA2002 §2.7; copyright | Clean-room work uses public documentation and black-box observation of our own apps only | — |

## Technical (today)

| Limitation | Detail | Roadmap |
|---|---|---|
| No parity score yet | The reference workflow exists but has not been run: it needs the repository on GitHub (a decision for the owner) | M1 |
| CPU rendering only | isim draws with cairo/pango and runs Metal on the CPU (MSL translated to C++). On this WSL2 host there is no Vulkan driver at all (no NVIDIA Vulkan ICD in WSL; Kali's Mesa has no dzn) | M5 |
| No open MSL front end | metal2vulkan and Indium translate *compiled* Metal (AIR); only Apple's compiler produces AIR from `.metal` source | M5 |
| x86_64 simulator binaries only | isim builds and runs x86_64 iOS-simulator Mach-O; arm64-only XCFrameworks (common for binary SDKs) cannot run | — |
| Swift pinned to 6.2.4 | isim's SDK modules are built with it; other Swift versions are refused. The current release is 6.4.3 | follows isim |
| LLDB | not working on this host (Swift 6.2.4's lldb needs libpython3.12; Kali has 3.14); isim processes need loader support in LLDB | M6 |
| Hot reload | `ios dev` rebuilds and relaunches; no in-process code injection | M6 |
| Inter-process XPC | isim has no real XPC between processes, which weakens extensions and widgets that rely on it | — |
| isim upstream activity | no upstream commits since 0.36.0 (2026-11-10); orchard's patches live on a branch until they can be proposed | — |
| Flutter iOS builds | the `flutter` tool refuses to build for iOS on non-macOS hosts | M7 |
| SwiftUI performance | the full SwiftUI graph re-renders on invalidation (1.5–3 s per screen change on a large app, measured in the personal fork); animations are disabled in benchmarks | M5 |
| Status bar time | not fixable on isim yet (only the Lock Screen clock); masked in the content score | M4 |

## What the benchmark does not cover yet

- Real-world open-source apps (kind `build`) — M1.
- iPad, landscape, Dynamic Type sizes other than the default, right-to-left layouts.
- Accessibility parity beyond the tree used for automation.
- Energy, thermal, and GPU timings.
