# Compile / device-build / signing toolchains on Linux: audit

**Auditor role:** Compiler Engineer
**Date:** 2026-12-05
**Host:** Windows 11 + WSL2 `kali-linux` (x86-64, 20 cores). Tools available: Swift 6.2.4 (`/opt/swift-6.2.4`), Debian clang/LLD 22.1.8 (`/usr/lib/llvm-22`), cmake, ninja, Python 3.14.7.
**Working tree:** `/root/audit/compile/` in WSL. Everything I cloned, built or extracted is under that directory.

**Legend**

| Tag | Meaning |
|---|---|
| **VERIFIED** | I ran it or read it in source during this audit. The command and output are recorded here or in the Appendix. |
| **CLAIMED** | Comes from a README, docs, release notes or an issue, and I did not reproduce it. |
| **UNKNOWN** | Could not be checked here (for example, it needs an Apple SDK or a physical iPhone, both out of scope). |

**Constraints I followed:**
- I downloaded no Xcode, `.xip`, iOS SDK, simulator runtime or Developer Disk Image (DDI).
- I logged into nothing, pushed nothing, and created no accounts.
- I installed no system packages. For headers, I used `apt-get download` and then `dpkg -x` into `/root/audit/compile/sysroot`.

What I fetched:
- The Dart SDK 3.14.2 from Google's official archive, with its SHA-256 checked. This was needed to build xcross.
- `pymobiledevice3` 11.69.1 into a private venv.
- `pypdf`, into a private venv, to read Apple's public agreement PDF.

---

## 0. Executive summary

1. **No project can build an iOS app on Linux without Apple's SDK.** All of them (xtool, the x86sim fork, xcross) take an `Xcode.xip` that the user downloads, extract the SDK from it, and compile with open-source Swift and LLVM.
   - **VERIFIED:** the open-source Swift frontend emits iOS Mach-O (`arm64-apple-ios`, `x86_64-apple-ios-simulator`).
   - **VERIFIED:** with no SDK, swiftc fails: `unable to load standard library for target 'arm64-apple-ios17.0'`.
   - Apple's Xcode and Apple SDKs Agreement (EA2002, dated 06/08/2026) authorizes use only on Apple-branded hardware, which this whole approach is outside. See §5.

