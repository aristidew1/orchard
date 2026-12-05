# Swift/LLVM toolchain and legal audit for an iOS build and simulation toolchain on Linux

*Audit date: 2026-12-05. Author: Swift Toolchain Engineer (agent). Host: Windows 11 + WSL2 `kali-linux` (Kali 2026.2, x86-64, 20 cores), Swift 6.2.4 at `/opt/swift-6.2.4`, upstream LLVM 22 at `/usr/lib/llvm-22`. All work was done in `/root/audit/` (WSL).*

**This is not legal advice.** The legal section is an engineer's reading of public license texts. It flags risks and uncertainty, and points to questions a lawyer must answer before the project ships.

## Legend

| Tag | Meaning |
|---|---|
| **VERIFIED** | I ran it here, or read it in source or a license text at the revision or date given. |
| **CLAIMED** | Stated in docs, a README, release notes, a PR description or a third-party source. I did not reproduce it. |
| **UNKNOWN** | Not established. |

---

## 0. Summary

1. **swift-build builds and runs on Linux, and its `swbuild` CLI works there.** VERIFIED: `swift build --product swbuild` at `c4849565` (2026-12-04) built in 86 s. `swbuild` then built a SwiftPM-generated PIF to a working Linux binary.
2. **swift-build cannot read `.xcodeproj` on its own.** VERIFIED in source: for `.xcodeproj` and `.xcworkspace` it runs `/usr/bin/xcrun xcodebuild -dumpPIF`, which is Apple's proprietary `xcodebuild`. On Linux this fails, which I reproduced. swift-build only consumes **PIF** (Project Interchange Format) JSON. A pbxproj/xcproj-to-PIF converter has to come from somewhere else.
3. **swift-build can plan and run iOS Simulator builds on Linux if it is given a platform/SDK directory.** VERIFIED:
   - It found a synthetic `iPhoneSimulator.platform` (plists I wrote myself) through `XCODE_EXTRA_PLATFORM_FOLDERS`.
   - It planned `Debug-iphonesimulator` builds.
   - It ran `swiftc -target x86_64-apple-ios18.0-simulator`, which failed because the Linux toolchain has no Darwin Swift stdlib.
   - It built a C executable into an iOS-Simulator Mach-O (`LC_BUILD_VERSION platform iossimulator`) using upstream LLVM 22 clang and `ld64.lld`.

   Apple's own doc says Apple platforms need Xcode on a macOS host. That is the supported configuration, not a technical limit.
4. **All 130 `.xcspec` files are open source (Apache-2.0) in swift-build.** That includes the specs for `actool`, `ibtool`, `momc`, `mapc`, `xcstringstool`, `intentbuilderc`, `coremlc`, `metal`, `realitytool` and `codesign`, and covers how build settings map to tool flags. The **tools themselves are proprietary** and ship only in Xcode. Their paths can be overridden (`ASSETCATALOG_EXEC`, `IBC_EXEC`, `CODESIGN`, `CC`, `LD`, `ALTERNATE_LINKER`, or `PATH` lookup), so replacements can be plugged in.
5. **Swift 6.4.3 is current** (released 2026-11-20; 6.4.0 on 2026-09-15; a `release/6.5.x` branch exists). In Swift 6.4, Swift Build is the default SwiftPM build system. Official Swift SDKs cover Static Linux, WebAssembly and Android. **There is no official Darwin/iOS Swift SDK** (VERIFIED on the swift.org install page).
6. **The Swift toolchain's own `ld64.lld` refuses to link for Darwin platforms.** VERIFIED by experiment and by swiftlang/llvm-project PR #8119. Upstream LLVM `ld64.lld` works (VERIFIED). Linux toolchains ship no iOS Swift stdlib, only Embedded Swift modules (VERIFIED).
7. **Two open-source projects already do much of what we need.**
   - **Apple open-sourced `apple/xcode-project-format`** (Apache-2.0, 2026-09-15). It models Xcode 27.2's new JSON `project.xcproj` format.
   - **xtool 2.0-beta** (MIT, 16k stars, 2026-11) builds Xcode projects on Linux through swift-build. It has its own `XcodePIFConversion` module, a 6-commit swift-build fork, `tuist/XcodeProj` and the Apple format library. It takes Apple SDKs from a **user-supplied Xcode.xip**, which is the legally problematic part.
8. **Legal.**
   - The Xcode and Apple SDKs Agreement (EA2002, 06/08/2026) says Apple Software, explicitly including SDK **header files, libraries and simulators**, may run only on Apple-branded hardware running macOS. It forbids running it elsewhere, or helping others to do so. It also forbids reverse engineering, except where law or open-source terms allow it.
   - Using Apple SDK headers or `.tbd` files on Linux, extracting the SDK from Xcode.xip on Linux, and running Simulator runtime binaries on Linux all fall **outside** the license.
   - A clean-room reimplementation that uses **no** Apple Software (the isim model) is the defensible route.
   - GitHub-hosted macOS runners run on Apple hardware. Using them as a reference oracle is common practice; the exact licensing basis is UNKNOWN.

**Recommendation in one line:** adopt **swift-build now** as the planning and execution engine, driven through PIF. Use our own (or xtool-derived) xcodeproj/xcproj-to-PIF converter, a clean-room synthetic platform and SDK, upstream LLVM tools, and open replacements for Apple's resource compilers. Never ship or automate Apple SDKs. Details are in §6.

---

## 1. swiftlang/swift-build

### 1.1 Facts

| Item | Status | Evidence |
|---|---|---|
| License | VERIFIED Apache-2.0 with Runtime Library Exception | repo `LICENSE.txt`, file headers |
| Revision audited | VERIFIED `c4849565d03b`, 2026-12-04 ("Merge pull request #2024") | `git log -1` |
| Products | VERIFIED `swbuild` (exe), `SWBBuildServiceBundle` (exe), libraries `SwiftBuild`, `SWBProtocol`, `SWBUtil`, `SWBProjectModel`, `SWBBuildService` | `Package.swift` |
| Platform plugins compiled on every host | VERIFIED: Android, **Apple**, GenericUnix, QNX, Universal, WebAssembly, Windows are all statically linked into the service (`USE_STATIC_PLUGIN_INITIALIZATION`) | `Package.swift` `pluginTargetNames`; `Sources/SWBBuildService/BuildServiceEntryPoint.swift` ~L141 |
| Upstream CI | VERIFIED: Linux (amazonlinux2023, bookworm, noble, jammy, rhel-ubi9; x86_64 and aarch64; nightly-main and nightly-6.4.x), Windows, Static Linux SDK, Android SDK, macOS | `.github/workflows/pull_request.yml` |
| Official platform statement | CLAIMED, in repo docs: `SWBApplePlatform` "Requires an Xcode or Command Line Tools installation on a macOS host to provide the actual SDKs." | `SwiftBuild.docc/Architecture/platform-support.md` |
| README status line | CLAIMED, out of date: it still says Swift Build is opt-in in 6.2/6.3 and default only in nightlies. The Swift 6.4 release notes say it is now the default. | `README.md` L11; swift.org 6.4 post |
| Used by Xcode | CLAIMED ("used by SwiftPM, Xcode, and Swift Playground") | `README.md` L4 |

### 1.2 Does it build and run on Linux? Yes (VERIFIED)

