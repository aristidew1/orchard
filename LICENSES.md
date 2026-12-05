# Licences

orchard is licensed under the **Apache License 2.0** ([LICENSE](LICENSE)). The benchmark corpus apps in
`bench/corpus` are part of orchard and under the same licence.

## Components orchard uses

| Component | Licence | How orchard uses it |
|---|---|---|
| [isim](https://github.com/kolabs-dev/isim) | Apache-2.0 (includes swift-foundation Predicate sources, Apache-2.0 with Runtime Library Exception) | simulator backend: release tarball downloaded by `scripts/install.sh` (SHA-256 verified), or built from source with orchard's patches |
| Swift 6.2.4 toolchain (swift.org) | Apache-2.0 with Runtime Library Exception | installed by `isim toolchain install` (GPG-verified tarball or swiftly) |
| LLVM / clang / lld 21+ | Apache-2.0 with LLVM Exception | system packages (apt.llvm.org) |
| XcodeGen | MIT | regenerating corpus projects (generated projects are committed) |
| Python: numpy, Pillow, scikit-image, pytest | BSD-3-Clause, MIT-CMU (HPND), BSD-3-Clause, MIT | benchmark harness |
| LPIPS (optional) + PyTorch | BSD-2-Clause, BSD-3-Clause | perceptual metric when installed |
| ffmpeg (optional) | LGPL-2.1+ / GPL depending on build | `ios record` calls it as a program |

## Projects evaluated but not used as code (see docs/audit)

| Project | Licence | Note |
|---|---|---|
| xtool (xtool-org) | MIT (XPIF: Apache-2.0) | reusable later: xcodeproj→PIF conversion, provisioning; its SDK extraction is not used |
| x86sim, x86sim/xtool fork | GPL-3.0-or-later / MIT | x86sim runs Apple's simulator runtime off Apple hardware: not used. Ideas only, no code |
| xcross | AGPL-3.0 | not reused (licence and approach) |
| Darling | GPL-3.0 (+ APSL-2.0 parts) | design reference only |
| swift-build | Apache-2.0 | planned build engine (ROADMAP M6) |
| metal2vulkan | GPL-2.0+ OR LGPL-3.0+ | candidate for Metal on GPU, out of process, LGPL option |
| Indium (darlinghq) | 0BSD | permissive alternative for Metal |
| apple-codesign (rcodesign) | MPL-2.0 | candidate for opt-in device signing |
| idevice / go-ios / pymobiledevice3 | MIT / MIT / GPL-3.0 | device access; GPL tools only as separate programs |
| mobile-mcp / XcodeBuildMCP | Apache-2.0 / MIT | tool names and parameters followed for compatibility; no code copied |

Licence compatibility rules the project follows: GPL/AGPL code is only ever run as a separate program, never linked
or copied. APSL-2.0 sources (Apple open source: objc4, dyld, cctools) may be studied and used under APSL's terms, with
notices kept.

## Apple software and agreements

orchard does not include, download or automate the download of any Apple SDK, Xcode, simulator runtime, Developer
Disk Image or font. Key terms, read on 2026-12-05:

- *Xcode and Apple SDKs Agreement* (EA2002, 06/08/2026): use only on Apple-branded computers running macOS; Apple
  SDKs (defined to include header files, libraries and simulators) may not be used separately, run on non-Apple
  hardware, redistributed, or reverse engineered, and others may not be enabled to do so (preamble, §1, §2.2.A, §2.5,
  §2.7).
- *macOS Software License Agreement* (EA2005, 07/11/2026): virtualization only on Apple hardware running macOS
  (§2B(iii)); leasing for developer services in 24-hour periods (§3).

What this means in practice is in [LIMITATIONS.md](LIMITATIONS.md). The reference benchmark runs Xcode on Apple
hardware (GitHub macOS runners), on orchard's own corpus apps. Its artifacts contain measurements and screenshots of
those apps only.

Trademarks: Apple, iOS, iPhone, iPad, Xcode, Swift, SwiftUI, UIKit, Metal and App Store are trademarks of Apple Inc.
orchard is not affiliated with or endorsed by Apple.