2. **Linking is the weakest link today.** All results below are **VERIFIED**.
   - **The Swift.org toolchain's `ld64.lld` refuses every Apple platform.** Swift 6.2.4 ships LLD 17 from the swiftlang fork, and it exits with an error for iOS, the iOS Simulator and even macOS.
   - **Stock LLVM 22.1.8 `ld64.lld` can link iOS device and simulator binaries.** It handles `arm64-ios`, `x86_64-ios-simulator` and `arm64-ios-simulator` against TBD stubs, and writes a correct `LC_BUILD_VERSION`.
   - **But it rejects the `arm64e.x1` TBD slices that Xcode 27 SDKs contain.** The fix (llvm-project PR #222721) is on main only. Its backport to 23.x (#224185) was closed unmerged, and the latest release is LLVM 23.1.7 (2026-12-02). LLVM 24 will be the first release with the fix.
   - **Current workarounds:** xtool ships its own patched LLD (`darwin-tools-linux-llvm` 1.1.0/1.2.0), and xcross rewrites the TBD files.
   - **`ld64.lld -r` is still not implemented.** It prints "not yet implemented". xtool works around this with a shell trampoline that builds a static archive instead.
   - **The clang driver writes the wrong SDK version without `-isysroot`.** It puts `sdk == minos` into `LC_BUILD_VERSION`, which is the root cause of xtool #351.

3. **xtool** (MIT, about 16.4k stars) is the most complete and active base.
   - **VERIFIED:** the latest stable release 1.24.0 builds with Swift 6.2.4 and its CLI works (scaffolding, SDK input checks, help).
   - **VERIFIED:** `main` and the 2.0 betas do not compile with Swift 6.2.4. They use `await` inside `defer`, which needs Swift 6.4, and the docs require 6.4.
   - Simulator *running* is macOS-only (`xcrun simctl`).
   - `xtool launch` is broken on iOS 17+ (#44, open), because libimobiledevice has no RemoteXPC support.

4. **x86sim/xtool is a fork of a fork:** xtool-org/xtool → joshuaswarren/xtool → x86sim/xtool.
   - Its default branch carries no functional changes; it is CI and contributor files only, 54 commits behind upstream.
   - The real work is on branch `omarchy-platforms`: tvOS, watchOS and visionOS triples, an `xtool sign` command, Xcode-like App ID registration, fixes for embedding dylibs and extensions, and a patched LLD with arm64_32 chained fixups.
   - **VERIFIED:** it also needs Swift 6.4.

5. **xcross** (AGPL-3.0, Dart, 190 stars) targets **Flutter and Compose Multiplatform** apps only.
   - It reimplements a lot in pure Dart: unpacking `.xip`, Mach-O code signing, the Assets.car compiler, CoreDevice launch, and hot reload.
   - It relies on `pymobiledevice3` for device access.
   - **VERIFIED:** it builds with Dart 3.14.2 and runs `doctor`. It refuses to install an SDK with Swift older than 6.4.
   - **AGPL-3.0 means we can call it as a separate tool but should not reuse its code** unless our toolchain also becomes AGPL.

6. **Signing works on Linux.** All of this is **VERIFIED**.
   - **apple-codesign (rcodesign), MPL-2.0:** ad-hoc and certificate-backed signing with entitlements, through xtool's prebuilt FFI static library, on an `.app` linked with lld.
   - **zsign, MIT:** ad-hoc signing works, but it refuses certificates that are not issued by Apple's WWDR.
   - **ldid, AGPL-3.0:** ad-hoc signing with entitlements works.

7. **Device access for iOS 17+ needs RemoteXPC/RSD tunnels.**
   - pymobiledevice3 (GPL-3.0), go-ios (MIT) and idevice (Rust, MIT) implement them.
   - libimobiledevice 1.4.0 (LGPL) mounts the personalized DDI but has no RSD tunnel.
   - **VERIFIED:** pymobiledevice3's CLI surface: `remote start-tunnel`, `tunneld`, `mounter mount-personalized` from local files, `developer core-device launch-application`, `developer debugserver start-server`, `apps install`.
   - Its `doctor` reports that a userspace (no-root) tunnel is available on this host.

**Recommendation in one line:**
- **Compiler:** Swift 6.4.x frontend plus LLVM clang.
- **Linker:** LLVM `ld64.lld` with the arm64e.x1 cherry-pick (xtool's darwin-tools, or our own build), never the Swift.org LLD.
- **SDK:** an xtool-style Swift SDK bundle generated from the *user's* Xcode.xip.
- **Signing:** apple-codesign.
- **Provisioning:** xtool's XKit (MIT), preferring the official App Store Connect API key path.
- **Device:** pymobiledevice3 or go-ios as subprocesses.
- Details are in §7.

---

## 1. xtool-org/xtool

### 1.1 Repository facts (VERIFIED with `gh api`, 2026-12-05)

| Field | Value |
|---|---|
| URL | https://github.com/xtool-org/xtool |
| Description | "Cross-platform Xcode replacement…" |
| License | **MIT** (`LICENSE.md`, © 2024 Kabir Oberai) |
| Stars / forks | 16,385 / 1,018 |
| Open issues + PRs | 131 |
| Created | 2024-11-17 |
| Default branch | `main`. Last commit is `27c3022`, 2026-12-05, "entitlements: support NFC tag reading (#488)" |
| Latest stable release | **1.24.0**, 2026-10-26. Assets: `xtool-{x86_64,aarch64}.AppImage` (about 54 MB) and `xtool.app.zip` |
| Pre-release | **2.0.0-beta.2**, 2026-11-25, built from branch `pre/2.x`. Tracking PR #449 is 34 commits ahead of main: 207 files, +18,065/−1,549 |
| Main contributor | kabiroberai, 432 commits. Other contributors have 3 or fewer |
| Language | Swift. `swift-tools-version:6.2` in the manifest, but the code needs Swift 6.4 (see §1.3) |

### 1.2 Architecture (VERIFIED by reading source at `main` and at `1.24.0`)

**SwiftPM targets:**
- `XKit`: Apple Developer Services, GrandSlam (Apple ID) auth, anisette, signer and installer.
- `XToolSupport`: the CLI commands.
- `PackLib`: plans and packs a SwiftPM package into an `.app`, through a generated "builder" package.
- `XcodeProjects`: uses tuist/XcodeProj and apple/xcode-project-format.
- `DeveloperAPI`: an OpenAPI-generated App Store Connect (ASC) client.
- `XCLIUtils`, `XUtils`: shared utilities.

**Device stack:** `SwiftyMobileDevice` (xtool-org), which wraps libimobiledevice through `xtool-core`.
- **On Linux it links system libraries:** `libimobiledevice-1.0`, `libimobiledevice-glue-1.0`, `libplist-2.0`, `libusbmuxd-2.0`, `openssl` (`useSystemLibraries = true` for Linux). On macOS it uses prebuilt xcframeworks.
- It requires the `usbmuxd` daemon at run time.

**Signing:**
- `main` uses `xtool-org/swift-rcodesign` 0.2.0, which links a **prebuilt static library** `librcodesign_ffi.a` built from `apple-codesign` 0.29.0. That library ships as a SwiftPM binary artifact for Linux, macOS, iOS and the Simulator.
  - The switch happened in commit `64fe8e3` (2026-10-30, "signer: replace zsign with RCodesign (#389)").
  - **swift-rcodesign has no LICENSE file and no `license` field in Cargo.toml** (VERIFIED). The wrapped crate is MPL-2.0. This is a reuse concern.
- `1.24.0` still uses `xtool-org/zsign` (product `Zupersign`).

**Xcode.xip extraction:** `saagarjha/unxip` (`libunxip`, **LGPL-3.0**), statically linked into the xtool binary.

**Macros:** `xtool-org/OpenAppleMacros` (MIT). It provides a macro server and empty stub `lib*.so` files, so that `@Observable`, `#Preview` and similar compile without Apple's closed macro plugins.

**Linker toolset:** `xtool-org/darwin-tools-linux-llvm` (MIT).
- It is built from `xtool-org/llvm-project`, a swiftlang fork with two patches (VERIFIED in the commit list):
  1. `be06afc9f`: lld no longer errors on Apple platforms other than macOS. Upstream swiftlang has a downstream change that blocks them.
  2. `7ae80f745`: a cherry-pick of llvm#222721 ("Minimal arm64e.x1 support").
- The tarball contains `ld64.lld`, `dsymutil`, `llvm-libtool-darwin` (renamed `llvm-lib`) and `llvm-lipo` (renamed `lipo`).
- `main` pins **1.1.0** (`sdkEpoch=4`). `pre/2.x` pins **1.2.0** (`sdkEpoch=6`, tracks `swift/release/6.5.x`, adds lipo).

**`ld64.lld` trampoline (VERIFIED in `SDKBuilder.swift`):**
- xtool replaces `ld64.lld` with a `/bin/sh` script.
- When the arguments contain `-r`, the script runs `llvm-lib -static -filelist … -o …`, so it produces a static archive instead of a relocatable object. Otherwise it runs the real lld.
- This exists because lld has no `-r`, which SwiftPM's SwiftBuild backend uses. My lld test confirms `-r` is missing (§4.1).

**Swift SDK bundle (`darwin.xtoolsdk`):**
- Contains `info.json`, `swift-sdk.json` (schema 4.0) and `toolset.json` (linker `ld64.lld`, librarian `llvm-lib`, `-use-ld=lld`, `-enable-cross-import-overlays`).
- Target triples: `arm64-apple-ios`, `arm64-apple-ios-simulator`, `x86_64-apple-ios-simulator`, `arm64-apple-macosx`, `x86_64-apple-macosx`.
- A "slim" SDK keeps only these parts of Xcode:
  - `Toolchains/XcodeDefault.xctoolchain/usr/lib/{swift,swift_static,clang}`
  - for `iPhoneOS`, `iPhoneSimulator` and `MacOSX`: the platform `Info.plist`, `Developer/SDKs`, `Developer/Library/{Frameworks,PrivateFrameworks}` and `Developer/usr/lib`
  - It also symlinks XCTest, Testing and XCUIAutomation into the SDK.
- Apple's executables (actool, ibtool and others) are not carried over.

**2.0 beta (`pre/2.x`, CLAIMED in PR #449):**
- Drives **SwiftBuild** directly instead of `swift build`.
- Builds Xcode projects and workspaces. On Linux, asset catalogs, App Intents and storyboards are not yet supported.
- Hot reload on the macOS simulator.
- `--triple arm64-apple-macosx` builds Mac apps.
- **Metal on Linux by running Apple's "Metal Developer Tools for Windows" under Wine** (PR #471, merged into `pre/2.x`).

### 1.3 What I verified works

**Build:**
- **VERIFIED (`main` at `27c3022` does not build with Swift 6.2.4).** Compilation fails in `Sources/XToolSupport/XTool.swift:62` with `error: 'async' call cannot occur in a defer body`.
  - The code `defer { await shutdownRegistry.shutdown() }` came in commit `3e0c11d` (2026-10-28, "cli: better IO (#375)").
  - Upstream's Dockerfile uses `SWIFT_VERSION=6.4.2`, and the Linux install docs say to install Swift 6.4.
- **VERIFIED (tag `1.24.0` builds with Swift 6.2.4):** `Build of product 'xtool' complete! (137.78s)`, 2m19s wall clock on 20 cores. Two environment workarounds were needed:
  - `swift-build` in this Swift 6.2.4 install needs `libxml2.so.2`, which Kali no longer ships (it has `.so.16`). I used a pre-existing `/opt/libxml2/lib` through `LD_LIBRARY_PATH`.
  - xtool needs libimobiledevice development headers. I ran `apt-get download` for `libimobiledevice-dev libplist-dev libusbmuxd-dev libimobiledevice-glue-dev` and their runtime libraries (versions 1.4.0, 2.7.0, 2.1.1, 1.3.2), extracted them with `dpkg -x`, and pointed `PKG_CONFIG_PATH` at them. Without these, the build stops with `'libimobiledevice/afc.h' file not found`.

**CLI, with `xtool` 1.24.0, `HOME` pointed at a scratch directory and nothing logged in:**

| Command | Result |
|---|---|
| `xtool --version` | `xtool 1.24.0` ✅ |
| `xtool --help` | Lists `setup`, `auth`, `sdk`, `new`, `dev`, `ds`, `devices`, `install`, `uninstall`, `launch` ✅ |
| `xtool sdk status` | `Not installed` ✅ |
| `xtool auth status` | `Logged out` ✅ |
| `xtool devices` | **Hangs** with no output. I killed it with `timeout 30`, exit 124. No usbmuxd was running, and there is no error message ⚠️ |
| `xtool dev build --help` | Options `-c debug/release`, `--sign`, `--ipa`, `--triple <triple>` (default `arm64-apple-ios`) ✅ |
| `xtool ds --help` | `teams`, `certificates`, `identifiers`, `devices`, `profiles`, `anisette` ✅ |
| `xtool new Hello --skip-setup` | Created `Package.swift` (tools 6.0, `.iOS(.v17)`, `.macOS(.v14)`, a single library product), `xtool.yml` (`bundleID: com.example.Hello`), sources and `.sourcekit-lsp/config.json` ✅ |
| `xtool dev build`, run inside Hello with no SDK | Asks the user to download Xcode from developer.apple.com, then waits at an interactive `Path to Xcode.xip:` prompt ✅ (not usable non-interactively) |
| `xtool dev build --triple x86_64-apple-ios-simulator` | Accepts the triple, then shows the same SDK prompt. The simulator build itself is **UNKNOWN** without an SDK |
| `xtool sdk build fake.xip out` | `Error: … does not appear to be a valid XIP file.` (checks the `xar!` magic) ✅ |
| `xtool sdk build Fake.app out` | `Error: … does not appear to be a version of Xcode: could not read '…/Contents/Developer'.` ✅ |

**Signing library:**
- **VERIFIED:** the `librcodesign_ffi.a` (x86_64 Linux) that xtool downloads, called from a 20-line C harness, signs an lld-linked iOS `.app`:
  - ad-hoc, with entitlements;
  - with a self-signed certificate (a CMS blob is embedded).
- Details in §4.4.

### 1.4 Claimed but not verified

These all need an Apple SDK or a device:
- Building an iOS `.app` or `.ipa` from SwiftPM on Linux.
- Installing to a device over USB or Wi-Fi.
- Apple ID login (GrandSlam plus anisette) and provisioning.
- Building Xcode projects (2.0).
- Metal through Wine (2.0).
- Hot reload (2.0, macOS only).

### 1.5 Broken or missing (VERIFIED in source, or confirmed by maintainer comments)

- **Simulator on Linux.** `xtool dev run --simulator` exists only under `#if os(macOS)` and shells out to `/usr/bin/xcrun simctl install booted`. On Linux `triple` is `nil`, so builds default to device.
  - Issue #311 ("iOS Simulator support on Linux/Windows") is open with no plan. Commenters point to kolabs-dev/isim.
- **Launch on iOS 17+.** `LaunchCommand` uses libimobiledevice's lockdown `DebugserverClient`, which was removed in iOS 17. Issue **#44 has been open since 2025-05**. The maintainer says it needs RemoteXPC, through pymobiledevice3, idevice or a rewrite.
- **DDI mounting is disabled.** `Sources/XKit/Installation/DDIMounter.swift` is wrapped in `#if false`.
- **`LC_BUILD_VERSION` on Linux (#351, open, 8 comments).** On Linux builds, `sdk` equals the deployment target. I reproduced the mechanism in §4.1.
  - The maintainer says the 2.0 SwiftBuild path fixes it for `.xcodeproj` builds but not for SwiftPM builds.
  - PR #452 ("swb: fix LC_BUILD_VERSION with swift linker-driver") was merged into `pre/2.x`, not `main`.
- **Without an SDK, `xtool devices` hangs instead of reporting that usbmuxd is missing** (VERIFIED).
- **Interactive SDK prompt.** `dev build` blocks on stdin when no SDK is installed, which is bad for CI.

### 1.6 Notable open issues and PRs (VERIFIED list, 2026-12-05)

| # | Kind | State | Summary |
|---|---|---|---|
| 44 | issue | open | `launch` broken on iOS 17+ (no RemoteXPC) |
| 311 | issue | open | Simulator on Linux/Windows |
| 351 | issue | open | Wrong SDK version in `LC_BUILD_VERSION` on Linux |
| 379 | issue | open | Signing appex stubs aborts in zsign. May be obsolete since the switch to rcodesign |
| 313 | issue | open | Widget `.appex` binary is dead-stripped to empty |
| 310 | issue | open | WSL2: generating the actool wrapper fails |
| 316 | issue | open | `xtool setup` hangs at 72% of XIP extraction on WSL2 |
| 407, 414, 424 | issues | open | 2FA and GrandSlam login problems: SMS 412, TLS stall, code never arrives |
| 484 / 491 | issue / PR | open | Free-team signing drops HealthKit background-delivery |
| 443 | PR | open | **Generate anisette locally by emulating Apple's ADI.** It downloads Unicorn and files from Apple's public restore image, which raises licensing questions |
| 449 | PR | open | 2.0 tracking PR |
| 471 | PR | merged into 2.x | Metal through Wine using Apple's Windows Metal tools |
| 472 | PR | open | Import and export certificates |
| 290–295 | PRs | open since 2026-10-04 | joshuaswarren's dylib, extension and Package.resolved fixes (the same work as in the x86sim fork) |

### 1.7 How xtool gets the SDK, and how it handles licensing

- The user downloads `Xcode.xip` (the docs say Xcode 27.1) from `developer.apple.com/download/all` with an Apple ID. The docs mention accepting the license agreement.
- `xtool setup` or `xtool sdk install <path>` extracts it with libunxip.
- **Nothing in the repository mentions the agreement's Apple-hardware restriction.** I grepped README, Documentation and Sources for license or agreement text.

---

## 2. x86sim/xtool

### 2.1 Repository facts (VERIFIED)

| Field | Value |
|---|---|
| URL | https://github.com/x86sim/xtool |
| Fork? | **Yes.** GitHub reports `fork=true`, `parent=joshuaswarren/xtool`, `source=xtool-org/xtool`. joshuaswarren/xtool (1 star, MIT) is itself a fork of xtool-org/xtool |
| Owner | GitHub organization `x86sim`, created 2026-10-30, 188 public repositories (mostly forks: darling, dynarmic, metal2vulkan, llvm-project, darwin-tools-linux-llvm, …). Its flagship is `x86sim/x86sim` (GPL-3.0, 234 stars), which runs Apple's iOS 27 Simulator on x86-64 Linux by translating arm64 code with dynarmic on top of Darling |
| License | MIT, inherited |
| Stars / forks / issues | 0 / 0 / 0. No PRs, no releases |
| Created / pushed | 2026-11-19 / 2026-12-03 |
| Default branch `main` | `c4ac761` (2026-11-19) |

### 2.2 What it changes: diff against upstream (VERIFIED with git)

I ran `git fetch` for upstream, joshuaswarren and origin, then diffed with `git log`, `merge-base` and `diff --stat`.

**`main`:**
- Merge-base with upstream is `ab95680` (2026-10-03, "deps: force OpenCombine…").
- It adds 4 commits and is **54 commits behind** upstream `main`.
- The diff touches only `.github/` (contributor registry workflow, integration workflow disabled), `CONTRIBUTORS.md` and two README lines. **There are no functional changes on `main`.**

**Functional branches** (not in upstream; branch heads are identical to joshuaswarren/xtool, except `omarchy-platforms`, which exists only in x86sim):

**`omarchy-platforms`**, the branch x86sim uses:
- 33 commits on top of upstream `main` at `9f76637` (2026-11-25). Last commit `0a2b5d0`, committer date 2026-11-28.
- Diff against `upstream/main`: 21 files, +1,383/−115.
- Changes:
  - **More platforms.** `SDKBuilder` also extracts the AppleTVOS, WatchOS and XROS SDKs and their simulators, and writes triples `arm64-apple-tvos(-simulator)`, `x86_64-apple-tvos-simulator`, `arm64_32-apple-watchos`, `arm64-apple-watchos`, `arm64-apple-xros` and so on. It keeps each platform's `XCTRunner.app`. `sdkEpoch=6`.
  - **Different toolset.** It downloads `x86sim/darwin-tools-linux-llvm` **1.2.0-x86sim.1**, which is xtool-org 1.2.0 plus **lld arm64_32 chained fixups (`DYLD_CHAINED_PTR_32`) and a 15-bit chain-start overflow error**, from x86sim/llvm-project `71b333e`. That is CLAIMED in the release notes. It also removes an ELF-style `-rpath=$ORIGIN` from the trampoline.
  - **New `xtool sign`.** "Sign a built .app for development, in place", with `--udid` / `--device-name` to register a device. It signs without a connected device.
  - **App IDs and groups.** Registers bundle IDs and app groups exactly as written, as Xcode does. Lists App IDs once and falls back only on a 409 conflict.
  - **Watch apps.** Handles companion and watch-only apps (WKWatchOnly / RunsIndependently).
  - **PackLib fixes:** embed each dylib once, link embedded dylibs into the app, keep extension dylibs in the host app, use Xcode's extension runpaths, copy the root `Package.resolved` into the builder package.
  - **SwiftBuild dylib links:** the Swift runtime search path is resolved through `-syslibroot`.
  - **`BSPSourcePathProxy`** (+445 lines) maps SwiftPM's symlinked source paths to real paths for SourceKit-LSP.
  - **Auth:** uses the anisette provider's user agent, with an `integration-tests/gsa-user-agent.py` test.
- **`omarchy/1.24.0-fixes`:** 1.24.0 plus 16 commits, including cherry-picks of upstream #375, #422 and #430.

**Upstreaming status:** the dylib and extension fixes were proposed upstream as PRs #290–#295, open since 2026-10-04. #302 (LSP paths) was closed. On joshuaswarren's fork, PR #6 ("restamp LC_BUILD_VERSION sdk when clang passes sdk == minos") was closed.

**How x86sim uses it (CLAIMED in `x86sim/docs/BUILDING-APPS.md`, read-only):**
- `x86sim dev setup` installs xtool, rcodesign, ipsw and pymobiledevice3.
- `x86sim dev` builds through `xtool dev build`, signs and installs with xtool, and drives xtool's password sign-in from its own account login.

### 2.3 Verified

- **VERIFIED:** `omarchy-platforms` does **not** compile with Swift 6.2.4. It fails with the same error as upstream main: `XTool.swift:63:48: 'async' call cannot occur in a defer body`. **It needs Swift 6.4.**
- **VERIFIED:** all of the diff content above, from git.

### 2.4 Claimed or unknown

- tvOS, watchOS and visionOS building and signing, the arm64_32 chained-fixup correctness of the LLD patch, and the end-to-end Linux build → x86sim simulator flow: all **CLAIMED** by x86sim. They need an SDK.

### 2.5 Assessment

- It is a **downstream integration branch** for x86sim. It is not a maintained product: no releases, no issues, and the default branch is stale.
- Its useful technical content is the LLD arm64_32 chained-fixups patch, the extra platform triples, the dylib and extension packaging fixes, and `xtool sign`. **These can be cherry-picked (MIT) into our own xtool-based work.**

---

## 3. arxdeus/xcross

### 3.1 Repository facts (VERIFIED)

| Field | Value |
|---|---|
| URL | https://github.com/arxdeus/xcross |
| Description | Run and debug cross-platform (Flutter / Compose Multiplatform) iOS apps from Windows or Linux, with no Xcode and no macOS |
| License | **AGPL-3.0** (`LICENSE`). Its ADI code is **LGPL-2.0** (`packages/apple_developer_kit/ADI_LICENSE`, derived from Dadoum/Provision) |
| Stars / forks / open issues + PRs | 190 / 26 / 15 |
| Created / last commit | 2026-07-02 / 2026-12-05 (`260b923`) |
| Latest release | **v2.1.3** (2026-11-22). Assets: `xcross-linux-{x64,arm64}.tar.gz` (about 30 MB), `xcross-windows-{x64,arm64}.zip`, `SHA256SUMS.txt`, `ADI_LICENSE`. Releases are SLSA-attested |
| Contributors | arxdeus 475 commits, dependabot 29, others 4 or fewer |
| Language | Dart (`sdk: ^3.10.0`), as a workspace of 6 packages |

### 3.2 Architecture (VERIFIED in source, CLAIMED in README)

**Scope:** Flutter apps (debug JIT; profile and release AOT) and Compose Multiplatform. **It does not build generic Swift or Xcode projects**, apart from SwiftPM Flutter plugins and SwiftUI hosts.

**Packages:**
- **`darwin_sdk_kit`:** pure-Dart **xar / pbzx / cpio** readers (`xar_reader.dart`, `pbzx_reader.dart`, `cpio_reader.dart`) extract an Xcode.xip into a "host-neutral" Swift SDK artifact bundle.
  - It **rewrites `arm64e.x1` to `arm64e` in `.tbd` files** (`tbd_architecture_rewrite.dart`).
  - Its source comment says no released `ld64.lld` parses arm64e.x1 and the first will be LLVM 24. That matches my check in §4.1.
  - `sdk install` patches the SDK with the active Swift toolchain's clang headers and records which toolchain did it.
- **`apple_developer_kit`:**
  - GrandSlam SRP login with Omnisette v3 remote anisette (default `https://mac-ani.jkcoxson.com`).
  - A legacy local Android-ADI path (`apk_fetch.dart`, `adi_client.dart`, `elf_reader.dart`), which PR #196 removes.
  - ASC API and Developer Services provisioning.
  - **In-process Mach-O code signing in pure Dart**: 27 files, about 4.9k lines (`macho_signer.dart`, `code_signature.dart`, `code_resources.dart`, `bundle_signer.dart`).
- **`dart_mobile_device`:** device operations. It shells out to `pymobiledevice3` for install, the RSD tunnel and `mounter auto-mount`, and has its own CoreDevice launcher plus a minimal gdb-remote client.
- **`frontend_server_kit`:** hot reload, a reimplementation of DevFS.
- **`cli_kit`** and the **`xcross`** CLI, plus an `xcrun` shim binary.

**Build pipeline:**
- `frontend_server` → `clang` → `ld64.lld` → `.app`.
- SwiftPM plugins are built with `swift build` against the SDK into `libFlutterPluginsGenerated.dylib`.
- Flutter engine artifacts come from Flutter's CDN.
- On Linux and Windows, the AOT `gen_snapshot` is downloaded from `arxdeus/xcross_gen_snapshot` (prebuilt in CI, no license file detected).

**Simulator target:** `arm64-apple-ios-simulator` only, debug only (`simulator_build_platform.dart`). VERIFIED.

**Requirements (CLAIMED in README, enforced by `doctor`):** Swift 6.4 or newer, LLVM (`clang`, `clang++`, `llvm-ar`, `ld64.lld`), Python 3 with pymobiledevice3, Flutter, and a complete Xcode.xip (README points to xcodereleases.com; an Apple ID is needed).

### 3.3 What I verified works

**Build (VERIFIED):**
- Official Dart SDK 3.14.2 (SHA-256 checked against Google's sidecar), then `dart pub get`, then `dart run tool/build_xcross.dart` in `packages/xcross`, as the release workflow does.
- Done in **32 s**. It produced `build/cli/linux_x64/bundle/{bin/xcross,bin/xcrun,lib/libdartaotxcross.so,…}`.
- Plain `dart compile exe` fails ("does not support build hooks"), because `apple_developer_kit` has a native build hook that compiles `libsysv_abi_bridge.so` with the system `cc`.

**CLI:**

| Command | Result |
|---|---|
| `xcross --version` | `xcross audit-260b923 (unreleased build)` ✅ |
| `xcross --help` | `auth`, `cache`, `completion`, `compose`, `config`, `flutter`, `ide`, `sdk`, `setup`, `tunnel`, `update` ✅ |
| `xcross sdk --help` | `clean`, `install` ✅ |
| `xcross flutter doctor` | Finds swift, clang++ 22 and llvm-ar. **Fails "Swift version": xcross requires Swift 6.4 or newer, but the swift on PATH is 6.2.** Also reports the Darwin SDK missing and pymobiledevice3 not on PATH. Exit 1 ✅ (diagnostics are correct) |
| `xcross sdk install fake.xip` | Refuses before reading the file: needs Swift 6.4 or newer ✅ |
| `xcross compose doctor` | Finds JDK 21 and clang 22. Reports Gradle, the Darwin SDK and **`ld64.lld`** missing. ld64.lld is found only through the SDK configuration, even though `/usr/lib/llvm-22/bin/ld64.lld` is on PATH ⚠️ |
| `xcross tunnel --help` | Says it mounts the DDI and starts the iOS 17+ RSD tunnel by chaining pymobiledevice3's `mounter auto-mount`, `lockdown start-tunnel` and `tunneld`, and that it needs sudo ✅ |

### 3.4 Claimed, unknown or broken

**CLAIMED:**
- Device install and launch on iOS 17+.
- Hot reload on a real iPhone.
- Wi-Fi pairing (including device-initiated pairing on iOS 27).
- Byte-identical AOT output.
- Offline signing from a cached profile.
- Compose builds.

**Known problems (VERIFIED from the issue list):**
- **#191:** the Assets.car it generates (its own actool reimplementation) causes App Store Connect validation and icon problems. PR #194 is open to "write Assets.car like actool".
- **#146:** `flutter build --ipa` produces an unsigned IPA. PR #195 adds `--sign`.
- **#147:** iOS 16 and older are unsupported, because launching requires iOS 17 or newer.
- **#184:** the generated Compose runner traps on iOS 27 without the scene lifecycle.
- **#189:** no Kotlin Multiplatform native support.
- **#174:** Windows Smart App Control blocks the binary.
- **#75 (closed):** Xcode 27 TBD files with `arm64e.x1` broke `ld64.lld`. The fix is the TBD rewrite described above.

### 3.5 How xcross gets the SDK, and licensing

- The user supplies an Xcode.xip. The README says it is used only as SDK input, that neither Xcode nor macOS is executed, and that the extracted SDK must not be redistributed.
- **CI (VERIFIED in `.github/workflows/warm-darwin-sdk.yml`):** a maintainer-dispatched workflow takes an `xcode_xip_url` input (masked), downloads the `.xip` on Linux and Windows runners, extracts it, and **saves the extracted SDK in the GitHub Actions cache**. That is use and hosting on non-Apple hardware; see §5.
- **`xcross tunnel` calls `pymobiledevice3 mounter auto-mount`.** That downloads Apple's DDI files from the GitHub repository `doronz88/DeveloperDiskImage` (VERIFIED in `developer_disk_image/repo.py`: `raw.githubusercontent.com/doronz88/DeveloperDiskImage/...`).

### 3.6 License implications for us

- AGPL-3.0 is network copyleft. **Linking or copying xcross code into our toolchain would make the combined work AGPL-3.0.**
- Calling the `xcross` binary as a separate program is fine.
- Its pure-Dart xar, pbzx and cpio readers and its Mach-O signer are nice references, but we should not copy them unless we accept AGPL.

---

## 4. Supporting components

### 4.1 Linker: LLVM lld (Mach-O port), with experiments (VERIFIED)

All experiments are in `/root/audit/compile/lldtest/` (script `lldtest.sh`). I used hand-written TBD v4 stubs; **no Apple files were involved**.

| Test | Tool | Result |
|---|---|---|
| Compile `hello.c` for `arm64-apple-ios17.0`, `x86_64-apple-ios17.0-simulator`, `arm64-apple-ios17.0-simulator` | clang 22.1.8 | ✅ All three produce Mach-O objects |
| Link a device arm64 executable against `libSystem.tbd` (TBD v4) | `ld64.lld` 22.1.8 | ✅ `MH_EXECUTE ARM64`, `LC_BUILD_VERSION platform ios minos 17.0 sdk 27.1`, `LC_MAIN`, `LC_LOAD_DYLIB /usr/lib/libSystem.B.dylib` |
| Link for x86_64 and arm64 simulator | `ld64.lld` 22.1.8 | ✅ `platform iossimulator minos 17.0 sdk 27.1` |
| `clang -target arm64-apple-ios17.0 -fuse-ld=lld` with no `-isysroot` | clang 22 | ✅ links, but **`sdk 17.0`, the same as `minos`**: the mechanism behind xtool #351. Without `-isysroot`, the driver has no SDKSettings.json and uses the deployment target as the SDK version |
| `ld64.lld -r a.o b.o` | `ld64.lld` 22.1.8 | ❌ the `-r` option is reported as not yet implemented |
| TBD with targets `[arm64-ios, arm64e-ios, arm64e.x1-ios]`, which is what Xcode 27 SDKs contain | `ld64.lld` 22.1.8, `llvm-readtapi` 22 | ❌ `could not load TAPI file … malformed file … unknown architecture` |
| `-adhoc_codesign` | `ld64.lld` 22.1.8 | ✅ writes `LC_CODE_SIGNATURE`. Without the flag, iOS outputs get **no** signature |
| **Swift.org toolchain's `ld64.lld`** (`/opt/swift-6.2.4/usr/bin/ld64.lld`, reports itself as LLD 17.0.0 from swiftlang/llvm-project) | — | ❌ **`This version of lld does not support linking for platform iOS`**. The same happens for iOS Simulator and **macOS**. This is the swiftlang downstream change that xtool patches out |
| `swiftc -frontend -c -parse-stdlib -target arm64-apple-ios17.0`, and the same for `x86_64-apple-ios17.0-simulator` | Swift 6.2.4 | ✅ Mach-O objects with the right `LC_BUILD_VERSION` platform |
| `swiftc -target arm64-apple-ios17.0 c.swift` | Swift 6.2.4 | ❌ `unable to load standard library for target 'arm64-apple-ios17.0'`. The iOS Swift stdlib interfaces and TBDs live in the SDK and Xcode toolchain |

**Release status (VERIFIED with `gh`):**
- llvm#222721 "[ld64.lld, llvm-otool] Minimal arm64e.x1 support" was merged into `main` on 2026-09-11.
- The backport to `release/23.x`, #224185, was **closed without merging**.
- The latest LLVM release is 23.1.7 (2026-12-02).
- **So no released lld links against Xcode 27 SDK TBD files until LLVM 24.**
- Workarounds: xtool's patched toolset (cherry-pick in `xtool-org/llvm-project@7ae80f745`), xcross's TBD rewrite, and apple-libtapi (which added arm64e.x1 on 2026-11-07, for ld64).

**Production readiness:**
- lld's docs present it as a drop-in ld64 replacement. `ld64-vs-lld.md` lists deliberate behavior differences (duplicate-symbol handling, ICF and string merging, `ZERO_AR_DATE` on by default, and others).
- Gaps confirmed above: no `-r`, no arm64e.x1 in releases, and no arm64_32 chained fixups (CLAIMED by x86sim's patch).
- Every Linux iOS project audited here links with `ld64.lld` (VERIFIED in source): xtool, xcross, and x86sim through its xtool fork.
- **Verdict:** usable for iOS arm64 device builds and arm64/x86_64 simulator builds, with a patched or recent build and a wrapper for `-r`. Its output is not byte-identical to Apple's linker; Xcode 15+ uses ld-prime, which is closed source.

### 4.2 Apple ld64 / cctools ports (CLAIMED from `gh`; not built)

**tpoechtrager/cctools-port** (819 stars, **APSL-2.0** in `cctools/APPLE_LICENSE`; GitHub detects no SPDX):
- Default branch `1035.1.102-ld64-957.1`. Updated 2026-11-08 to **cctools 1035.1.102 / ld64 957.1**.
- Targets listed include arm64, arm64e, arm64_32, x86_64, iOS, the iOS Simulator, tvOS and watchOS.
- Needs Clang 10+, a C++20 standard library, `apple-libdispatch` with blocks runtime, and apple-libtapi for TBD stubs.

**apple-oss-distributions/ld64:**
- Apple still publishes classic ld64 sources. The latest tag is `ld64-957.1` (tagged 2026-03-31, commit 2026-04-16). ld-prime (Apple's current default linker) is **not** open source.

**tpoechtrager/apple-libtapi** (108 stars, **NCSA**):
- Branch `1600.0.11.8`. **arm64e.x1 TextAPI support merged 2026-11-07** (PR #53).

**tpoechtrager/osxcross** (3.4k stars, GPL-2.0): targets macOS only and builds on cctools-port. Not directly useful for iOS.

**Value to us:**
- A higher-fidelity fallback linker: real ld64 semantics, `-r`, every ld64 flag, and arm64e.x1 through libtapi.
- Costs: APSL-2.0, which the FSF considers GPL-incompatible (keep it as a separate executable), plus the libdispatch and libtapi builds.
- **UNKNOWN:** whether it builds cleanly on this host. I did not build it: libtapi needs a sizeable LLVM subset build.

### 4.3 Swift toolchain on Linux (VERIFIED)

- **The Swift 6.2.4 frontend generates iOS and Simulator Mach-O** (§4.1).
- **The Xcode 27 SDK needs Swift 6.4.** xcross enforces this ("Xcode 27 requires Swift 6.4", issue #75 and `doctor`). xtool's docs and Dockerfile use 6.4 (6.4.2). **Our WSL only has 6.2.4, so a Swift 6.4.x toolchain is required.**
- Swift 6.2.4's `swift-build`, `ld64.lld` and `lldb` on this Kali host are broken out of the box:
  - `libxml2.so.2` is missing (Kali ships `.so.16`).
  - `lldb` needs `libpython3.12` (the host has 3.14).
  - Packaging must ship or pin these.

### 4.4 Signing

**indygreg/apple-platform-rs → `apple-codesign` / `rcodesign`** (899 stars, **MPL-2.0**):
- Latest release `apple-codesign/0.29.0` was **2024-11-29**, two years ago. Activity on main since is maintenance only (last apple-codesign commits 2026-04-17, dependabot 2026-08). There are 127 open issues.
- xtool pins `=0.29.0` through `swift-rcodesign`.
- **VERIFIED**, linking `librcodesign_ffi.a` from xtool's artifact bundle into `rcs.c` / `rcs2.c`:
  - ad-hoc signing of `Hello3.app` with entitlements returned `0`. `rcodesign_read_entitlements` reads back the XML. `ldid -h` shows `CodeDirectory v=20400 flags=0x2(adhoc)`, sha256 hashes and `_CodeSignature/CodeResources`.
  - certificate signing with a **self-signed test certificate** returned `0`. `ldid -h` shows `Authority=Apple Development: TEST ONLY (TEST000000)` and a CMS blob (`0xfade0b01`) is present. rcodesign does **not** require an Apple-issued chain; the device validates the chain.
- **CLAIMED (docs):** notarization, remote signing, and PKCS#11/smartcard support.

**zhlynn/zsign** (2.0k stars, **MIT**, C++11 + OpenSSL):
- **VERIFIED:** builds in seconds (`build/linux/Makefile`).
- `zsign -a -e ent.plist Hello.app` produced a valid ad-hoc signature and `_CodeSignature`.
- With a self-signed p12 and a fake profile, it **refuses**: `Unknown issuer hash … No embedded WWDR intermediate matches…`, then `Signed Failed!`. **Note: the process still exits 0.**
- It embeds Apple WWDR intermediates and expects a real Apple Development certificate. Its help also has `-i` (install through ideviceinstaller), dylib injection and OCSP checking.

**ProcursusTeam/ldid** (303 stars, **AGPL-3.0**):
- **VERIFIED:** builds against libplist and libcrypto.
- `ldid -Sent.plist` writes an ad-hoc signature with entitlements and `LC_CODE_SIGNATURE`. `-h` and `-e` are good inspection tools.
- Because of AGPL, use it only as an external tool.

**Provisioning (cert, App ID, device, profile):**
- Available through xtool's `XKit` (MIT) and xcross's `apple_developer_kit` (AGPL). Two paths:
  - **App Store Connect API key** (paid program): the official, documented path.
  - **Apple ID password** (free accounts work): private GrandSlam protocol that needs anisette. That comes either from a remote Omnisette server (default `mac-ani.jkcoxson.com` in both tools; a third party sees IP and traffic) or from emulating Apple's ADI. Both READMEs warn about account lockout and recommend a throwaway Apple ID. Free profiles expire after 7 days.
- **UNKNOWN:** end-to-end behavior, because I did not log in.

### 4.5 Device side: install, launch and debug from Linux

**Background (CLAIMED; consistent across docs):**
- iOS 17+ moved developer services (debugserver, Instruments/DVT, CoreDevice app launch) behind **RemoteXPC over an encrypted RSD tunnel**, using QUIC/TCP over a TUN interface or a userspace stack.
- It requires Developer Mode and a **personalized DDI**: an Image4 ticket signed per device (ECID and nonce) by Apple's TSS server, which needs network access to Apple.
- The DDI itself is Apple software that ships with Xcode.

**libimobiledevice / usbmuxd / libtatsu** (8.4k stars, **LGPL-2.1**; usbmuxd GPL-2.0; libtatsu LGPL-2.1):
- 1.4.0 (2025-10-10, the first release since 2020) added **iOS 17+ personalized DDI mounting**, `idevicedevmodectl` and wireless pairing for Apple TV.
- **There is no RemoteXPC or RSD tunnel**, so debugserver and launch on iOS 17+ are unavailable. xtool #44 confirms this. Last commits were in 2026-11 (fixes only).
- Fine for usbmuxd, lockdown, AFC, installation_proxy and syslog.

**doronz88/pymobiledevice3** (3.2k stars, **GPL-3.0-or-later**, pip 11.69.1):
- **VERIFIED** the CLI in a venv:
  - `remote {tunneld, start-tunnel, browse, rsd-info, pair, pair-host (iOS 27+), delete-pair}`
  - `lockdown start-tunnel` (iOS 17.4+, TCP)
  - `mounter {auto-mount, mount-personalized (local files), mount-developer, query-nonce, query-developer-mode-status}`
  - `apps install`
  - `developer core-device {launch-application, list-processes, uninstall, …}`
  - `developer dvt launch`
  - `developer debugserver {start-server → LLDB connect string, lldb}`
  - `amfi` (Developer Mode)
- `pymobiledevice3 doctor` on this host:
  - Works: Bonjour, **userspace tunnel (pmd-pytcp 0.3.9)**, pairing store.
  - Does not work: usbmux daemon not reachable. Native tunnel: macOS only. tunneld: not running.
- **Caveat:** `auto-mount` downloads Apple DDI files from `raw.githubusercontent.com/doronz88/DeveloperDiskImage` (VERIFIED in `developer_disk_image/repo.py`). That is redistribution of Apple binaries. **Use `mount-personalized` with the DDI from the user's own Xcode instead.**

**danielpaulus/go-ios** (2.4k stars, **MIT**, v1.3.2 from 2026-08-11), CLAIMED from its README:
- `ios tunnel start` (sudo; a `--userspace-port` option exists), `image auto|mount`, `install`, `launch`, `debug` (LLDB), XCTest/WDA runner. Used commercially, per its README.

**jkcoxson/idevice** (614 stars, **MIT**, Rust, v0.1.68 from 2026-09-15), CLAIMED:
- Embeddable library with `core_device_proxy` (tunnel), `debug_proxy`, `dvt`, `installation_proxy` and `mobile_image_mounter`.
- The API is unstable until 0.2.0. Used by StikDebug and CrossCode.

**LLDB on Linux:** **UNKNOWN on this host.** The Swift 6.2.4 `lldb` needs `libpython3.12`, and no distribution lldb is installed. Whether Linux LLDB with `platform remote-ios` and gdb-remote can debug on-device was not tested. xtool #44 comments report "unable to locate SDK" problems.

---

## 5. Apple SDK acquisition and the license problem

**Agreement text (VERIFIED):**
- Source: the public PDF at https://www.apple.com/legal/sla/docs/xcode.pdf, "Xcode and Apple SDKs Agreement", footer **EA2002, 06/08/2026**, 16 pages. I extracted the text locally.
- The opening "Important Note" says use of the Apple Software is "authorized only for execution on an Apple-branded product running macOS". Any other download or use is described as unauthorized and a breach.
- **§2.2.A (permitted uses):** the license is to install a reasonable number of copies **on Apple-branded computers** you own or control. Apple SDKs (other than macOS) may be used only to develop apps for the matching Apple products.
- **§2.5 (copies):** you may not alter the software. It expressly prohibits separately using the Apple SDKs or trying to run any part of the Apple Software on non-Apple-branded hardware.
- **§2.7 (restrictions):** no installing, using or running the Apple Software on any non-Apple-branded computer or device, or enabling others to do so. No making it available over a network, and no uploading, hosting, redistributing or sublicensing it.

**How each project gets the SDK:**

| Project | How it gets the SDK | Handling of the agreement |
|---|---|---|
| xtool | The user downloads `Xcode.xip` with an Apple ID. `xtool sdk install` uses libunxip, or a local `Xcode.app` | Docs mention accepting "the license agreement" when downloading. **Silent on the Apple-hardware restriction** |
| x86sim/xtool | Same as xtool. x86sim's own tooling also downloads simulator runtimes from Apple, per x86sim's README | Same |
| xcross | The user downloads `Xcode.xip`; xcodereleases.com is linked. Extraction is pure Dart | Says not to redistribute the extracted SDK. CI downloads a `.xip` on Linux and Windows runners and caches the extracted SDK in GitHub Actions. That conflicts with §2.7's hosting clause and with the hardware clause |
| pymobiledevice3 | `mounter auto-mount` pulls DDIs from a third-party GitHub repository | Redistribution of Apple binaries is done by that repository |
| xtool PR #443 (open) | Would download files from Apple's public restore image to emulate ADI locally | Same class of issue |

**Implications for us:**
- Any Linux build of an iOS app that uses Apple's SDK is outside what the agreement authorizes. "The user supplies the `.xip`" shifts the act to the user but does not cure it.
- **Our toolchain must never download, bundle, cache or host the SDK, DDI or runtimes,** and should make the user's responsibility explicit. **This needs a legal decision, not an engineering one.**
- The open-source parts (Swift, LLVM, the Swift SDK bundle format, signers, device protocols) are unencumbered by this agreement.

---

## 6. License matrix (VERIFIED from `gh` and the license files)

| Component | License | Safe to link into a permissive (MIT/Apache) toolchain? |
|---|---|---|
| xtool (+ xtool-core, SwiftyMobileDevice, darwin-tools-linux-llvm, OpenAppleMacros) | MIT | ✅ |
| x86sim/xtool | MIT | ✅ |
| swift-rcodesign (xtool-org) | **No license file** | ⚠️ Ask upstream, or rebuild our own FFI over apple-codesign |
| apple-codesign / rcodesign | MPL-2.0 | ✅ File-level copyleft. Fine as a library; publish changes to MPL files |
| zsign | MIT | ✅ |
| ldid (Procursus) | AGPL-3.0 | ❌ Link. ✅ Subprocess |
| xcross | AGPL-3.0, with LGPL-2.0 ADI code | ❌ Link or copy. ✅ Subprocess |
| pymobiledevice3 | GPL-3.0-or-later | ❌ Import into non-GPL code. ✅ Subprocess |
| libimobiledevice, glue, libplist, libtatsu | LGPL-2.1 | ✅ Dynamic linking. Static linking needs relink provisions |
| usbmuxd | GPL-2.0 | ✅ Separate daemon |
| go-ios, idevice | MIT | ✅ |
| unxip | LGPL-3.0 | ⚠️ xtool links it statically. That is OK when full source is provided, but needs notices and relinkability |
| LLVM, lld, clang, Swift | Apache-2.0 WITH LLVM-exception | ✅ |
| cctools-port / ld64 | APSL-2.0 (GPL-incompatible per the FSF) | ✅ Separate executable. ❌ Mixing into GPL code |
| apple-libtapi | NCSA | ✅ |
| osxcross | GPL-2.0 | Scripts only. Not needed |
| Apple Xcode, SDKs, DDI | Apple proprietary (EA2002) | ❌ Never redistribute. Use is restricted (§5) |

**Combination notes:**
- An MIT or Apache core can call GPL and AGPL tools as separate processes.
- Do not statically combine APSL and GPL code.
- MPL-2.0 is compatible with both Apache-2.0 and GPL-family licenses.

---

## 7. Recommendation for our toolchain

### (a) iOS Simulator builds (x86_64)

- **Compiler:** Swift **6.4.x** from swift.org (it must match Xcode 27's Swift), plus LLVM clang 22 or newer.
  - Use the frontend's `-target x86_64-apple-ios17.0-simulator` / `arm64-apple-ios17.0-simulator` (VERIFIED working).
  - Supply a **Swift SDK artifact bundle** built from the user's Xcode.xip, following xtool's `SDKBuilder` layout and `swift-sdk.json` (MIT; reuse or port it).
- **Architecture caution:**
  - x86sim, which runs Apple's real iOS 27 simulator on x86-64 Linux, **translates the simulator's arm64 code** (CLAIMED in its README and ARCHITECTURE.md).
  - xcross builds simulator apps for **arm64 only**.
  - So build **`arm64-apple-ios-simulator` as the primary simulator target**, and `x86_64-apple-ios-simulator` only if the Xcode 27 simulator SDK TBDs still contain x86_64 slices. **UNKNOWN.** Check with `llvm-readtapi` on `iPhoneSimulator.sdk/System/Library/Frameworks/UIKit.framework/UIKit.tbd` once a user-supplied SDK is available.
  - Coordinate this choice with the simulator-runtime audit.
- **Build engine for Xcode fidelity:** **SwiftBuild** (swiftlang/swift-build, the engine behind xcodebuild), which xtool 2.0 uses. Plain SwiftPM is simpler but deviates from Xcode in packaging.

### (b) iOS device arm64 builds

- Same compiler and SDK as (a), target `arm64-apple-ios17.0`.
- Pass **`-isysroot <iPhoneOS.sdk>`** at link time, or `-Xclang-linker -isysroot`, so `LC_BUILD_VERSION.sdk` is the real SDK version and not the deployment target (VERIFIED failure mode; xtool #351).
- Reuse xtool PackLib or SwiftBuild for `.app` assembly, Info.plist, embedding and extensions. Cherry-pick the x86sim and joshuaswarren dylib and appex fixes (MIT).

### (c) Linking

1. **Primary: LLVM `ld64.lld` with the arm64e.x1 patch.** Either:
   - xtool's `darwin-tools-linux-llvm` 1.2.0 (MIT; ships lld, dsymutil, libtool and lipo), or x86sim's 1.2.0-x86sim.1 if watchOS arm64_32 matters; or
   - our own reproducible build of LLVM 23.x plus a cherry-pick of llvm#222721, until LLVM 24 ships.
   - **Do not use the Swift.org toolchain's `ld64.lld`.** It errors on all Apple platforms (VERIFIED).
2. **Keep a `-r` strategy.** Use xtool's trampoline (archive instead of relocatable object), or avoid `-r` in our build graph.
3. **Fallback and fidelity reference: cctools-port** (ld64-957.1 + libtapi 1600 with arm64e.x1). It is APSL-2.0, so ship it as a separate binary. Evaluate it for cases where lld differs, and it is the only real `-r`.
4. **Last resort:** if a stock LLVM must be used, rewrite `arm64e.x1` to `arm64e` in the SDK TBDs at SDK-install time, as xcross does.
5. Add `dsymutil`, `llvm-lipo`, `llvm-libtool-darwin`, `llvm-install-name-tool` and `llvm-otool` from the same LLVM. All are available in LLVM 22 (VERIFIED present).

### (d) Signing and provisioning

- **Signing engine: apple-codesign (rcodesign), MPL-2.0.**
  - VERIFIED on Linux: ad-hoc and certificate signing, entitlements, `_CodeSignature/CodeResources`.
  - Prefer building our own FFI or CLI from the 0.29.0 crate source (we need Rust 1.92 or newer) over taking xtool's unlicensed `swift-rcodesign` wrapper.
  - Watch that upstream has made no release since 2024-11.
- **Alternatives:** zsign (MIT) is a fast re-signer, but it requires real Apple WWDR certificates and reports failure with exit code 0, so check its output. ldid (AGPL) only for inspection, as a subprocess.
- **Provisioning: port or reuse xtool `XKit` (MIT).**
  - **Default to the App Store Connect API key** (official API, paid program; lacks App Groups).
  - Offer Apple ID login only as an explicit opt-in, with the risks spelled out: private GrandSlam protocol, a third-party anisette server or ADI emulation that downloads Apple binaries, account-lockout warnings in both projects, and 7-day free profiles.

### (e) Device install, launch and debug from Linux

- **USB transport:** the system `usbmuxd` (GPL) daemon. On WSL2 it needs usbipd-win passthrough, and xtool's docs describe a muxError workaround.
- **iOS 17+:** use **pymobiledevice3 as a subprocess** (GPL-3.0; most complete; VERIFIED CLI):
  - `remote tunneld` or `lockdown start-tunnel` (root), or its userspace tunnel (doctor shows `pmd-pytcp` available);
  - `mounter mount-personalized` with the DDI extracted from the **user's own** Xcode, **not** `auto-mount`;
  - `apps install`, `developer core-device launch-application`, and `developer debugserver start-server` for LLDB.
- **MIT alternatives** if we want to embed instead: **go-ios** (Go) or **idevice** (Rust; unstable API).
- Use libimobiledevice 1.4.0 only for legacy (iOS 16 and older) and basic lockdown, AFC and install. **Do not depend on it for launch or debug** (xtool #44).
- **LLDB:** an open item. Package an LLDB that works on the host (Swift's needs libpython 3.12 here) and test `gdb-remote` against `debugserver` through the tunnel. **UNKNOWN today.**

### Main blockers (ranked)

1. **Legal:** EA2002 §2.2.A, §2.5 and §2.7 restrict Xcode and SDK use to Apple-branded hardware and forbid hosting or redistributing it. Every Linux approach depends on the user's Xcode.xip. DDI and restore-image downloads by helper tools add redistribution risk. **This needs a legal decision.**
2. **Swift 6.4 is required for the Xcode 27 SDK.** Our environment has 6.2.4. VERIFIED: xtool main, the x86sim fork and xcross's SDK install all need 6.4.
3. **No released LLVM links Xcode 27 TBDs (arm64e.x1).** We must ship a patched lld (or TBD rewriting) until LLVM 24. The Swift.org lld is unusable for Apple targets.
4. **lld gaps and fidelity:** no `-r`; behavior differs from ld64 and ld-prime; arm64_32 chained fixups need a patch for watchOS; `LC_BUILD_VERSION` needs `-isysroot`.
5. **Apple's closed build tools have no Linux equivalent:** actool, ibtool, App Intents metadata, the Metal compiler, and Apple's macro plugins.
   - Current workarounds: wrappers or omissions (xtool), Metal through Wine (xtool 2.0), a reimplemented Assets.car with known App Store Connect validation problems (xcross #191), and OpenAppleMacros.
   - These are the largest remaining gaps against "faithful to Xcode".
6. **Provisioning without a paid account** depends on private Apple APIs and anisette.
7. **iOS 17+ device access** requires tunnels (root for a TUN interface, or a userspace stack), Developer Mode, and a personalized DDI that needs Apple's TSS server online.
8. **Simulator architecture:** the current simulator runtime appears to be arm64 (CLAIMED by x86sim), so x86_64 simulator builds may not match what actually runs. Verify against the SDK and runtime.

---

## Appendix A: commands and environment (all inside `wsl.exe -d kali-linux`)

```bash
# clones
mkdir -p /root/audit/compile && cd /root/audit/compile
git clone https://github.com/xtool-org/xtool xtool
git clone https://github.com/arxdeus/xcross xcross
git clone https://github.com/x86sim/xtool x86sim-xtool
git -C x86sim-xtool remote add upstream https://github.com/xtool-org/xtool
git -C x86sim-xtool remote add jw https://github.com/joshuaswarren/xtool
git clone --depth 20 https://github.com/ProcursusTeam/ldid ldid
git clone --depth 20 https://github.com/zhlynn/zsign zsign
git clone --depth 1  https://github.com/indygreg/apple-platform-rs apple-platform-rs

# libimobiledevice headers without installing (dpkg -x only)
apt-get download libimobiledevice-dev libplist-dev libusbmuxd-dev libimobiledevice-glue-dev \
  libimobiledevice-1.0-6 libimobiledevice-glue-1.0-0 libplist-2.0-4 libusbmuxd-2.0-7
for f in *.deb; do dpkg -x "$f" /root/audit/compile/sysroot; done   # then .pc prefix rewritten to the sysroot
export PKG_CONFIG_PATH=/root/audit/compile/sysroot/usr/lib/x86_64-linux-gnu/pkgconfig
export LD_LIBRARY_PATH=/opt/libxml2/lib:/root/audit/compile/sysroot/usr/lib/x86_64-linux-gnu

# xtool main (fails on Swift 6.2.4)
cd xtool && swift build -c debug --product xtool -j 20
#  -> Sources/XToolSupport/XTool.swift:62:48: error: 'async' call cannot occur in a defer body
# xtool 1.24.0 (succeeds)
git worktree add ../xtool-1.24.0 1.24.0 && cd ../xtool-1.24.0
XTOOL_VERSION=1.24.0 swift build -c debug --product xtool -j 20
#  -> Build of product 'xtool' complete! (137.78s)
# x86sim fork, omarchy-platforms (fails on Swift 6.2.4)
git -C x86sim-xtool worktree add ../x86sim-xtool-platforms origin/omarchy-platforms
#  -> XTool.swift:63:48: error: 'async' call cannot occur in a defer body

# xcross
curl -fsSL -o dartsdk.zip https://storage.googleapis.com/dart-archive/channels/stable/release/latest/sdk/dartsdk-linux-x64-release.zip
#  sha256 0cd47a07ebb8dc45d97ad8451448c08db545441005b4592773441e58640acd61 (matches the .sha256sum sidecar), Dart 3.14.2
cd xcross && dart pub get && cd packages/xcross && \
  dart run -DXCROSS_VERSION=audit-260b923 -DXCROSS_RELEASED=false -DXCROSS_BUNDLE_MACROS=false tool/build_xcross.dart
#  -> real 0m32s; build/cli/linux_x64/bundle/bin/xcross

# signers
make -C ldid                     # -> ldid v2.1.5-procursus8
make -C zsign/build/linux        # -> zsign/bin/zsign

# pymobiledevice3
python3 -m venv venv-pmd3 && venv-pmd3/bin/pip install pymobiledevice3   # 11.69.1
```

**Key output excerpts (trimmed):**

```text
$ ld64.lld -arch arm64 -platform_version ios 17.0 27.1 -o hello-ios-arm64 hello-ios-arm64.o ./libSystem.tbd   # LLD 22.1.8
exit=0   ->  LC_BUILD_VERSION platform ios  sdk 27.1  minos 17.0
$ ld64.lld -arch x86_64 -platform_version ios-simulator 17.0 27.1 ...      ->  platform iossimulator sdk 27.1 minos 17.0
$ clang -target arm64-apple-ios17.0 -fuse-ld=lld -nostdlib hello.c ./libSystem.tbd   ->  sdk 17.0  minos 17.0
$ ld64.lld ... -r -o ab.o a.o b.o
ld64.lld: warning: Option `-r' is not yet implemented. Stay tuned...
$ ld64.lld ... ./libX1.tbd     (targets: [ arm64-ios, arm64e-ios, arm64e.x1-ios ])
ld64.lld: error: could not load TAPI file at ./libX1.tbd: malformed file ... error: unknown architecture
$ /opt/swift-6.2.4/usr/bin/ld64.lld --version  ->  LLD 17.0.0 (https://github.com/swiftlang/llvm-project.git 8f0d2ca9...)
$ /opt/swift-6.2.4/usr/bin/ld64.lld -arch arm64 -platform_version ios 17.0 27.1 ...
ld64.lld: error: This version of lld does not support linking for platform iOS
   (same for "iOS Simulator" and "macOS")
$ swiftc -target arm64-apple-ios17.0 c.swift
<unknown>:0: error: unable to load standard library for target 'arm64-apple-ios17.0'

$ ./rcs Hello3.app ent.plist          # librcodesign_ffi.a from xtool's RCodesignBinary.artifactbundle
rcodesign_sign(Hello3.app) -> 0
read_entitlements -> 0, 305 bytes
$ ldid -h Hello3.app/Hello  ->  CodeDirectory v=20400 size=746 flags=0x2(adhoc) hashes=13+7; Hash type=sha256
$ ./rcs2 Hello4.app c.der k8.pem      # self-signed TEST cert
cert sign -> 0   ;  Authority=Apple Development: TEST ONLY (TEST000000) ; CMS blob present: True
$ zsign -a -e ent.plist Hello.app  ->  Signed OK!  (CodeDirectory flags=0x2(adhoc))
$ zsign -k t.p12 -p test -m test.mobileprovision Hello2.app
>>> Unknown issuer hash 0x18f2e441! No embedded WWDR intermediate matches ... >>> Signed Failed!

$ pymobiledevice3 doctor
Host — this works:  Bonjour discovery; Tunnel (userspace) pmd-pytcp 0.3.9; Pairing
Host — this does not: usbmux daemon not reachable
Host — not available here: Tunnel (native) macOS only; Tunnel (tunneld) not running
```

## Appendix B: artifacts left in WSL

| Path | Contents |
|---|---|
| `/root/audit/compile/xtool` | Clone of xtool main, plus a failed build log in `../xtool-build.log` |
| `/root/audit/compile/xtool-1.24.0/.build/debug/xtool` | Working xtool 1.24.0 binary. Needs the `LD_LIBRARY_PATH` above |
| `/root/audit/compile/x86sim-xtool`, `x86sim-xtool-platforms` | Fork clone and worktree; build log in `../fork-build.log` |
| `/root/audit/compile/xcross/packages/xcross/build/cli/linux_x64/bundle/` | Working xcross build |
| `/root/audit/compile/lldtest/` | Linker, Swift and signing experiments: `lldtest.sh` outputs, `sign/` with `rcs.c` and `rcs2.c` |
| `/root/audit/compile/ldid/ldid`, `/root/audit/compile/zsign/bin/zsign` | Signer binaries |
| `/root/audit/compile/venv-pmd3` | pymobiledevice3 venv |
| `/root/audit/compile/legal/xcode.txt` | Text extracted from Apple's public agreement PDF (EA2002) |