The exact commands are in Appendix A. Results:

- **SwiftPM in the Swift 6.2.4 Linux tarball needs `libxml2.so.2`.** Kali 2026.2 ships only `libxml2.so.16`. I extracted Debian trixie's `libxml2 2.9.14` `.deb` into `/root/audit/libxml2-deb` and pointed `LD_LIBRARY_PATH` at it, without an apt install. *This is a Swift 6.2.4 packaging issue on rolling distros, not a swift-build issue.*
- `swift build --product swbuild -j 20` succeeded: 1604 steps in 84.8 s (wall 1m26s), producing a 171 MB debug `swbuild`.
- `swbuild showToolchains` lists `org.swift.swift-6.2.4`. `showPlatforms` lists android, freebsd, linux, none, openbsd, qnx, staticlinux and webassembly; there is no Apple platform without a platform dir. `showSDKs` lists `linux` and `none`.
- **Building through the CLI works.** I generated a PIF with SwiftPM (`swift build --build-system swiftbuild` writes `.build/manifest.pif`, 7 objects). Then `swbuild build --allTargets --configuration Debug --derivedDataPath … hello.pif` ended in `{"kind":"buildCompleted","result":"ok"}`, and the binary prints "Hello, world!".
- **Minor bug:** binaries built with SwiftPM 6.2.4 `--build-system swiftbuild` on Linux have **no RUNPATH** for the Swift runtime, so they need `LD_LIBRARY_PATH`; the native build system sets `RUNPATH /opt/swift-6.2.4/usr/lib/swift/linux:$ORIGIN`. Linker flags passed at compile time (`-dead_strip`, which is Darwin-style, and `-rdynamic`) also produce "Argument unused during compilation" warnings. VERIFIED on 6.2.4; not rechecked on 6.4.

### 1.3 Can it build Xcode projects on Linux? Not by itself (VERIFIED)

- `Sources/SWBBuildService/Messages.swift` L248–268 maps container extensions as follows:
  - `xcodeproj` goes to `dumpPIF(isProject: true)`.
  - `xcworkspace` and `""` go to `dumpPIF(isProject: false)`.
  - `json` and `pif` are read directly.
- `dumpPIF` runs `/usr/bin/xcrun xcodebuild -dumpPIF <tmp>.json -project|-workspace <path>` (L253).
- Reproduced on Linux: `swbuild build --allTargets /root/audit/fake/Fake.xcodeproj` fails with *Executable "/usr/bin/xcrun" is not found or cannot be executed*.
- swift-build has **no pbxproj parser**. `grep -rl pbxproj Sources/` returns nothing; the project model is built only from PIF (`SWBCore/ProjectModel/Project.swift` reads `PIFKey_path`).
- `SwiftBuildServiceSession.loadWorkspace(containerPath:)` documents support for `.xcworkspace`, `.xcodeproj`, Package.swift directories and JSON PIF. On Linux only the last one works, because the others shell out to Xcode.

So any xcodeproj support on Linux needs a **pbxproj/xcproj → PIF converter**. Open-source starting points:

| Component | License | Notes |
|---|---|---|
| `xtool-org/xtool` `Sources/XcodePIFConversion` (16 files) and `Sources/XcodeProjects` | MIT (repo) | Converts `.xcodeproj` (via tuist/XcodeProj) and the JSON `.xcproj` (via apple/xcode-project-format) into PIF, including schemes, packages and synchronized folders. Branch `pre/2.x`, PR #449, open, 2.0.0-beta.2 released 2026-11-25. VERIFIED that the files exist; quality NOT evaluated. |
| `xtool-org/xtool` `Sources/XPIF` | Apache-2.0 + RLE (adapted from swift-build and SwiftPM) | Codable PIF model that round-trips unknown fields. VERIFIED via its README. |
| `apple/xcode-project-format` | Apache-2.0 + RLE | Created 2026-09-15, 563 stars. Models Xcode's **JSON `project.xcproj`**, the default format from Xcode 27.2 according to Apple docs and press (CLAIMED). Builds on non-Darwin (CLAIMED in its README). It has no PIF conversion; it is a schema model only (VERIFIED from the file list). |
| `tuist/XcodeProj` | MIT | Classic `project.pbxproj` read/write. Linux build and test jobs in CI (VERIFIED, `xcodeproj.yml` `build-linux` and `test-linux`). v9.17.8 (2026-11-04). |

### 1.4 Can it target iOS / iOS Simulator from a Linux host given an SDK directory?

**Discovery code paths (VERIFIED in source):**

- `Core.DeveloperPath` has two forms, `.xcode(path)` and `.swiftToolchain(path, xcodeDeveloperPath: Path?)` (`SWBCore/Core.swift` L177–190). On Linux the service is created with `.swiftToolchain(...)` (`SwiftBuild/SWBBuildService.swift` L226).
- **Platform search** (`Core.initializePlatformRegistry`, `Core.swift` ~L453–477) looks in:
  - `<xcodeDeveloperPath>/Platforms`, if one is set;
  - every entry of **`XCODE_EXTRA_PLATFORM_FOLDERS`**;
  - the `additionalPlatformSearchPaths` user default.
  - `XCODE_ONLY_EXTRA_PLATFORM_FOLDERS=1` disables the default paths.
- A `*.platform/Info.plist` is valid if it has `Type=Platform`, `Name`, `Identifier`, `Description`, `FamilyName` and `FamilyIdentifier`, plus optional `FamilyPlatforms`, `DefaultProperties` and `version.plist` (`SWBCore/PlatformRegistry.swift` L441–583).
- **SDK search** looks in `<platform>/Developer/SDKs/*.sdk/SDKSettings.plist`. It requires `CanonicalName`; `SupportedTargets` defines triples and deployment targets (`SDKRegistry.swift` ~L596–720).
- **Toolchain search** covers the Swift toolchain path, `<xcodeDeveloperPath>/Toolchains`, `/Library/Developer/Toolchains`, `~/Library/Developer/Toolchains` and `EXTERNAL_TOOLCHAINS_DIR` (`Core.swift` L268–305).
- The Apple plugin's fallback developer directory is `xcode-select` on macOS and `nil` elsewhere (`SWBApplePlatform/Plugin.swift` L35–37).
- **Swift SDK (artifact bundle) route:** `SDKRegistry.synthesizedSDK(...)` builds an SDK from a Swift SDK manifest for any triple. PR #1919 (merged 2026-11-05) added `BuildVersionPlatformID` for **Darwin triples**, so Mach-O is no longer treated as ELF. Darwin Swift SDKs are therefore a supported concept upstream (VERIFIED in PR and source).

**Experiments (VERIFIED, synthetic plists only, no Apple content):**

