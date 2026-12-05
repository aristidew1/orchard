# Simulation / runtime audit: x86sim, Darling, isim

Author role: Darwin Compatibility Engineer. Date: 2026-12-05. Scope: the **simulation/runtime** side of an
open-source iOS build+simulation environment on Linux x86-64 that should be as faithful as possible to Xcode + iOS
Simulator.

Labels used throughout:

- **VERIFIED**: I ran it or read it in the source myself today; the command and output are given.
- **CLAIMED**: stated in the project's README/docs/issues/release notes; I did not reproduce it.
- **UNKNOWN**: neither verified nor credibly claimed; needs work to settle.

## 0. Method and environment

- GitHub state read with authenticated `gh` (`gh api repos/...`, `gh release list/view`, `gh issue list`,
  `gh pr list --state all`, `gh run list`).
- Shallow clones in WSL (`kali-linux`, kernel `6.18.58.1-microsoft-standard-WSL2`, glibc 2.43, 20 threads,
  Intel Core Ultra 7 255HX, 15 GB RAM, systemd as PID 1, clang/lld 22.1.8, cmake 4.3.4, ninja 1.13.2, Swift 6.2.4):
  - `/root/audit/x86sim` (`--depth 1`, HEAD `0387084b`, 2026-12-05), submodules `external/dynarmic` and
    `external/metal2vulkan` fetched over HTTPS (the repo's `.gitmodules` uses SSH URLs). `external/darling` was **not**
    fetched or built (constraint: no Darling build).
  - `/root/audit/darling` (`--depth 1`, no submodules, HEAD `57ba2a9b`, 2026-12-04).
  - `/root/audit/isim-upstream` (`--depth 50`, HEAD `a9d8a1b8`). The local fork's `origin` is
    `https://github.com/aristidew1/isim` (not kolabs-dev), so per the brief I cloned upstream fresh and did **not**
    fetch into `/root/Project/isim`. The fork was only read (and one already-built sample app was run with
    `ISIM_DATA=/root/audit/isim-data`, so no state was written into the fork).
- Nothing from Apple was downloaded. No account, login, push or repo creation. No `apt install`: two distro packages
  were only *downloaded and extracted* into `/root/audit` (`apt-get download` + `dpkg-deb -x`): Boost 1.90 headers
  (needed by dynarmic) and `mesa-vulkan-drivers` (to look for Mesa dzn). A Rust toolchain was installed self-contained
  in `/root/audit/rust` (`RUSTUP_HOME`/`CARGO_HOME` there, `--no-modify-path`).
- Note for anyone re-running: `wsl.exe -- bash -lc '...'` expands `$VAR` / `$(...)` in an outer shell whose cwd is
  the Windows directory; every result below that depends on variables was produced from script files, not inline.

Disk used by this audit in `/root/audit` (deletable): `x86sim` 578M, `darling` 190M, `isim-upstream` 150M,
`rust` 823M, `target-mtlvk` 1.2G, `target-launcher` 790M, `build-arm64jit` 77M, `boost` 198M, `mesa` 151M.

---

## Executive summary

| | x86sim | Darling | isim (kolabs-dev) |
|---|---|---|---|
| What it is | Runs **Apple's real arm64 iOS/tvOS/watchOS/visionOS 27 simulator runtimes, unmodified**, on x86-64 Linux: Darling fork (Mach-O loader, XNU syscalls, darlingserver Mach IPC) + dynarmic arm64→x86-64 JIT/AOT + Metal→Vulkan (metal2vulkan) + stand-ins for CoreSimulator/Mac host | macOS userland compatibility layer (Mach-O loader, darlingserver userspace "kernel", Apple OSS libSystem/XNU parts, clean-room frameworks: Foundation, AppKit via Cocotron, initial Metal-on-Vulkan) | **Clean-room** iOS SDK + simulator: own Mach-O loader in a Linux ELF host, own libSystem/libobjc host tables, Swift runtime built from swift.org sources, own Foundation/UIKit/SwiftUI/CoreGraphics (cairo/pango), Metal on the CPU |
| Fidelity ceiling | Highest possible (Apple's own UIKit, SwiftUI, SpringBoard, Safari, dyld_sim, libobjc) | n/a for iOS (macOS only; CoreSimulator is stubs) | Bounded by re-implementation quality (SwiftUI is isim's own; non-SF fonts; no Xcode reference screenshots) |
| Apple binaries required | **Yes**: iOS runtime (~8 GB from Apple's catalogue, decrypted with Apple's key), and `SimulatorHID.framework` + `CoreSimulatorBridge` from **Xcode.xip (Apple ID)** — phones have no input without them (VERIFIED: x86sim's own `check`) | No (but Apple apps run inside it are Apple-licensed) | **No** (self-authored SDK; VERIFIED 0 Apple copyright headers in `sdk-src`) |
| Legal usability off Apple hardware | **Not usable in compliance with Apple's Xcode and Apple SDKs Agreement** (Apple-branded hardware only) | OK (GPL-3; APSL-2.0 parts raise a GPL-compatibility question) | OK (Apache-2.0) |
| License | GPL-3.0-or-later (mtlvk: GPL-2.0+ OR LGPL-3.0+) | GPL-3.0 (+ APSL-2.0, BSD, MIT parts) | Apache-2.0 |
| Activity | Born 2026-10-28; v0.11.0 on 2026-12-04; 32 releases since 2026-11-09; 1 dominant author (2071 commits) | Since 2012; v0.1.20260608; ~1,100 PRs merged since June 2026 (heavily agent-assisted); CI badly backlogged | Born 2026-10-05; v0.36.0 on 2026-11-10; **no commit since** (25 days); 1 dominant author (789 commits) |
| Built here | Partly: `libarm64jit.so` (33 s), `mtlvk` (108 s), `x86sim` CLI/hub (170 s) all built OK; Darling not built; nothing booted (no Apple runtime by design) | Not built (by design) | Not rebuilt; existing fork build ran a SwiftUI sample headless and produced a correct screenshot |
| WSL2 | Third-party report: runs on WSL2 kernel 6.18 with CPU (llvmpipe) rendering, XCUITest passing (issue #94) | Open, inconclusive issue #2279; darlingserver needs no LKM | Runs on WSL2 (VERIFIED headless today) |

**Recommendation in one line:** keep **isim (our fork)** as the product base — it is the only one that is both
legally shippable and already runs SwiftUI/UIKit apps on Linux — and borrow from x86sim its *methods and permissive
pieces* (metal2vulkan under LGPL-3.0, the out-of-process GPU server design, the Mac-referenced parity suites, the
agent/MCP/simctl surface), not its Apple-runtime approach. Details in section 6.

---

## 1. x86sim — https://github.com/x86sim/x86sim

### 1.1 Repo facts (VERIFIED, `gh api repos/x86sim/x86sim`, `gh release list`)

| | |
|---|---|
| Description | "Run Apple's iOS Simulator on a regular Linux PC, no Mac required. Boots the real iOS 27 simulator by translating it on the fly, with graphics on your GPU." |
| Stars / forks | 234 / 23 |
| Created / last push | 2026-10-28 / 2026-12-05T09:20Z (merge of PR #203) |
| Latest release | **v0.11.0**, 2026-12-04 (`x86sim-0.11.0-x86_64.AppImage`, 266,766,840 bytes, + zsync, SHA256SUMS). 32 releases in total since 2026-11-09 (first ones named "x86Code v0.1.0-pre1/pre2"); 15 of them between 2026-11-23 (v0.5.3) and 2026-12-04 |
| License | GPL-3.0 (README: GPL-3.0-or-later). NOTICE: `linux/mtlvk` is GPL-2.0-or-later OR LGPL-3.0-or-later |
| Language | Rust (hub/CLI ≈125k lines), C/ObjC in-simulator shims (`host/`, ≈22k), C++ JIT host (`linux/arm64jit`, ≈12k), Rust mtlvk (≈5k) |
| Contributors | designgears 2071 commits; next is 5. Branch names `t3/...`, `.claude/`, `AGENTS.md`, `CLAUDE.md`: agent-driven development |
| Issues | 47 issues total, **0 open** (closed fast, mostly by the author); 151 merged PRs |
| CI | `ci.yml` → `build.yml`: builds Darling+arm64host, arm64jit, mtlvk, launcher, lavapipe and packs the AppImage on ubuntu-24.04; **no device is booted in CI** ("nothing from Apple is present or downloaded"). Last 15 runs: success (2 cancelled by concurrency) |
| Forks it depends on | `x86sim/darling` (fork of darlinghq/darling, branch `x86sim`, **181 commits ahead, 135 behind** upstream master), `x86sim/dynarmic` (fork of azahar-emu/dynarmic, 0BSD), `x86sim/metal2vulkan` (fork of steelbrain/metal2vulkan, GPL-2.0+ OR LGPL-3.0+) |

### 1.2 What it is, precisely

x86sim **runs Apple's real simulator runtime binaries**; it does **not** re-implement UIKit/SwiftUI. VERIFIED from
`docs/ARCHITECTURE.md`, `docs/WORKAROUNDS.md`, source and its own host check:

- **How it gets the runtime.** `tools/launcher/core/src/runtimefetch.rs`: reads Xcode's public download catalogue
  (`devimages-cdn ... index2.dvtdownloadableindex`), asks Apple's MobileAsset service (gdmf) for the asset, which
  returns an `updates.cdn-apple.com` URL to an **encrypted Apple Archive (AEA)** plus its decryption key; downloads it
  with curl, decrypts with `ipsw fw aea -b <ArchiveDecryptionKey>`, unpacks the Apple Archive and the APFS image with
  7-Zip, then repairs symlinks. Default runtime: iOS 27.2 (24B8117), arm64 only (~8 GB download, ~23 GB unpacked).
  No Apple ID is needed for the runtime.
- **Apple parts from Xcode.xip (Apple ID).** `applesim.rs` REQUIRED list: `SimulatorHID.framework`,
  `usr/libexec/CoreSimulatorBridge`, `com.apple.CoreSimulator.bridge.plist`, per platform. `account.rs` implements
  Apple's web sign-in (idmsa.apple.com) and downloads Xcode.xip from download.developer.apple.com. XCTest frameworks,
  XCTRunner, device types and the iPhone Duo 3D model also come from Xcode.xip. The built CLI's `check` on this machine
  says: "Phones need Apple's SimulatorHID and CoreSimulatorBridge from Xcode.xip (a free Apple ID)".
- **Mach-O loader / Darwin kernel.** Darling's `mldr` (Mach-O loader), XNU syscall + Mach trap emulation
  (`libsystem_kernel` in darling-xnu), `darlingserver` (Mach IPC, tasks/threads, VM, memfd-backed shared memory).
  x86sim's fork adds what the iOS sim runtime needs beyond Darling's macOS target: workloops, cooperative thread pools,
  ulock, Mach memory entries, guarded fds, getattrlist/fsctl/chflags, PF_ROUTE, csops, `mach_msg2`, statfs reporting
  `apfs`, BSD flags in xattrs, etc. One Darling container (prefix) per device.
- **arm64 code.** When `mldr` meets an arm64-only Mach-O it re-execs `arm64host` (x86_64 Mach-O) which loads the ELF
  `libarm64jit.so` via Darling's elfcalls; **dynarmic runs Apple's arm64 `dyld_sim` and every runtime process**, while
  `libsystem_kernel`/`platform`/`pthread` stay native x86 Darling libraries crossed through an `svc` thunk boundary
  (arm64 ↔ SysV argument marshalling). Tiers: A64 interpreter → JIT; persistent JIT cache; ranked **AOT image**
  pre-translated from the dyld shared cache (keyed by dyld-cache UUID, codegen version and host CPU features). Inline
  x86 `objc_msgSend` cache probe. GDB remote stub for LLDB and a perf_event sampler live in the JIT.
- **ObjC/Swift runtimes, UIKit, SwiftUI.** Apple's own, from the runtime's dyld shared cache, translated.
- **Mach IPC / XPC.** Apple's libxpc/launchd_sim inside the container on darlingserver Mach IPC. `host/simhost` plays
  CoreSimulator's side of the launchd_sim handshake (bootstrap port, MIG 708, holding tank; MIG 700 for tvOS/watchOS).
  Sim-to-host XPC services are re-implemented as simulator-side jobs (`metalhostd`, `iosurfaced`, `fpsim2host`,
  `netconfig`, `openurl`...). Cross-container Mach is not possible (watch pairing tunnels ids_simd MIG over a Unix
  socket).
- **Graphics.** Apple's `MTLSimImplementation` is loaded by `host/metalhostd` with a Metal device implemented by
  `vkmtl.m`, which forwards objects/command buffers over a Unix socket (VKMTL protocol) to native `linux/mtlvk`
  (Rust, `ash`) running them on **Vulkan via metal2vulkan** (Metal API on Vulkan + **AIR → SPIR-V**). Buffers are
  zero-copy: darlingserver memfds passed with `SCM_RIGHTS`, imported with `VK_EXT_external_memory_host` (NVIDIA) or
  `/dev/udmabuf` dma-buf (AMD), else mirrored. CoreAnimation's render server, wallpaper and apps use it by default.
  Fallbacks: bundled **lavapipe** (CPU Vulkan) or `X86SIM_METAL=0` (CoreAnimation software path; not for visionOS).
- **Display / input.** A replacement `SimFramebuffer.framework` (`host/simfb`) copies each present into a shared-memory
  ring; the hub (`x86sim serve`) streams it as H.264/JPEG over WebSocket to a browser page (Dioxus/WASM). Input goes
  through **Apple's own SimulatorHID.framework** fed Indigo messages by `host/indigohid`. Audio via an in-process HAL
  stand-in (`libsimaudio`) → PipeWire.

### 1.3 VERIFIED (commands and outputs)

1. Repo layout and docs read: `docs/ARCHITECTURE.md` (512 lines), `WORKAROUNDS.md`, `PARITY.md`, `LINUX-BUILD.md`,
   `DEVELOPMENT.md`, `RELEASE.md`, `NOTICE`, `runtimefetch.rs`, `applesim.rs`, `account.rs`, `linux/arm64jit/*`.
2. **libarm64jit builds on this WSL2 box** (needs Boost headers; first attempt failed with
   `Could NOT find Boost (missing: Boost_INCLUDE_DIR)`):
   ```
   cmake -S x86sim/linux/arm64jit -B build-arm64jit -G Ninja -DCMAKE_BUILD_TYPE=Release \
     -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DBoost_INCLUDE_DIR=/root/audit/boost/root/usr/include
   ninja -C build-arm64jit -j18 arm64jit a64hugecopy
   -> ninja exit=0, 8 warnings, elapsed 33s
   libarm64jit.so 9,862,480 bytes, ELF64 DYN x86-64; deps only libm/libc (libstdc++ static)
   exports a64_host_main, a64_tramp_entry, a64_ncall, x86sim_a64_key_scheme, Dynarmic::A64::...
   ```
   It cannot be exercised without Darling's `arm64host`/elfcalls and an Apple runtime.
3. **mtlvk builds** with stable Rust (rustc 1.100.1; metal2vulkan's own tree pins nightly-2026-11-03, but mtlvk
   builds with stable): `cargo build --release` → exit 0 in 108 s, binary 129.7 MB (debug info). Run without a Vulkan
   driver:
   ```
   mtlvk --list-gpus  -> mtlvk: Vulkan instance: vkCreateInstance failed: Unable to find a Vulkan driver (exit 1)
   mtlvk selftest     -> mtlvk: no Vulkan device: ... Unable to find a Vulkan driver (exit 1)
   ```
4. **x86sim CLI/hub builds**: `tools/launcher` `cargo build --release` → exit 0 in 170 s, 56 MB. Its host check on
   this machine (HOME confined to /root/audit):
   ```
   ok   Processor: Intel(R) Core(TM) Ultra 7 255HX, 20 threads
   ok   Linux kernel: 6.18.58.1-microsoft-standard-WSL2
   ok   Memory: 15 GB
   warn Graphics (Vulkan): no Vulkan driver ... Without it devices draw on the CPU
   FAIL Programs: missing: ipsw, 7z
   ok   Resource limits: systemd user manager
   FAIL Apple's simulator parts (SimulatorHID, CoreSimulatorBridge) are not set up: x86sim dev setup sdk --xip <Xcode.xip>
   FAIL Darling: not installed yet
   ok   User namespaces: available
   FAIL Runtimes: none installed
   not ready: fix the FAIL lines first
   ```
   I stopped here on purpose: the remaining steps download Apple software (runtime, Xcode.xip) or build/install
   Darling (≈26k ninja targets, setuid-root binary in system mode).
5. **The x86sim build path is Linux-only** (`LINUX-BUILD.md` audit + the Makefile): `make sdks` fetches a MacOSX SDK
   from Apple's CDN and builds a substitute iPhoneSimulator.sdk *from the runtime*; simulator-side Mach-O shims are
   built with clang + ld64.lld. (Read, not run: it would download Apple content.)
6. **No Apple binaries are committed.** Committed Mach-O files under `host/*/arm64*` are recorded as linked by `lld`
   (x86sim's own audit; I spot-listed `host/simfb/arm64/SimFramebuffer.framework`). CI states nothing from Apple is
   present on the runner.
7. **CI does not boot devices**; parity and boot claims are checked by hand on the author's machines and a Mac mini
   (`ref-mac.sh`), per `PARITY.md` and `ci.yml` comments.

### 1.4 CLAIMED, not verified by me

- Boots iOS 27.2 to the home screen in ≈16 s on an iPhone 18 Pro profile, even without an AOT cache (2026-11-25).
- 85 device models; iPhone, iPad, Apple TV, Apple Watch, Vision Pro; several devices at once.
- `sdkcov` (one app exercising every public framework of the 27.2 SDK) gave PASS/SKIP/FAIL identical to Apple's
  simulator on a Mac mini on all four platforms (iOS 248/18/0, tvOS 203/7/0, watchOS 143/5/0, visionOS 208/11/0,
  2026-11-15); `webcov` 261 web-platform checks; XCTestDemo 14/14 = Apple.
- mtlprobe 48/49 Metal checks pass on a phone.
- Toolchains for Swift/SwiftUI, ObjC, React Native/Expo, Flutter, KMP, .NET, Rust (Tauri/Dioxus/Bevy), Godot, Unity
  build on Linux and run (`x86sim dev`, derived from omarchy-apple-dev, uses the iOS SDK from Xcode.xip).
- LLDB with Swift values through the JIT's GDB stub; CPU profiler; Web Inspector via the runtime's webinspectord;
  103 MCP tools; device pool for agents; GitHub Action for CI.
- WSL2: a third party (issue #94, Ubuntu 26.04.1 on WSL2, x86Sim 0.7.5, CPU/llvmpipe rendering) ran iOS 27.2 and
  passed XCUITest; the original failure was a non-symlinked `RuntimeRoot`, not WSL. The maintainer reproduced in a VM
  with the WSL2 kernel `6.18.58.1-microsoft-standard-WSL2` — the same kernel as this machine.

### 1.5 Broken / missing (from its own docs, CLAIMED)

App Store (FairPlay) apps; Instruments other than Time Profiler (no Allocations/Leaks/memory graph/view debugger);
no sandboxing (dummy sandbox extensions); no camera/accelerometer/Pencil/external displays/CarPlay; watch↔phone pairing
only via a tunnel; IOSurfaces are plain shared memory (no GPU-private/compressed surfaces); VRAM render-target
shortcut breaks CPU writes after creation; network state snapshot only at boot; Bonjour not on the LAN; FoundationModels
needs a Mac relay; memory heavy (a few hundred MB per process under the JIT, own jetsam stand-in). The software is
five weeks old and essentially single-author.

### 1.6 Notable issues / PRs

- #94 (WSL2 XCUITest, see above), #166 (TASK_DYLD_INFO reported the x86-64 Darling dyld to arm64 processes),
  #165 (dual-stack bind semantics), #144 (`hw.model` sysctl), #197/#200 (mtlvk VRAM render targets not sampleable),
  #198 (darlingserver reply latency), #181/#190 (single binary, dev toolchain ported from Python to Rust).
- External contributors are few (codex-driven PRs #194/#195 from `at-tech-projects`).

### 1.7 License and legal

- Code: GPL-3.0-or-later; Darling GPL-3.0 with APSL-2.0/BSD/MIT parts; dynarmic 0BSD; metal2vulkan GPL-2.0+ OR
  LGPL-3.0+; astcenc Apache-2.0; lzfse BSD-3; 7-Zip LGPL-2.1+ with unRAR restriction.
- **Requires Apple proprietary binaries at run time** (runtime + Xcode.xip parts) but never redistributes them; each
  user downloads them, and derived AOT images/caches stay on the user's machine.
- **Legal implication (not legal advice; get counsel):** the simulator runtimes, SimulatorHID, CoreSimulatorBridge,
  XCTest frameworks and SDK are Xcode components under the *Xcode and Apple SDKs Agreement*, which licenses their use
  on Apple-branded computers (running macOS). Running them on a generic x86-64 Linux PC is outside that grant for every
  user, regardless of who downloads them; the Apple ID sign-in also involves accepting Apple's developer terms. The
  runtime is obtained by decrypting an AEA archive with a key from Apple's MobileAsset service: no DRM is "broken",
  but using Apple's key outside the licensed context is the kind of fact counsel should look at under anti-circumvention
  rules. For an organisation, shipping or recommending x86sim-based workflows means building on systematic licence
  breach. **x86sim is therefore not a viable legal base for our product**, however impressive technically.

---

## 2. Darling — https://github.com/darlinghq/darling

### 2.1 Repo facts (VERIFIED)

| | |
|---|---|
| Description | "Darwin/macOS emulation layer for Linux" |
| Stars / forks | 13,927 / 589 |
| Created / last push | 2012-12-09 / 2026-12-04T22:07Z |
| Latest release | **v0.1.20260608** (2026-06-09; assets `darling-source.tar.xz`, `debs_20260608.zip`); previous v0.1.20260222, v0.1.20251023 |
| License | GPL-3.0 (submodules vary: XNU/libc etc. APSL-2.0, Cocotron MIT, darling-swift Apache-2.0; darling-metal and darlingserver show no SPDX on GitHub) |
| Open issues | 421 |
| Activity | **1,113 PRs merged since the June release** (PR numbers ~#1760 → #3051); recent work: QuickDraw/Carbon/HIToolbox, UIFoundation, ImageIO, PipeWire, PowerPC slice (#3048), i386-on-aarch64 via FEXCore (open #2997-#3029), CoreSimulator minimal classes (#3017), "Fixes to run Xcode 10.0" (open #3038). Label "Agentic" exists; AGENTS.md is a 478-line clean-room policy for AI contributors |
| CI | "Darling CI" (GitHub Actions + approval environment): last 30 master runs = 29 cancelled + 1 in flight; last successful master builds 2026-12-03; many runs waiting 12+ h |

### 2.2 Architecture (VERIFIED from source/READMEs unless noted)

- **Mach-O loading:** `src/startup/mldr` (has WSL1 workarounds: no `MAP_FIXED_NOREPLACE`, no `MAP_GROWSDOWN`), Apple's
  dyld (`src/external/dyld` submodule). Debian packaging now builds the Mach-O side as universal i386/x86_64/arm64
  and a `darling-core-native` per host arch (amd64, arm64).
- **darlingserver:** userspace "kernel server" (like wineserver) that duct-tapes XNU source for Mach IPC, tasks,
  threads (cooperative microthreads), kqueue channels; replaced the old LKM in 2022 (release "darlingserver merge",
  v0.1.20220704). No kernel module needed.
- **Frameworks:** ~114 public + ~132 private framework directories in the main repo; Foundation/CoreFoundation from
  Apple OSS + swift-foundation; AppKit = Cocotron fork; WebKit from apple-oss-distributions; OpenGL/CGL, GLUT;
  Metal = `darling-metal` ("ABI-compatible implementation of Metal ... MetalKit, MPS", built only when Vulkan + LLVM
  are found; `ENABLE_METAL AUTO`). Wayland and X11 support appear in CGL/HIToolbox/launcher code.
- **macOS versions / Swift:** README: CLI tools largely functional, "GUI application support is in active
  development". Issue #2059 (2026-11-13): Swift apps built with current Xcode don't run; Darling has ~6,800 of ~23,000
  Foundation Swift symbols, **no SwiftUI and no Combine**, 241 of ~5,500 AppKit Swift symbols; Swift 6.3.3 runtime work
  in progress. Xcode itself doesn't run (README; #1733 Xcode 10.0, #3038 open).
- **iOS-simulator-related work:** `src/private-frameworks/CoreSimulator` — macOS-side CoreSimulator API, mostly stubs
  (`SimDeviceBootKey*` etc. defined as `(void*)0`) plus minimal `SimServiceContext`, `SimDeviceSet`,
  `SimUsageTracker`, `SimDiskImageManager` (PR #3017, 2026-12-04). `src/frameworks/UIKit` is a 21-file Chameleon-based
  Mac Catalyst (IOSSUPPORT) skeleton. **Upstream Darling cannot run the iOS simulator runtime**; the x86sim fork is the
  only place that does (181 commits ahead).
- **Build requirements (debian/control):** clang, cmake, ninja, bison, flex, libfuse, libudev, linux-headers,
  gcc-multilib/libc6-dev-i386, cairo, GL/EGL/GLU, Wayland, xkbcommon, X11 libs, ffmpeg libs, PulseAudio, dbus, OpenSSL,
  curl, libcap, LLVM, Vulkan, ruby, perl, gperf, unifdef, python3; ~160 submodules (some via git-lfs from
  git-lfs.darlinghq.org). x86sim measured ≈26k ninja targets.

### 2.3 VERIFIED

- Repo facts, release notes, PR/issue lists, CI run states (commands above).
- Code facts quoted in 2.2 (files: `README.md`, `AGENTS.md`, `APP-COMPAT.md`, `CMakeLists.txt` lines 318–363,
  `debian/control`, `src/private-frameworks/CoreSimulator/src/CoreSimulator.m`, `src/frameworks/UIKit/CMakeLists.txt`,
  `src/startup/mldr/mldr.c:1171-1178`, `src/startup/launcher-env.c:41-43`).
- WSL2 prerequisites on this box: `/dev/fuse` present, `overlay` and `fuse` in `/proc/filesystems`,
  `max_user_namespaces=62745`, no AppArmor userns restriction, systemd running.

### 2.4 CLAIMED / UNKNOWN

- CLAIMED: many CLI tools work; GUI apps partially (AppKit via Cocotron, Metal backend "initial").
- UNKNOWN: Darling **upstream** on WSL2 kernel 6.18 — #2279 ("Try run in WSL this Windows 10") is open with only a
  log; but x86sim's Darling fork is reported working on the WSL2 6.18 kernel (x86sim #94), and nothing in darlingserver
  needs a kernel module, so it is plausible. Not verified here (no Darling build).
- UNKNOWN: which macOS version userland Darling reports (derived at build time from darling-xnu; the x86sim fork
  forces `kern.osproductversion = 26.4` for simulator processes).

### 2.5 Broken / missing (CLAIMED in issues)

Modern Swift apps (#2059), Xcode, `.mpkg`, Steam client window black (#2374), focus/input loss after compositor
focus-out (#1804), Swift overlays not built (#2505), lldb problems (#2253), many missing symbols reports.

### 2.6 License / legal

GPL-3.0 core with APSL-2.0 components (XNU in darlingserver/darling-xnu, libc, etc.). The FSF lists APSL-2.0 as
GPL-incompatible, so a GPL-3 binary that links duct-taped APSL code is a compatibility question for counsel (UNKNOWN,
long-standing in Darling). Darling itself ships no Apple proprietary binaries; Apple software run inside it keeps its
own licence. AGENTS.md forbids disassembly of Apple binaries and corecrypto code (clean-room policy).

---

## 3. isim — https://github.com/kolabs-dev/isim (upstream of our fork)

### 3.1 Repo facts (VERIFIED)

| | |
|---|---|
| Description | "An iOS-compatible simulator and toolchain that runs on Linux, with no macOS, VM or remote Mac." |
| Stars / forks | 73 / 10 |
| Created / last push | 2026-10-05 / **2026-11-10T12:34Z** |
| Latest release | **v0.36.0** (2026-11-10; `isim-0.36.0-linux-x86_64.tar.gz`, 136,823,910 bytes) |
| Releases after v0.36.0 | **None.** `git rev-list --count v0.36.0..HEAD` = **0**; `main` HEAD = tag commit `a9d8a1b8` ("Release 0.36.0 (#930)"). Other branches: `fix/454-payment-discount-class`, `release-0.28.0`, `screenshots` |
| License | Apache-2.0 (NOTICE: © 2026 Kevin Oliveira; includes swift-foundation Predicate sources, Apache-2.0 w/ RLE; fonts Adwaita Sans/Mono, OFL; bundles SDL3, HarfBuzz, libc++, Swift licences) |
| Contributors | kevinobruno 789, github-actions[bot] 26, gngeorgiev 2 |
| Open issues / PRs | 45 open issues (mostly the author's own roadmap: AVFoundation, RealityKit, Matter, Metal 4, Swift stdlib, Windows port #491...); **2 open PRs unmerged since 2026-11-07**: #923 (XCTAssert after `await` segfault in `+[NSThread callStackReturnAddresses]`, fixes #917), #924 (Data.WritingOptions file protection, part of #922). **#931** (2026-11-30, invalid module map for a hyphenated SwiftPM C target) has 0 comments |
| CI | `CI` and `Release` workflows; last runs all success (2026-11-08..10, ~15–26 min); nothing since |
| Our fork | `/root/Project/isim`: HEAD `cc0a8963` = v0.36.0 + 4 commits (FORK.md, "Run VieLift (SwiftUI + Kotlin/Native) under isim", a SwiftUI safe-area fix) + uncommitted edits in Foundation/UIKit/runtime/SwiftUI overlays |

**v0.36.0 release notes (what changed vs 0.35.0):** AVFoundation captions (AVCaption...), movies (AVMovie/
AVMutableMovie, fragmented movies), CI for fork PRs, SwiftUI `textSelection`, SF Symbol stand-ins, **SwiftUI built-in
button styles became PrimitiveButtonStyles (ABI break: apps using built-in button styles must be rebuilt)**, scenePhase
at App level, contentOffset pixel-grid fix, full crash backtraces, off-main-thread players. Nothing upstream to merge
after v0.36.0 except the two open PRs above.

### 3.2 Architecture (VERIFIED in source and on built binaries)

- **Binary format of apps it builds:** x86_64 **Mach-O**, `MH_EXECUTE`, flags `NOUNDEFS DYLDLINK TWOLEVEL PIE`,
  **`LC_BUILD_VERSION platform iossimulator` (7)**, `sdk n/a` (0: no fake Apple SDK version, by policy), `minos 17.0`,
  `tool lld`. Target triples in the build: `x86_64-apple-ios-simulator` (`buildlib/swift.py`, `apps.py`). Command:
  `llvm-objdump --macho --private-headers out/apps/HelloSwiftUI.app/HelloSwiftUI`.
- **Linked images (llvm-otool -L):** `Foundation.framework`, `libobjc.A.dylib`, `libSystem.B.dylib`,
  `/usr/lib/swift/libswiftCore.dylib`, `libswift_Concurrency`, `libswiftUIKit`, `libswiftFoundation`,
  `UIKit.framework`, **`/usr/lib/swift/libswiftSwiftUI.dylib`** (isim's SwiftUI is a Swift overlay dylib — Apple's is
  `/System/Library/Frameworks/SwiftUI.framework`; there is no SwiftUI.framework in isim's SDK), and isim's UIKit links
  `/usr/lib/libisim_host.dylib`. ⇒ **isim binaries are not ABI-compatible with Apple's simulator, and Xcode-built
  binaries do not run on isim**; apps must be built from source against isim's SDK.
- **Loading / execution on Linux:** `bin/isim-runtime` is an **ELF** host (3.9 MB; links SDL3, pango/cairo, glib,
  wayland-egl). `runtime/loader.c` (1,462 lines) maps `MH_EXECUTE`/`MH_DYLIB` with `LC_BUILD_VERSION`
  **IOSSIMULATOR only**, legacy rebase/bind (lazy binds resolved eagerly), chained fixups (`DYLD_CHAINED_PTR_64`/
  `_64_OFFSET`), export tries, two-level namespace, @rpath/@executable_path/@loader_path, initializers, TLVs,
  dlopen (never unload). Not supported: fat files, weak-def coalescing, code-signature validation, dyld interposing,
  `DYLD_*`. Host pseudo-libraries (libSystem, libobjc, libisim_host, sqlite, z, compression, JSC) are **tables of
  Linux-native functions**; x86-64 SysV is the calling convention on both sides (`ISIM_GUEST_ABI` =
  `__attribute__((sysv_abi))`, kept for a future Windows port).
- **Mach / XPC:** `runtime/mach.inc`: ports are **in-process** message queues, only the calling task exists, simple
  messages only (no port or memory descriptors). Apps talk to the shell (SpringBoard) over a Unix socket
  (`ISIM_CLIENT_SOCK`/`ISIM_CLIENT_SURFACE`). No launchd/XPC service model across processes.
- **ObjC runtime:** `runtime/objc_rt.c` (1,850 lines), host-side implementation of Apple's ObjC2 x86_64 ABI as emitted
  by clang: realization with non-fragile ivars, categories, protocols, ARC entry points, weak refs, autorelease pools,
  forwarding, associated objects, swizzling, runtime classes, blocks. **Not implemented: tagged pointers, non-pointer
  isa, fpret variants**; exceptions in `objc_exc.c`.
- **Swift runtime:** built by isim from pinned swift.org sources (`build.py fetch` clones Swift/LLVM into
  `third_party/`; `buildlib/swift.py`: stdlib, runtime, libc++, Concurrency, Observation, Synchronization, Distributed,
  Regex, Swift Testing) for `x86_64-apple-ios15.0-simulator` with Linux Swift **6.2.4 exactly**; VERIFIED
  `libswiftCore.dylib` in the built SDK is an iossimulator Mach-O (minos 15.0). Overlays (incl. SwiftUI, Combine-like
  pieces, Foundation) are isim's own Swift code.
- **Frameworks:** 88 framework directories (ObjC/C ≈162k lines; UIKit ≈56k), Swift ≈263k lines (SwiftUI overlay dir
  ≈28k). Coverage measured by symbol name against Apple's documentation (`docs/COVERAGE.md`): UIKit 95%, SwiftUI 76.2%,
  Foundation 84.4%, Metal 32.1% (CLAIMED numbers; method VERIFIED as symbol-presence, "a symbol that exists can still
  do nothing").
- **Graphics stack:** CoreGraphics/CoreAnimation on **cairo** (image surfaces, CPU) and text on **pango/HarfBuzz**;
  presentation via **SDL3 window surface blit** (`SDL_GetWindowSurface` → `SDL_BlitSurface` →
  `SDL_UpdateWindowSurface` in `window_chrome.inc`) — **no GPU at all**. **Metal on the CPU**: `host_metal.c` runs
  `bin/mslc.py`, which translates **MSL source → C++** and builds a guest dylib with clang; rasterization in
  `frameworks/Metal/MTLRaster.c`. Xcode-compiled `.metallib` are not supported (#364). Fonts: Adwaita Sans/Mono stand
  in for SF Pro; SF Symbols are stand-ins.
- **Rendering-fidelity testing:** pytest suites (`isim/tests`, 83 entries, ≈63k lines) drive apps headless through an
  accessibility snapshot and a control channel; assertions are functional plus **point pixel probes**
  (`is_red(app.screenshot().getpixel((20,120)))`); `os_matrix` reruns UI tests for iOS 17/18/26/27; an Xvfb test clicks
  real windows. **No golden-image diffing against Apple's simulator**: `docs/IOS-VERSIONS.md` says the Liquid Glass look
  is "adapted from Apple's descriptions; no Xcode 27 reference screenshots yet"; device geometry comes from a third
  party's reading of Xcode 27.2 beta 2.

### 3.3 VERIFIED (commands/outputs)

```
# upstream delta
git rev-list -n1 v0.36.0            -> a9d8a1b82ef570e925c3d950706c8e8447f59a91
git rev-parse HEAD                  -> a9d8a1b82ef570e925c3d950706c8e8447f59a91
git rev-list --count v0.36.0..HEAD  -> 0

# app binary
llvm-objdump --macho --private-headers out/apps/HelloSwiftUI.app/HelloSwiftUI
  MH_MAGIC_64 X86_64 EXECUTE ... NOUNDEFS DYLDLINK TWOLEVEL PIE
  cmd LC_BUILD_VERSION  platform iossimulator  sdk n/a  minos 17.0  tool lld

# runs on WSL2 (existing fork build, data dir redirected)
ISIM_DATA=/root/audit/isim-data bin/isim run apps/HelloSwiftUI.app --headless \
    --script "wait 4; shot /root/audit/isim-hello.png; quit"
  ... isim: launching Hello SwiftUI (dev.isim.samples.HelloSwiftUI) on iPhone 15
  isim host: screenshot /root/audit/isim-hello.png (786x1704 px)
  -> a correct iOS-18-style inset-grouped Form (large title, sections, toggle, disclosure row, Dynamic Island
     bezel); text visibly in Adwaita Sans rather than SF Pro.

# clean-room spot check
grep -rIl "Apple Inc. All rights reserved" isim/sdk-src | wc -l   -> 0
```

### 3.4 CLAIMED, not verified

Builds Xcode projects/workspaces/SwiftPM/CocoaPods with `isim build`; XCTest, Swift Testing and XCUITest via
`isim test`; home screen, lock screen, Notification/Control Center, app switcher, Settings, Safari (WebKitGTK off
screen); 12 iPhones + 4 iPads; iOS 17/18/26/27 looks (Liquid Glass from 26); ABI stability across isim updates
(with the two documented breaks); device build/sign/upload blocked by design.

### 3.5 Broken / missing

No GPU path; Metal coverage 32% and CPU-only; no cross-process Mach/XPC (extensions, widgets, background services are
approximations); no tagged pointers/non-pointer isa (behavioural differences visible to ObjC code that inspects
pointers); x86_64 simulator only (arm64 simulator slices and Xcode-built binaries cannot load); no SF fonts/SF Symbols
(text metrics differ from Apple → layout drift); SwiftUI is a re-implementation (layout, animation, environment
semantics can differ); upstream is stalled (no commits since 2026-11-10; unanswered issue #931; unmerged PRs).

---

## 4. Cross-cutting: GPU / Vulkan on this WSL2 machine (VERIFIED)

- GPU: NVIDIA GeForce RTX 5070 Ti Laptop GPU, driver 621.47, exposed through `/dev/dxg` + `/usr/lib/wsl/lib`
  (`libd3d12.so`, `libdxcore.so`, CUDA, NVENC). **No NVIDIA Vulkan ICD exists in WSL**; `/usr/share/vulkan/icd.d`
  absent, `vulkaninfo` not installed.
- A small probe (`/root/audit/probe/vkprobe`, linked against the installed loader `libvulkan1 1.4.357`):
  `vkCreateInstance = -9` / "Found no drivers!".
- **Mesa dzn (Vulkan on D3D12) is not packaged by Debian/Kali:** `mesa-vulkan-drivers 26.1.6-1` (downloaded and
  extracted only) contains asahi, freedreno, gfxstream, intel, intel_hasvk, lvp, nouveau, radeon, virtio — **no
  `libvulkan_dzn.so`**. Its lavapipe could not load here without `libdisplay-info.so.3` (a real install would pull it).
- `/dev/udmabuf` absent; `/dev/dri/renderD128` exists (WSL's d3d12 Gallium path for GL, not Vulkan).
- Consequence: on WSL2 today, **x86sim would render on lavapipe (CPU)** — exactly what the issue #94 reporter had
  ("renders on CPU (llvmpipe)"). GPU acceleration under WSL2 would need a self-built Mesa with
  `-Dvulkan-drivers=microsoft-experimental` (dzn), whose Vulkan version/extension coverage vs metal2vulkan's floor
  (Vulkan 1.3 device; `VK_EXT_external_memory_host` for zero-copy) is **UNKNOWN** and likely insufficient. isim is
  unaffected (CPU only).

---

## 5. Licence matrix and compatibility

| Component | SPDX | Reuse into an Apache-2.0 codebase (isim fork) | Reuse into a GPL-3.0 codebase |
|---|---|---|---|
| isim | Apache-2.0 | yes | yes (Apache-2.0 → GPL-3 is one-way compatible) |
| x86sim own code (launcher, host shims, arm64jit glue) | GPL-3.0-or-later | only by turning the combined work GPL-3 | yes |
| x86sim mtlvk / metal2vulkan | GPL-2.0-or-later OR **LGPL-3.0-or-later** | yes as an LGPL library/separate process (keep it a separate, replaceable component; ship source/relink rights) | yes |
| dynarmic | 0BSD | yes | yes |
| Darling | GPL-3.0 (+ APSL-2.0, BSD, MIT parts) | no (GPL) | yes for GPL parts; APSL-2.0 parts are GPL-incompatible per FSF → legal review |
| darling-cocotron | MIT | yes | yes |
| darlingserver, darling-metal | no SPDX detected on GitHub (NOASSERTION/none) | UNKNOWN until checked file by file | UNKNOWN |
| Apple simulator runtimes, Xcode.xip parts, SF fonts/Symbols | proprietary (Xcode and Apple SDKs Agreement / font licences) | **no** | **no** |

Bottom line: a pure Apache-2.0 product can absorb isim, dynarmic, Cocotron, and use metal2vulkan through LGPL-3.0
(dynamic/separate process). Anything from x86sim's own code or Darling pulls the work to GPL-3.

---

## 6. Recommendation

### 6.1 Which base

**Base: isim (our fork at v0.36.0+patches).** Reasons:

1. **Legality.** It is the only candidate whose normal use does not require Apple proprietary software. x86sim needs
   the iOS runtime (decrypted with Apple's key) and Xcode.xip components on a non-Apple PC, which Apple's agreement
   does not permit; we cannot build a product or a team workflow on that. Darling is legal but has no iOS runtime.
2. **It already works for our workflow on Linux and WSL2** (VERIFIED: SwiftUI app runs headless, correct output).
3. **Fidelity is the price.** isim's ceiling is "behaves like iOS for the APIs re-implemented", not "is iOS". Accept
   that explicitly, and invest in measuring it (6.3).

**x86sim's role:** a technical proof that "real runtime on Linux" works, and a source of ideas and LGPL/0BSD pieces —
**not** something to integrate, recommend to users, or run as our fidelity oracle on Linux (that use is itself outside
Apple's licence). The fidelity oracle must be Apple's simulator **on a Mac** (x86sim does the same: `ref-mac.sh`
compares against a Mac mini).

**Darling's role:** reference for Darwin kernel semantics (Mach IPC via darlingserver, workloops, kqueue, getattrlist,
XNU behaviours) if we ever need real multi-process Mach/XPC; not a base (GPL-3/APSL, macOS-oriented, no SwiftUI, CI
unstable).

**Upstream isim:** stalled since 2026-11-10. Treat our fork as the de-facto mainline; cherry-pick #923 and #924;
answer/fix #931 ourselves; watch kolabs-dev for revival but do not wait for it.

### 6.2 What to reuse from the others

| From | Take | Why / licence |
|---|---|---|
| x86sim | **Parity methodology**: one coverage app (sdkcov-style) and web checks run on isim and on Apple's simulator on a Mac, compare PASS/SKIP/FAIL per framework; plus screenshot baselines from the Mac | Turns "fidelity" into a number; methodology is not code (no licence issue) |
| x86sim | **metal2vulkan** (via its LGPL-3.0 option) + the **mtlvk design**: an out-of-process Vulkan GPU server, Metal objects/command buffers over a socket, memfd + `SCM_RIGHTS` zero-copy, per-GPU sharing, lavapipe fallback | Gives isim a GPU Metal path; caveat: metal2vulkan consumes **AIR**, so we also need an AIR producer (see 6.3) |
| x86sim | Frame ring + browser hub (H.264/WebCodecs), simctl-compatible CLI surface, MCP "screen as text" agent tooling, device pool | Re-implement the ideas in isim's (Apache) tree; copying the Rust code would make it GPL-3 |
| x86sim | dynarmic (0BSD) only if we ever need to run arm64 simulator slices (e.g. third-party arm64-only XCFrameworks) | Permissive; large integration cost |
| Darling | darlingserver concepts for a real Mach IPC / launchd / XPC service model (extensions, widgets, background tasks) | Read for design; don't import GPL/APSL code into Apache code |
| Darling | Cocotron (MIT) pieces only if useful for AppKit-ish text/layout utilities | Permissive |

### 6.3 Top technical obstacles (ranked)

1. **SwiftUI fidelity of a clean-room implementation.** isim's SwiftUI (≈76% symbols, own layout/animation/
   environment engine, ABI breaks still happening in 0.36) is the biggest risk for "looks and behaves like the
   simulator". Needs: Mac-referenced golden screenshots per component and iOS version, layout-metric tests
   (padding, spacing, Dynamic Type, safe areas), animation timing curves, and a policy for ABI stability.
2. **Typography and symbols.** SF Pro/SF Mono/New York and SF Symbols cannot be redistributed; Adwaita Sans changes
   glyph metrics, so line breaks and intrinsic sizes drift from Apple. Options: metric-compatible open fonts tuned to
   SF advance widths, or a bring-your-own-font switch for users who hold a licence on a Mac (legal review needed).
3. **GPU path.** isim is CPU-only end to end (cairo → SDL surface; Metal → C++ on CPU). A Vulkan compositor for
   CoreAnimation and a GPU Metal backend are needed for performance and for Metal/SpriteKit/SceneKit fidelity — while
   keeping CPU rendering first-class because **WSL2 has no native Vulkan** here (no NVIDIA ICD; dzn not packaged).
4. **Metal → Vulkan front end.** metal2vulkan translates **AIR** (output of Apple's proprietary Metal compiler). A
   clean-room SDK needs its own MSL front end: extend isim's MSL→C++ translator to emit SPIR-V, or produce AIR-like
   LLVM IR from MSL with clang (MSL is C++14-based), then feed metal2vulkan's AIR front end. Prebuilt `.metallib` from
   Xcode remain unsupported unless we accept the AIR input path (legal as data produced by the app developer).
5. **Process model.** In-process-only Mach ports and no XPC/launchd mean app extensions, widgets, share sheets,
   background modes, push/URL handling across processes are emulated in the shell. Fidelity for those needs a real
   service bus (Darling's darlingserver is the reference design).
6. **ObjC runtime gaps.** No tagged pointers / non-pointer isa / fpret: generally invisible, but some libraries probe
   pointer tags or isa bits; Swift–ObjC bridging performance and edge semantics differ.
7. **Binary compatibility scope.** isim runs only x86_64 iossimulator binaries built against isim's SDK. Third-party
   binary-only SDKs (arm64-only XCFrameworks, Xcode-built simulator slices linking `SwiftUI.framework`) will not load.
   Plan: source builds only, or an arm64 path (dynarmic) for selected binaries.
8. **Sustainability.** isim upstream is single-author and silent for 25 days; x86sim is single-author and five weeks
   old; Darling's CI is backlogged under a wave of agent PRs. Budget for owning our fork.

### 6.4 Concrete next steps

- Fork hygiene: cherry-pick kolabs-dev PRs #923, #924; reproduce/fix #931; keep FORK.md current.
- Stand up a **Mac reference lane** (macOS CI runner with Xcode 27.x) that runs the same sample/coverage apps in
  Apple's simulator and exports screenshots + per-check results; diff against isim headless runs in Linux CI.
- Prototype a GPU backend behind a flag: CoreAnimation compositing on Vulkan (lavapipe in CI), then a Metal backend
  using metal2vulkan-runtime as an LGPL out-of-process server (mtlvk-style), with MSL→AIR/SPIR-V as the compiler work
  item.
- Evaluate a metric-compatible font set and SF Symbols stand-in coverage with layout-diff tests.

---

## Appendix A: key file references

- x86sim: `docs/ARCHITECTURE.md`, `docs/WORKAROUNDS.md`, `docs/PARITY.md`, `docs/METAL.md`, `docs/LINUX-BUILD.md`,
  `tools/launcher/core/src/runtimefetch.rs` (Apple catalogue + gdmf + AEA), `.../applesim.rs` (Xcode.xip parts),
  `.../account.rs` (Apple ID sign-in), `linux/arm64jit/CMakeLists.txt`, `linux/mtlvk/src/main.rs`, `NOTICE`,
  `.github/workflows/build.yml`.
- Darling: `README.md`, `AGENTS.md`, `CMakeLists.txt` (COMPONENTS, ENABLE_METAL), `debian/control`,
  `src/private-frameworks/CoreSimulator/`, `src/frameworks/UIKit/`, `src/startup/mldr/mldr.c`.
- isim: `README.md`, `docs/TESTING.md`, `docs/COVERAGE.md`, `docs/IOS-VERSIONS.md`, `isim/runtime/loader.c`,
  `objc_rt.c`, `mach.inc`, `guest_abi.h`, `host_metal.c`, `window_chrome.inc`, `isim/buildlib/swift.py`.

## Appendix B: build logs produced here

- `/root/audit/logs/arm64jit-build.log` (cmake + ninja; first run failed on Boost, second OK in 33 s).
- `/root/audit/logs/rust-build.log` (rustc 1.100.1; mtlvk 108 s; launcher 170 s).
- `/root/audit/isim-hello.png` (isim HelloSwiftUI headless screenshot).