1. With `XCODE_EXTRA_PLATFORM_FOLDERS=/root/audit/fakeplat`, `swbuild showPlatforms` lists `Platform(name: 'iphonesimulator', identifier: 'com.apple.platform.iphonesimulator', …)`, and `showSDKs` lists `SDK(canonicalName: 'iphonesimulator99.0', …)`.
2. **Swift target for iOS Simulator** (hello PIF plus an xcconfig with `SDKROOT=iphonesimulator`, `IPHONEOS_DEPLOYMENT_TARGET=18.0`, passed via `--buildParametersFile` with `overrides.commandLineConfigPath`):
   - With the default integrated driver, planning reached `SwiftDriver Compilation … x86_64/arm64` and failed with *Multiple commands produce '…/Debug-iphonesimulator/…/hello.o'*. SwiftPM's own `--triple x86_64-apple-ios18.0-simulator` path fails the same way.
   - With `SWIFT_USE_INTEGRATED_DRIVER=NO`, swift-build ran `/opt/swift-6.2.4/usr/bin/swiftc … -sdk …/iPhoneSimulator99.0.sdk -target x86_64-apple-ios18.0-simulator`, which failed with *unable to load standard library for target 'x86_64-apple-ios18.0-simulator'*. That is expected: there is no Darwin stdlib (§2.3).
   - The root cause of the integrated-driver duplicate-output error is **UNKNOWN** (synthetic SDK, Swift 6.2.4 SwiftDriver library, or a Linux-host bug). It needs investigation.
3. **C target for iOS Simulator, end to end: success.** Same synthetic platform, plus a **self-written** 9-line `libSystem.tbd` stub, plus `CC=LD=/usr/lib/llvm-22/bin/clang` and `ALTERNATE_LINKER=lld`. The result was `buildCompleted ok`, producing `Products/Debug-iphonesimulator/chello`, a Mach-O with `LC_BUILD_VERSION platform iossimulator minos 18.0` and `LC_LOAD_DYLIB /usr/lib/libSystem.B.dylib`.
   - `ALTERNATE_LINKER=/abs/path/ld64.lld` failed instead. clang then did not pass `-arch` or `-platform_version` (*must specify -platform_version*). Use the name `lld` with LLVM's clang.
4. SwiftPM `--triple …-apple-ios…` on Linux first fails with *could not find CLI tool `libtool`*. Symlinking `llvm-libtool-darwin` as `libtool` gets past that.

**Other platform facts (VERIFIED in specs):**

- `iOSSimulator.xcspec` lists `x86_64` with `DeploymentTargetRange = ("0","27")`, and `VersionRange.contains` is inclusive (`SWBUtil/Version.swift` L222–236). So `ARCHS_STANDARD` for the iOS Simulator **drops x86_64 for deployment targets above 27.0**. The same range applies to macOS x86_64, tvOS/watchOS/xrOS simulators and DriverKit.
- This is a strategic signal for an **x86-64 Linux host**: Apple's own build logic is phasing out Intel simulator slices. Projects with deployment target > 27 will default to arm64-only simulator builds unless `ARCHS` is overridden.

**Remaining macOS-only or Darwin-only code (VERIFIED):**

- **Mach-O parsing on non-Darwin throws** *"Mach-O parsing not supported on this platform"* (`SWBUtil/MachO.swift` ~L912 and ~L1014); load-command structs come from Darwin headers. This affects tasks that inspect Mach-O, such as xcframework processing, stdlib embedding and stub generation. xtool's fork adds "Support MachO parsing outside Darwin".
- `CustomTaskProducer` and a few settings branch on `hostOperatingSystem != .macOS` (`Settings.swift` L2221, L2581). On non-macOS hosts `SDKROOT` defaults to `$(HOST_PLATFORM)`.
- `codesign` defaults to `/usr/bin/codesign` but honours the `CODESIGN` build setting (`SWBCore/SpecImplementations/Tools/CodeSign.swift` L21–27).

### 1.5 Xcode tool specs invoked, and whether the tools are open source

The specs are all in swift-build and Apache-2.0 (VERIFIED: 130 `.xcspec` files). The tools are a different matter:

| Tool (spec) | Override | Tool open source? | Linux alternative (to build or evaluate) |
|---|---|---|---|
| `clang`, `swiftc`/swift-driver, `swift-frontend` | `CC`, `SWIFT_EXEC` | **Yes** (Apache-2.0 + LLVM exception) | Upstream LLVM ≥ 21 for C/ObjC; swift.org toolchain |
| Linker `ld` (ld64/ld-prime) | `LD`, `LDPLUSPLUS`, `ALTERNATE_LINKER` | ld-prime: **no**. ld64 sources: APSL-2.0 (`ld64-957.1`) | **Upstream** `ld64.lld` (VERIFIED working). The Swift fork's lld is disabled for Darwin (§2.3). cctools-port ld64. |
| `libtool` (static libs), `lipo`, `strip`, `dsymutil` | `LIBTOOL`, `LIPO`, `STRIP` | cctools: APSL-2.0. LLVM equivalents: Apache-2.0 | `llvm-libtool-darwin`, `llvm-lipo`, `llvm-strip`, `dsymutil` (LLVM) |
| `tapi` (`installapi`, `extractapi`) | `TAPI_EXEC` | Apple's tapi: **no**. LLVM has TextAPI read/write libraries | `llvm-readtapi` (LLVM ≥ 18; CLAIMED) |
| `actool` (AssetCatalogCompiler.xcspec) | `ASSETCATALOG_EXEC` | **No** (Xcode-only) | Must be written: `.xcassets` to `Assets.car` (BOM/CoreUI format, undocumented) or to loose files |
| `ibtool` (XIB/storyboard compile, link, postprocess) | `IBC_EXEC` | **No** | Must be written: XIB/storyboard XML to `.nib` (keyed archive) |
| `momc` / `mapc` (Core Data) | via `PATH` | **No** | Must be written (`.xcdatamodeld` to `.momd`) |
| `xcstringstool` (String Catalogs) | `PATH` lookup (`XCStringsCompiler.swift` L144) | **No** | Easy: `.xcstrings` JSON to `.strings`/`.stringsdict` |
| `intentbuilderc`, `appintentsmetadataprocessor`, `appintentsnltrainingprocessor`, `coremlc`, `realitytool`, `metal`/`metallib`, `iconutil`, `tiffutil`, `copypng`, `Rez`, `mig`, `iig` | `PATH` / spec | **No** | Stub, skip, or write as needed. xtool has a "Metal toolchain" command (CLAIMED). |
| `plutil` (PLUtilTool) | spec | Swift's `plutil` ships in the Linux toolchain (VERIFIED `/opt/swift-6.2.4/usr/bin/plutil`) | Already available |
| `codesign` | `CODESIGN` | **No** | `rcodesign` (indygreg/apple-platform-rs, MPL-2.0, VERIFIED license), or ad-hoc signing in our simulator |
| `builtin-*` task actions (Info.plist processing, copy, strip-stdlib, …) | n/a | **Yes**, in swift-build | n/a |

Recent upstream work on these specs: PR #2003 (merged 2026-11-19, 6.5.x) "Don't query actool and ibtool versions during planning". It matters because a missing `actool` used to affect planning.

### 1.6 CLI vs SwiftPM

- **`swbuild` exists** and is built from `Sources/swbuild` → `SwiftBuild.main()` (VERIFIED). Its commands are build, createBuildDescription, createSession, describeBuildSettings, show{Platforms,SDKs,Specs,Toolchains}, headermap, prepareForIndex, createXCFramework, and others.
  - `build` accepts `--action`, `--allTargets`, `--target`, `--configuration`, `--derivedDataPath`, `--buildRequestFile` and `--buildParametersFile` (JSON `SWBBuildParameters`, e.g. `overrides.commandLineConfigPath` pointing to an xcconfig).
  - Output is a JSON event stream. It is a developer and debug console, not an `xcodebuild` replacement: there are no schemes, test actions or result bundles.
- **SwiftPM integration:** `swift build --build-system swiftbuild` in 6.2/6.3; the default in 6.4 (CLAIMED in swift.org 6.4 release post). SwiftPM generates the PIF in-process.
- **BSP:** swift-build includes `SWBBuildServer.swift` (Build Server Protocol via `swift-tools-protocols`). sourcekit-lsp supports external BSP servers ("Implementing a BSP server.md" in its contributor docs; VERIFIED file exists). Editor indexing for xcodeproj on Linux is therefore feasible once a PIF exists. xtool ships `.bsp/xtool.json` and a `DevBSPCommand` (VERIFIED file names).
- **Library use:** the cleanest integration is to link `SwiftBuild` (the `SWBBuildService` / `SWBBuildServiceSession` API), send PIF with `sendPIF`, and run build requests. xtool 2.0 does exactly this (CLAIMED in PR #449: "xtool now directly speaks to SwiftBuild").

### 1.7 Upstream PRs and issues (VERIFIED with `gh`, 2026-12-05)

- **No upstream issue or PR about xcodeproj on Linux, Darwin targets from Linux, or `dumpPIF` replacement.** Searches for xcodeproj, pbxproj, dumpPIF, "Linux iOS", MachO and xtool found nothing relevant.
- Relevant merged PRs:
  - #1919 Darwin Swift SDK `BuildVersionPlatformID` (2026-11-05).
  - #2006 per-variant `SwiftAutolinkExtract` on Linux (2026-11-20).
  - #2003 no actool/ibtool version queries during planning.
  - #1947 none-macho platform (closed).
  - #1603 "Bazel-backed Xcode build orchestration" (closed, 2026-08).
- Open: #2030 Android NDK 31 on linux-arm64 host; #1477 quoting LinkFileList for non-Apple linkers.
- Releases are tagged with Swift releases (latest `swift-6.4.3-RELEASE`).
- **xtool's fork** (`xtool-org/swift-build`, `release/6.4.x`) is 6 commits ahead of upstream (VERIFIED via the compare API):
  - "Support MachO parsing outside Darwin"
  - "Fix linker task ordering"
  - "Fix xcframework invalidation"
  - "Add more comprehensive task interception"
  - "Fix generatePreviewInfo writing stray .dia file"
  - "Support alternate linkers for codeless framework stub gen"

  These are exactly the Linux-host gaps; it is worth helping to upstream them.

---

## 2. Swift toolchain (swiftlang/swift)

### 2.1 Versions and Linux status

- **Latest release: Swift 6.4.3** (GitHub release 2026-11-20). Earlier: 6.4.2 (10-30), 6.4.1 (10-15), 6.4.0 (09-15), 6.3.3 (06-30). Release branches `release/6.4.4` and `release/6.5.x` exist. VERIFIED (`gh release list`, branches).
- The swift.org Linux install page offers 6.4.3 via swiftly for x86_64 and aarch64 (VERIFIED). Our WSL has 6.2.4. **Recommendation: move the project to 6.4.x**; swift-build `main` already tests against nightly-6.4.x and main.
- Swift 6.4 highlights (CLAIMED, swift.org blog 2026-09-15): Swift Build default in SwiftPM; Subprocess 1.0; Android SDK on NDK 30; Wasm SDK on the install page; mixed XCTest and Swift Testing assertions (ST-0021).

### 2.2 Swift SDKs and cross-compilation to Darwin

- The `swift sdk` command (install/list/remove/configure) works (VERIFIED on 6.2.4).
- **Official SDKs:** Static Linux, WebAssembly, Android. **There is no official Darwin/iOS Swift SDK** (VERIFIED on the swift.org install page). `swiftlang/swift-sdk-generator` has no Darwin target work: code-search hits are only triple helpers, and no Darwin PRs (VERIFIED).
- **Community Darwin SDKs all need Apple's SDK from Xcode:**
  - xtool `xtool sdk`: unxips a **user-supplied Xcode.xip** and keeps the iPhoneOS, iPhoneSimulator and MacOSX SDKs (VERIFIED in `SDKBuilder.swift`).
  - `kabiroberai/swift-sdk-darwin` (MIT, **archived** 2025-05).
  - `erikbdev/swift-sdk-darwin`.
  - `nab138/crosscode` (MIT).
  - Same legal problem in every case (§4).
- **Static Linux SDK and Embedded Swift are irrelevant** to iOS app builds. Embedded Swift modules for `arm64-apple-ios` exist in the Linux toolchain (`usr/lib/swift/embedded/arm64-apple-ios`, VERIFIED), but Embedded Swift has no full runtime, existentials or Foundation, so it cannot build UIKit/SwiftUI apps.

### 2.3 Gaps in the Linux toolchain for iOS targets

- **No Darwin Swift stdlib in Linux toolchains.** VERIFIED: `usr/lib/swift/` has only `linux`, `embedded`, `host` and similar. swiftc fails with "unable to load standard library".
  - The swift.org **macOS** package preset builds the stdlib for `ios`, `tvos`, `watchos` and `xros` (VERIFIED: `utils/build-presets.ini` `[preset: mixin_osx_package_base]`). So Apache-2.0 iOS stdlib binaries and modules likely exist in swift.org's macOS `.pkg` (CLAIMED/inferred; artifact not downloaded).
  - Building our own Darwin stdlib from source needs Darwin C headers: libc, libSystem, ObjC runtime. They must come from our clean-room SDK or from APSL sources, not from Apple's SDK.
  - isim reports it does exactly this with Swift 6.2.4 (CLAIMED, isim README).
- **The Swift toolchain's `ld64.lld` cannot link Darwin.** VERIFIED: "This version of lld does not support linking for platform iOS Simulator". The cause is swiftlang/llvm-project PR #8119 (merged 2024-02-03), "[lld] Disable ability to link Mach-O for Darwin platforms … in Swift LLVM fork". PR #9698 ("Only no-op ld64.lld on Apple hosts") was closed unmerged 2024-12-06.
  - **Upstream LLVM 22 `ld64.lld` links iOS-Simulator Mach-O on Linux.** VERIFIED: trivial binary, `LC_BUILD_VERSION platform iossimulator`, `tool lld`.
- **swift-driver:** `swiftc → swift-driver` (Swift-based) is the default. The C++ `swiftc-legacy-driver` / `swift-legacy-driver` are still shipped in 6.2.4 (VERIFIED in `usr/bin`). swift-build embeds SwiftDriver as a library (`LibSwiftDriver`) and plans the driver's jobs itself unless `SWIFT_USE_INTEGRATED_DRIVER=NO`. The Linux toolchain also ships `sourcekit-lsp`, `swift-format`, `docc`, `lldb` and `plutil`.

### 2.4 Concurrency runtime for iOS targets: implications for simulation

- On real iOS, `libswiftCore` and `libswift_Concurrency` live **in the OS** (`/usr/lib/swift`) above OS minimums declared by the SDK. swift-build reads them from `SDKSettings.plist` `SupportedTargets` keys **`SwiftOSRuntimeMinimumDeploymentTarget`** and **`SwiftConcurrencyMinimumDeploymentTarget`** (VERIFIED, `SDKRegistry.swift` L460–461).
- Below those minimums, it adds the rpath `<toolchain>/usr/lib/swift-5.5/<platform>` and embeds back-deploy libs (`--back-deploy-swift-concurrency`, `--back-deploy-swift-span`) (VERIFIED: `LinkerTools.swift` ~L385–392, `SwiftStdLibTool.swift`, `EmbedSwiftStdLibTaskAction.swift`). The real OS minimums are commonly cited as iOS 12.2 and iOS 15 (CLAIMED).
- **Implications for our simulator:**
  1. The simulated OS must provide a **Darwin-ABI** `libswiftCore.dylib` and `libswift_Concurrency.dylib` (plus `_StringProcessing`, `_RegexParser`, `Observation`, `Synchronization`, …) built from the open swiftlang sources, at the version our SDK claims. Apple's simulator-runtime copies must not be used (§4).
  2. Because our SDKSettings controls those keys, we can **choose** between OS-provided runtime (realistic) and per-app embedding (simpler bring-up) without changing swift-build.
  3. The concurrency runtime's executor sits on libdispatch on Darwin. `swift-corelibs-libdispatch` (Apache-2.0) builds for Linux; making it serve Mach-O processes in a simulator is our work.
  4. Swift 6 features gated by `@available(iOS 18/26, *)` need our runtime to implement the matching entry points, and our simulated OS to report a matching version.

---

## 3. Open-source Apple components and licenses

| Component | License (VERIFIED via `gh` / license file) | Activity | Usable on Linux? |
|---|---|---|---|
| swift-foundation | Apache-2.0 | active (pushed 2026-12-05) | **Yes**: the Swift-native Foundation core on all platforms (CLAIMED that it backs Foundation in Swift 6) |
| swift-corelibs-foundation | Apache-2.0 | active | **Yes**: Linux Foundation, including a CoreFoundation copy under Apache-2.0 |
| swift-corelibs-libdispatch | Apache-2.0 | active | **Yes**; includes a BlocksRuntime |
| swift-corelibs-xctest | Apache-2.0 | active | **Yes**. A reimplementation, not Apple's XCTest.framework ABI (CLAIMED) |
| swift-testing | Apache-2.0 | active | **Yes** |
| swift-driver, swift-llbuild, swift-package-manager, sourcekit-lsp, swift-format, swift-tools-protocols | Apache-2.0 | active | **Yes** |
| apple/xcode-project-format | Apache-2.0 + RLE | new (2026-09) | **Yes** (CLAIMED) |
| objc4 (`objc4-951.7`) | **APSL-2.0** (`APPLE_LICENSE`) | tagged 2026-04 | Not directly: Mach-O, dyld and Darwin-kernel dependencies. Darling ported older versions (Darling is GPL-3.0). Alternative: GNUstep libobjc2 (MIT), but its Apple ABI on Mach-O is not drop-in (UNKNOWN). |
| dyld (`dyld-1378`) | **APSL-2.0** | tagged 2026-06 | Partly. Its Mach-O parsing and closure code is a reference for a Linux-side Mach-O loader; the runtime is Darwin-kernel specific. |
| libclosure (`libclosure-96`) | **UNCLEAR**: no license file; headers carry an unexpanded `@APPLE_LLVM_LICENSE_HEADER@` placeholder | 2025-05 | Prefer the BlocksRuntime in compiler-rt or libdispatch (both permissive) |
| CF (`CF-1153.18`, the classic "CF-lite") | **APSL-2.0** | last push 2021; tag from the OS X 10.11 era | Obsolete. Use the Apache-2.0 CoreFoundation in swift-corelibs-foundation instead. |
| cctools (`cctools-1035.1.102`), ld64 (`ld64-957.1`) | **APSL-2.0** | tagged 2026-04 | Yes, via `tpoechtrager/cctools-port` (APSL files; GitHub detects no license). LLVM tools are preferable. |
| xnu (headers), Libsystem, Libc | **APSL-2.0** (`APPLE_LICENSE`) | 2025–2026 | Header reference for a clean SDK libc layer (APSL obligations apply) |
| libdispatch (Apple's) | Apache-2.0 | 2026-04 | yes |

**APSL-2.0 compatibility** (CLAIMED from the FSF license list plus my reading of APSL):

- The FSF lists APSL 2.0 as a free software license but **incompatible with the GNU GPL**: APSL-2.0 code cannot be combined into GPL-licensed works.
- It is OSI-approved and works like a file-level weak copyleft. Modified APSL files that are "Externally Deployed" (including deployed over a network) must be released as source under APSL. Unmodified or separate files can sit next to MIT/Apache-2.0 code in a larger work.
- **Apache-2.0** is compatible with GPLv3 but not GPLv2 (FSF).
- **Practical rule for us:** keep APSL-derived code in separate, clearly marked files or modules that we publish in source form. Never mix it into GPL components. Prefer Apache-2.0/MIT sources (swiftlang, LLVM) wherever one exists.

---

## 4. Legal

*Not legal advice. Texts were read on 2026-12-05. Agreements change, so a lawyer should confirm the current versions.*

### 4.1 Xcode and Apple SDKs Agreement

Source: https://www.apple.com/legal/sla/docs/xcode.pdf. Footer: **EA2002, 06/08/2026**. VERIFIED by text extraction.

- **(a) Apple-branded computers only.** The preamble says use of Apple Software is "AUTHORIZED ONLY FOR EXECUTION ON AN APPLE-BRANDED PRODUCT RUNNING MACOS".
  - §2.2.A grants installation only on Apple-branded computers you own or control.
  - §2.7 forbids installing, using or running the Apple Software on any non-Apple-branded computer, **and forbids enabling others to do so**.
  - §2.5 expressly prohibits using the Apple SDKs separately (copies only of the entire package) and attempting to run any part of the Apple Software on non-Apple-branded hardware.
  - Even an Apple Mac running Linux (Asahi) is outside the grant, because the preamble requires macOS.
- **(b) Reverse engineering.** §2.7 forbids copying beyond what is permitted, plus: "decompile, reverse engineer, disassemble, attempt to derive the source code of". It also forbids modifying, decrypting and creating derivative works.
  - The carve-outs are: where applicable law prohibits the restriction, and where the open-source component or sample-code licenses permit it.
  - §2.7 further bars renting, hosting, uploading or redistributing the Apple Software.
- **(c) SDK headers.** The §1 definition of "Apple SDKs" names "header files, APIs, libraries, simulators, and software" as part of the Apple-proprietary SDKs. The "macOS SDK" definition is equivalent.
  - §2.2.A(iii) limits use of the non-macOS Apple SDKs to developing **Applications** for the targeted Apple products.
  - A Linux build tool or simulator is not such an Application.
  - "Xcode Developer Tools" also expressly includes simulators.

### 4.2 macOS license: virtualization, leasing and CI

Source: https://www.apple.com/legal/sla/docs/macOSGoldenGate.pdf (also served as `macOS27.pdf`). Footer: **EA2005, 07/11/2026**. Checked against the macOS Tahoe 26 text. VERIFIED.

- **§2B(iii)** allows "up to two (2) additional copies or instances of the Apple Software" in VMs on each Apple-branded computer you own or control that already runs macOS.
  - Permitted purposes: software development, testing during development, macOS Server, and personal non-commercial use.
  - Service bureau, time-sharing and similar uses are excluded except under §3.
  - Running iOS, iPadOS, watchOS or tvOS in VMs on a Mac is excluded.
- **§2J** forbids running the Apple Software on any non-Apple-branded computer, or enabling others to.
- **§3 Leasing for "Permitted Developer Services"** (CI, building, automated testing): the lease must be **at least 24 consecutive hours**, with sole and exclusive use by the lessee. Lessees must agree to the macOS license and the Xcode terms. Lessors must notify Apple in advance.

### 4.3 Are GitHub Actions or cloud macOS runners a compliant reference?

- **VERIFIED (GitHub docs):** macOS runners are "hosted in GitHub's own macOS cloud" on Apple silicon M1 (arm64: `macos-15`, `macos-26`, `xcode-27`, `macos-latest`) and Intel (`macos-15-intel`, `macos-26-intel`). Each job is a fresh VM. The docs do not mention Apple licensing.
- **CLAIMED / UNKNOWN:** GitHub hands out per-job VMs for minutes, not 24-hour exclusive leases. AWS and Scaleway explicitly enforce 24-hour minimums and cite Apple's license as the reason. GitHub's basis is not public: possibly a written arrangement with Apple (the macOS license allows "otherwise provided in writing"), or GitHub acting as the licensee running jobs on its own hardware. The hardware is Apple-branded and Xcode runs under macOS, so the core "Apple hardware only" condition is met.
- **My assessment:** using GitHub-hosted runners, a 24-hour-leased cloud Mac (AWS EC2 Mac, Scaleway, MacStadium) or our own Macs to run Xcode, `xcodebuild` and the iOS Simulator **as a reference oracle** is consistent with the hardware condition. It is also consistent with "test and develop" when the inputs are our own sample projects.
  - The residual uncertainty is GitHub's own compliance (low risk to us) and what we *do* with the observations (§4.4).
  - A self-owned or 24-hour-leased Mac is the cleanest option.

### 4.4 What this means for the project

| Activity | Assessment |
|---|---|
| **Using Apple SDK headers or `.tbd` stubs on Linux** (compiling against them, generating from them, bundling them) | **Outside the license.** Headers and libraries are "Apple SDKs" (§1); use is limited to Apple-branded computers (§2.2.A, §2.5, §2.7) and to developing Applications (§2.2.A(iii)). Redistributing them is forbidden (§2.7). Copyright in header text applies independently of the contract. |
| **Extracting the SDK from Xcode.xip on Linux** (what xtool's `xtool sdk` and the community Darwin SDKs do) | Downloading Xcode means accepting the agreement. Unpacking and using any part of it on non-Apple hardware breaches §2.5 and §2.7 for that user. A project that automates it arguably "enables others" (§2.7), which binds contributors who accepted the agreement. Apple has taken no public action against xtool (16k stars) or the earlier SDK projects (UNKNOWN enforcement posture). |
| **Running iOS Simulator runtime binaries on Linux** (Apple's simulator frameworks, dyld_sim, the Simulator `.app`) | **Clearly outside the license.** Simulators are named in both the SDK and Developer Tools definitions; execution off Apple hardware is forbidden; loader shims written for the purpose would "enable others". Also high technical and legal risk under copyright (copying into RAM is a reproduction). |
| **Clean-room reimplementation** (self-authored headers, frameworks, SwiftUI/UIKit, runtime, as isim states it does: "No Apple SDK or binaries … self-authored SDK") | **The defensible route**, with conditions: (1) implementers do not consult Apple SDK headers or binaries; (2) the spec comes from public documentation and black-box observation on licensed Apple hardware; (3) no header or doc text is copied (API names and signatures are interface facts, but long verbatim doc comments are not); (4) provenance is recorded per file. Precedents to discuss with counsel: *Google v. Oracle* (US 2021, reimplementing API declarations held fair use); *Sony v. Connectix* (9th Cir. 2000, emulator reverse engineering as fair use); *SAS Institute v. WPL* (CJEU C-406/10, 2012: functionality and data formats are not protected, and observe/study/test rights cannot be waived by contract); EU Directive 2009/24/EC Arts 5(3), 6 and 8 (interoperability decompilation; contract terms to the contrary are void); 17 U.S.C. §1201(f). In the **US**, contractual reverse-engineering bans are generally enforceable against people who accepted them (*Bowers v. Baystate*, *Davidson v. Jung*). Team members who accepted the Xcode agreement should not disassemble Apple binaries for this project, wherever they live. |
| **Observing Xcode's behavior on Apple hardware** (build logs, command lines, product layouts of our own sample projects; differential testing) | Probably within "test and develop", and it is not decompiling. Keep it black-box: no disassembly, no copying of Apple tool output assets (e.g. `Assets.car`/`.nib` produced from Apple's own templates) into our repo as fixtures without review. GitHub CI artifacts must never contain Apple files. Moderate uncertainty. |
| **Trademarks and App Store** | Do not imply affiliation. Do not forge `DTXcode`, `DTSDKName` or `BuildMachineOSBuild` metadata. App Store upload requires current Xcode/SDK builds (CLAIMED by Apple's upload requirements; isim's DISTRIBUTION doc says the same). Ship through Xcode on macOS CI. |

---

## 5. Other swiftlang and related projects

- **sourcekit-lsp** (Apache-2.0): supports SwiftPM, `compile_commands.json` and external **BSP** servers (VERIFIED in docs). Combined with swift-build's `SWBBuildServer`, this gives xcodeproj indexing on Linux once we produce PIF. Indexing iOS code still needs our SDK's modules.
- **swift-format**: Apache-2.0, ships in the Linux toolchain (VERIFIED in `usr/bin`), platform-independent.
- **LLDB:** the Swift 6.2.4 `lldb` would not start in this WSL (missing `libpython3.12.so.1.0`; Kali ships a newer Python), so it is **not tested**.
  - CLAIMED: LLDB's `ObjectFileMachO` plugin is built on all hosts, so Linux LLDB can inspect Mach-O files.
  - Debugging iOS **devices** needs Apple's `debugserver` from the DeveloperDiskImage, which is proprietary.
  - For our simulator, an x86-64 Mach-O process run by our own loader would need LLDB support for that loader (a custom gdb-remote stub or a DynamicLoader plugin). UNKNOWN effort.
- **apple/xcode-project-format** (Apache-2.0): new and highly relevant for Xcode 27.2+ projects (JSON `.xcproj`). External contributions are limited to fixes; schema extensions need prior discussion (VERIFIED, CONTRIBUTING.md).
- **tuist/XcodeProj** (MIT): classic pbxproj with Linux CI (VERIFIED).
- **xtool** (MIT; XPIF Apache-2.0): the closest existing implementation of "swift-build + xcodeproj on Linux".
  - CLAIMED, v2 beta: on Linux it does not yet support asset catalogs, App Intents or storyboards.
  - It uses `rcodesign`, `unxip` (LGPL-3.0) and Apple's SDK from Xcode.xip.
  - Reusable pieces: XcodePIFConversion, XPIF, fork patches. Avoid: SDK extraction.
- **isim** (`kolabs-dev/isim`, Apache-2.0; the reference clean-room project). CLAIMED, README:
  - builds Xcode projects on Linux with its own builder;
  - x86_64 simulator Mach-O and a self-authored SDK, UIKit and SwiftUI;
  - needs LLVM ≥ 21 lld, not the Swift toolchain's;
  - pinned to Swift 6.2.4.

  Its builder is a candidate to be replaced by swift-build plus a PIF converter.

---

## 6. Recommendation

### 6.1 Should swift-build be our build engine for xcodeproj on Linux?

**Yes, adopt it now as the engine, but not as a turnkey xcodeproj builder.** Reasons:

- It is Xcode's own build logic, open source and permissively licensed. The open xcspecs give the exact setting-to-flag mapping, and that is where most of the fidelity comes from.
- It builds and runs on Linux; upstream CI covers 5 distros on x86_64 and aarch64.
- It discovers synthetic Apple platforms and SDKs and has produced iOS-Simulator Mach-O here.
- Xcode itself uses it, so behavior tracks Xcode releases.

**How:** link the `SwiftBuild` library in our CLI (as xtool does) and feed it PIF. Pin to a swift-build `release/6.4.x` (later 6.5.x) branch, plus a small patch queue that we work to upstream. Do not shell out to `swbuild`; it is a debug console. Do not rely on SwiftPM's CLI for xcodeproj.

### 6.2 What's missing, in priority order

1. **xcodeproj/xcworkspace/xcproj → PIF converter, plus schemes and xcconfigs.** Either evaluate and reuse xtool's `XcodePIFConversion` + `XPIF` (MIT/Apache; check licensing, provenance and AI-assistance level), or build our own on tuist/XcodeProj + apple/xcode-project-format. Validate by diffing against `xcodebuild -dumpPIF` output on a licensed Mac (CI) for our test corpus.
2. **Synthetic Apple platform and SDK layout:** `iPhoneSimulator.platform` and `iPhoneOS.platform` with our own Info.plist, SDKSettings.plist and version metadata, without claiming Apple build numbers. Wire it via `XCODE_EXTRA_PLATFORM_FOLDERS` or `xcodeDeveloperPath`, or package it as a **Darwin Swift SDK artifact bundle** (upstream-supported since PR #1919). Set `SwiftOSRuntimeMinimumDeploymentTarget` and `SwiftConcurrencyMinimumDeploymentTarget` deliberately (§2.4).
3. **Darwin Swift stdlib, runtime and overlays for iOS-simulator x86_64, and later arm64:** build from swiftlang sources against our clean SDK, or evaluate the Apache-2.0 iOS stdlib in swift.org's macOS toolchain package (license review needed).
4. **Upstream swift-build patches for Linux hosts:** Mach-O parsing outside Darwin; linker/stub fixes (see xtool's six commits); root-cause the integrated-driver "Multiple commands produce *.o" error for Darwin targets on a Linux host; RUNPATH on Linux.
5. **Toolchain wiring:** upstream LLVM ≥ 21 clang and `ld64.lld` (`ALTERNATE_LINKER=lld`), `llvm-libtool-darwin`, `llvm-lipo`, `dsymutil`, `llvm-readtapi`. Never use the Swift toolchain's lld for Darwin.
6. **Open replacements for proprietary tools,** plugged in through `ASSETCATALOG_EXEC`, `IBC_EXEC`, `CODESIGN` and `PATH`:
   - `xcstringstool` (easy)
   - `actool` (hard: `Assets.car`)
   - `ibtool` (hard: NIB archives)
   - `momc`, `mapc`
   - ad-hoc `codesign` (rcodesign or our own)
   - Stubs or diagnostics for `intentbuilderc`, `appintentsmetadataprocessor`, `coremlc`, `realitytool` and `metal`.
7. **Architecture planning:** specs drop x86_64 from `ARCHS_STANDARD` for iOS-Simulator deployment targets **above 27.0**. On an x86-64 Linux host we must force `ARCHS=x86_64`, or plan for arm64 simulation, for iOS 27.x-and-later projects.
8. **Test, run and indexing layer:** schemes, test plans and `.xcresult` (the swift-build CLI has none); BSP via `SWBBuildServer` for sourcekit-lsp.

**Timeline:** reach SwiftPM and simple xcodeproj (Swift/ObjC sources, xcconfigs, script phases, packages) on our synthetic SDK **now**; resources (asset catalogs, storyboards, Core Data) **later**, gated by our own tool implementations.

### 6.3 Legal boundaries for the project

**May do by default:**

- Ship and use open-source components: swift.org toolchains, upstream LLVM, swift-build (including its Apache-2.0 xcspecs), llbuild, swift-driver, Foundation, libdispatch, swift-testing, corelibs-xctest, sourcekit-lsp, tuist/XcodeProj, apple/xcode-project-format. Use APSL-2.0 sources in separate files we publish, and never inside GPL components.
- Ship our **self-authored clean-room SDK** (headers, `.tbd` stubs, frameworks, runtime) and synthetic platform metadata, with provenance records and no Apple text copied.
- Read and write users' `.xcodeproj` / `.xcproj` files.
- Run Xcode, the Simulator and `xcodebuild` **only on Apple hardware under macOS** (our Macs, 24-hour-leased cloud Macs, or GitHub-hosted macOS runners) as a black-box reference for differential testing of our own sample projects. Keep the resulting Apple-generated artifacts out of the repo unless reviewed.

**Opt-in, user responsibility, off by default, with an explicit notice:**

- A **generic, SDK-agnostic "external platform/SDK path" hook** (it exists in swift-build anyway). Show a notice that Apple's SDKs are licensed only for Apple-branded hardware running macOS. Do not mention or document Xcode.xip extraction as a workflow.
- A **remote-Mac backend**: build or run on the user's own Mac or leased Mac over SSH, with the user's Xcode.
- Device signing and provisioning with the user's Apple Developer account (rcodesign); this is subject to Apple's Developer Program terms.

**Must not do:**

- Distribute, bundle, cache, mirror or bake into Docker or CI images any Apple SDK, header, `.tbd`, Swift overlay `.swiftinterface` from Apple's SDK, Xcode tool, simulator runtime or Apple framework binary.
- Build, ship or document tooling whose purpose is extracting Xcode.xip or Apple SDKs on non-Apple hardware, as xtool does. This risks the §2.7 "enable others" clause for contributors.
- Execute Apple simulator runtimes or Apple frameworks on Linux, or ship loaders or shims designed to do so.
- Decompile or disassemble Apple binaries, or copy Apple header or doc text, as input to our clean-room code.
- Forge Apple build metadata, imply Apple endorsement, or upload Linux-built binaries to App Store Connect.

Before release, a lawyer should confirm three things: (1) whether contributors who accepted the Xcode agreement may work on the simulator; (2) whether the jurisdiction has EU-style interoperability rights; (3) whether the generic external-SDK hook is acceptable.

---

## Appendix A: Reproduction (WSL `kali-linux`, `/root/audit`)

```bash
# Toolchain env (libxml2.so.2 workaround for SwiftPM 6.2.4 on Kali)
mkdir -p /root/audit/libxml2-deb && cd /root/audit/libxml2-deb
curl -sSLO "https://deb.debian.org/debian/pool/main/libx/libxml2/libxml2_2.12.7+dfsg+really2.9.14-2.1+deb13u3_amd64.deb"
dpkg-deb -x libxml2_*.deb root
cat > /root/audit/env.sh <<'EOF'
export LD_LIBRARY_PATH=/root/audit/libxml2-deb/root/usr/lib/x86_64-linux-gnu
export PATH=/opt/swift-6.2.4/usr/bin:$PATH
EOF
source /root/audit/env.sh

# 1. Build swift-build (HEAD c4849565, 2026-12-04)
git clone --depth 50 https://github.com/swiftlang/swift-build.git /root/audit/swift-build
cd /root/audit/swift-build && swift build --product swbuild -j 20     # 84.8 s, EXIT=0
SB=/root/audit/swift-build/.build/debug/swbuild
$SB showToolchains; $SB showPlatforms; $SB showSDKs

# 2. SwiftPM package -> PIF -> swbuild (Linux)
mkdir /root/audit/hello && cd /root/audit/hello && swift package init --type executable --name hello
swift build --build-system swiftbuild         # OK; binary needs LD_LIBRARY_PATH (no RUNPATH)
cp .build/manifest.pif /root/audit/hello.pif
$SB build --allTargets --configuration Debug --derivedDataPath /root/audit/hello-dd /root/audit/hello.pif   # buildCompleted ok

# 3. .xcodeproj -> fails (needs /usr/bin/xcrun xcodebuild -dumpPIF)
mkdir -p /root/audit/fake/Fake.xcodeproj && echo '// !$*UTF8*$!' > /root/audit/fake/Fake.xcodeproj/project.pbxproj
$SB build --allTargets /root/audit/fake/Fake.xcodeproj

# 4. Synthetic iOS Simulator platform (self-written plists): /root/audit/scripts/mkplat.sh
export XCODE_EXTRA_PLATFORM_FOLDERS=/root/audit/fakeplat
$SB showPlatforms | grep iphone; $SB showSDKs
# Swift target: /root/audit/scripts/ios2.xcconfig (SWIFT_USE_INTEGRATED_DRIVER=NO) -> "unable to load standard library"
$SB build --target hello-product --configuration Debug --derivedDataPath /root/audit/hello-ios2-dd \
    --buildParametersFile /root/audit/scripts/ios2-params.json /root/audit/hello.pif
# C target end-to-end: /root/audit/scripts/ctest.sh (CC/LD=llvm-22 clang, ALTERNATE_LINKER=lld, self-written libSystem.tbd)
#   -> buildCompleted ok; Products/Debug-iphonesimulator/chello: LC_BUILD_VERSION platform iossimulator

# 5. Linkers
/usr/lib/llvm-22/bin/clang -target arm64-apple-ios18.0-simulator -fuse-ld=lld \
   --ld-path=/usr/lib/llvm-22/bin/ld64.lld -nostdlib -Wl,-e,_main t.o -o t.out   # OK (upstream lld)
clang (Swift 6.2.4) ... -fuse-ld=lld  # "This version of lld does not support linking for platform iOS Simulator"

# 6. License texts (pypdf in /root/audit/venv): /root/audit/legal/{xcode-sla.txt, macos27.pdf.txt, macos26.pdf.txt}
```

Artifacts: `/root/audit/swbuild-build.log`, `/root/audit/hello-ios.log`, `/root/audit/hello-ios2.log`, `/root/audit/chello-ios.log`, `/root/audit/scripts/`.

## Appendix B: Key source references (swift-build @ c4849565)

- `Sources/SWBBuildService/Messages.swift` L248–268: xcodeproj/xcworkspace → `xcrun xcodebuild -dumpPIF`
- `Sources/SWBCore/Core.swift` L177–190 (`DeveloperPath`), L268–305 (toolchain paths), L453–477 (platform search, `XCODE_EXTRA_PLATFORM_FOLDERS`)
- `Sources/SWBCore/PlatformRegistry.swift` L441–600 (platform Info.plist schema, SDK search path)
- `Sources/SWBCore/SDKRegistry.swift` L460–461 (Swift-in-OS keys), ~L1156–1230 (`synthesizedSDK`, Darwin `BuildVersionPlatformID`)
- `Sources/SWBApplePlatform/Plugin.swift` L35–37 (fallback developer dir only on macOS)
- `Sources/SWBApplePlatform/AssetCatalogCompiler.swift` L505–506 (`ASSETCATALOG_EXEC` default `actool`); `InterfaceBuilderShared.swift` L170–171 (`IBC_EXEC` default `ibtool`); `XCStringsCompiler.swift` L144
- `Sources/SWBCore/SpecImplementations/Tools/CodeSign.swift` L21–27 (`CODESIGN`, default `/usr/bin/codesign`)
- `Sources/SWBApplePlatform/Specs/iOSSimulator.xcspec` L28–34 (x86_64 `DeploymentTargetRange ("0","27")`)
- `Sources/SWBUtil/MachO.swift` ~L912, ~L1014 ("Mach-O parsing not supported on this platform")
- `SwiftBuild.docc/Architecture/platform-support.md` (official platform statement)

## Sources

- swift-build: https://github.com/swiftlang/swift-build (PRs #1919, #2003, #2006, #1603, #1947)
- Swift releases: https://github.com/swiftlang/swift/releases; https://www.swift.org/blog/swift-6.4-released/; https://www.swift.org/install/linux/
- swift.org macOS package preset: https://github.com/swiftlang/swift/blob/main/utils/build-presets.ini
- Swift lld restriction: https://github.com/swiftlang/llvm-project/pull/8119, https://github.com/swiftlang/llvm-project/pull/9698
- swift-sdk-generator: https://github.com/swiftlang/swift-sdk-generator
- xtool: https://github.com/xtool-org/xtool, https://github.com/xtool-org/xtool/pull/449, https://github.com/xtool-org/swift-build
- apple/xcode-project-format: https://github.com/apple/xcode-project-format; Apple doc: https://developer.apple.com/documentation/xcode/updating-your-xcode-project-configuration-file-format
- tuist/XcodeProj: https://github.com/tuist/XcodeProj
- isim: https://github.com/kolabs-dev/isim
- Community Darwin SDKs: https://github.com/kabiroberai/swift-sdk-darwin, https://github.com/erikbdev/swift-sdk-darwin, https://github.com/nab138/crosscode, https://forums.swift.org/t/introducing-an-sdk-for-building-ios-macos-apps-on-linux-experimental/66233
- sourcekit-lsp BSP docs: https://github.com/swiftlang/sourcekit-lsp/tree/main/Contributor%20Documentation
- Apple OSS: https://github.com/apple-oss-distributions (objc4, dyld, libclosure, CF, cctools, ld64, xnu)
- rcodesign: https://github.com/indygreg/apple-platform-rs
- FSF license list (APSL 2.0, Apache 2.0): https://www.gnu.org/licenses/license-list.en.html
- Xcode and Apple SDKs Agreement (EA2002): https://www.apple.com/legal/sla/docs/xcode.pdf
- macOS SLA (EA2005): https://www.apple.com/legal/sla/docs/macOSGoldenGate.pdf; macOS Tahoe 26: https://www.apple.com/legal/sla/docs/macOSTahoe.pdf
- GitHub-hosted runners: https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- 24-hour lease practice: https://www.devclass.com/ci-cd/2024/08/20/aws-introduces-macos-for-codebuild-service-blames-apple-licensing-requirement-for-high-price/1625442, https://www.scaleway.com/en/docs/apple-silicon/how-to/create-runner/
