# Patches to other projects

orchard's changes to open-source projects it runs as separate programs. Each patch is licensed under the licence of
the project it modifies, not under orchard's Apache-2.0:

- x86sim: GPL-3.0-or-later;
- metal2vulkan: GPL-2.0-or-later OR LGPL-3.0-or-later;
- Mesa: MIT.

No patch contains Apple code, headers or binaries. [docs/x86sim.md](../docs/x86sim.md) explains why each patch exists
and what it measured.

| Patch | Applies to | What it does |
|---|---|---|
| `x86sim/ios26-patches.diff` | [x86sim](https://github.com/x86sim/x86sim) `0387084b` | iOS 26.x runtimes. See below |
| `x86sim/ios26-fidelity.diff` | x86sim `0387084b` + `ios26-patches.diff` | Fidelity fixes measured against Apple's iOS 26.5 Simulator. See below |
| `x86sim/ios26-aot.diff` | x86sim `0387084b` + `ios26-patches.diff` | Speed on iOS 26.5. See below |
| `x86sim/ios26-touch.diff` | x86sim `0387084b` + `ios26-patches.diff` + `ios26-fidelity.diff` | Touch input on iOS 26.x. See below |
| `x86sim/ios26-gheap.diff` | x86sim `0387084b` + the patches above (deploy order) | The translator's heap: no false "double free" for a live block that holds a freed block's header. See below |
| `x86sim/v020-dyld-sim-padding.diff` | x86sim v0.20.0 (`c764524c`) | iOS 26.5 phones on 0.20: the translator's replacements for `dyld_sim`'s string and trie routines go to the end of that `dyld_sim`'s own `__TEXT`. The release writes them at an address of iOS 27's, which is in iOS 26.5's `__bss`. See below |
| `x86sim/v020-mtlvk-discrete-copyback.diff` | x86sim v0.20.0 (`c764524c`) | The phone's screen on a discrete GPU under WSL2: each frame is copied back from VRAM by the driver's copy, not by a compute kernel. No frame on the screen in 5 s of scrolling before, about 58 a second after. See below |
| `x86sim/swiftbuild-patches.diff` | x86sim `0387084b` | `x86sim dev setup` on Debian testing / Kali: finds `libxml2.so.16` in the multiarch directory and links it as `libxml2.so.2` (only `/usr/lib`, Arch's layout, was searched), and also checks that `ld.lld` starts (Swift Build runs it and stops otherwise) |
| `x86sim/standin-package-errors.diff` | x86sim `0387084b` | `x86sim tool xcodebuild`: a build that sweetpad stops before Swift Build runs a task now says why, as xcodebuild does. Package resolution prints "xcodebuild: error: Could not resolve package dependencies:" with each reason and exits 74; before, the log ended at "Building workspace … with scheme …" with no error at all (TCA Todos and SyncUps) |
| `x86sim/appintents-xcode.diff` | x86sim `0387084b` | `x86sim tool xcodebuild`: App Intents metadata, the App Shortcut strings check and App Shortcuts training done by x86sim's own App Intents code, as Xcode does them, instead of sweetpad's stand-ins: localized App Shortcuts build with the default `APP_SHORTCUTS_ENABLE_FLEXIBLE_MATCHING` (YES), and the Shortcuts corpus app's trained App Shortcuts match Xcode 26.6's byte for byte. See below |
| `x86sim/gpu-patches.diff` | x86sim `0387084b`, metal2vulkan `635a4c21` (`external/metal2vulkan`) | Vulkan 1.2 plus extensions accepted where Vulkan 1.3 was required ("promoted path"), so mtlvk and metal2vulkan run on Mesa's Dozen driver |
| `x86sim/gpu-speed.diff` | x86sim `0387084b` + `gpu-patches.diff` | GPU speed on WSL2: mtlvk synchronises only the mirrored buffers a command buffer reaches. See below |
| `x86sim/gpu-start-wait.diff` | x86sim `0387084b` + `ios26-patches.diff` + `ios26-fidelity.diff` | A phone started on the GPU waits for a GPU helper still starting instead of falling back to the CPU device after 5 s. See below |
| `x86sim/symbolication-self-suspend.diff` | x86sim `0387084b`, alone or after the patches above | The arm64 translator (libarm64jit): an app that symbolicates its own stack with CoreSymbolication (`CSSymbolicatorCreateWithPid(getpid())`: Kotlin/Native's `Throwable.stackTraceToString()`) no longer suspends itself for good, on iOS 26.5 and 27.2. See below |
| `x86sim/symbolication-atlas.diff` | x86sim `0387084b` + `symbolication-self-suspend.diff` (also orchard's iOS 26.5 translator tree) | The arm64 translator writes the dyld "atlas" a Mac's host dyld keeps for every process: CoreSymbolication finds the app's images (owners, symbols, source lines). See below |
| `x86sim/fp16-convert.diff` | x86sim `0387084b`, alone or after the patches above (also orchard's iOS 26.5 translator tree) | The arm64 translator's FEAT_FP16 interpreter (`fp16.cpp`) converts half-precision values with integer code instead of clang's `_Float16` casts (libgcc soft-float): bit for bit the same results, BGRA video frames 2.1-2.6x faster. See below |
| `x86sim/fp16-dynarmic.diff` | x86sim `0387084b` with its dynarmic submodule checked out (`external/dynarmic` `4c0aa65e`), alone or with the patches above (also orchard's iOS 26.5 translator tree) | dynarmic translates the FEAT_FP16 vector instructions of VideoToolbox's BGRA conversion (FADD, FSUB, FMUL, FMAX, FMIN, FCVTZS / FCVTZU, SCVTF / UCVTF; FMLA / FMLS inline) instead of interpreting them: the same results and FPSR as dynarmic's exact FP library, BGRA video frames 1.6-2.0x faster than with `fp16-convert.diff` alone. See below |
| `x86sim/ipc-reply-spin.diff` | x86sim `0387084b`, alone or after the translator patches above (also orchard's iOS 27.2 translator tree) | The arm64 translator: a thread waits for darlingserver's reply to a Mach trap by polling for up to 60 µs before it sleeps; with darlingserver's own spin (`scripts/x86sim-ipc-spin.sh`), VieLift's list drags go from 37-42 to 59-60 frames per second on iOS 27.2. See below |
| `x86sim/simfb-pacing.diff` | x86sim `0387084b` (host/simfb/simfb.c; built on its own, not by x86sim-deploy.sh) | The phone's display: two presents in flight, a ready frame published at once (no 60 Hz grid), the copy into the frame ring in 4 slices and without the surface lock, `<device>/simfb.env` settings, an optional present trace. See below |
| `x86sim/simfb-late-present.diff` | x86sim `0387084b` (host/simfb/simfb.c), with or without `simfb-pacing.diff` | The phone's display: a present the watchdog copied before its GPU work completed is copied again once it completes, unless a newer present came first. With Dozen, a still screen kept that stale frame (an app that had just appeared showed the home screen: Screens on iOS 26.5, the render server's command buffers completing after more than 1 s under load) |
| `x86sim/gpu-copyback.diff` | x86sim `0387084b` + `gpu-patches.diff` + `gpu-speed.diff` | mtlvk: the mirror a VRAM render target's copy back alone reaches (the screen's surface, every frame) is not merged to the GPU before the commit (1.3 ms per frame). See below |
| `x86sim/gpu-finish.diff` | x86sim `0387084b` + `gpu-patches.diff` + `gpu-speed.diff` + `gpu-copyback.diff` | mtlvk: a new render or compute pipeline state's pipelines are made on finisher threads as soon as the state is (metal2vulkan-runtime's `finish_pipeline`, which mtlvk never called), as Metal compiles a state when it is made, instead of at its first draw on the encoding thread. See below |
| `x86sim/serve-quality.diff` | x86sim `0387084b` + the launcher patches above (deploy order: after `host-paths.diff`) | `x86sim serve`'s browser viewer: the phone's own pixels at 60 fps by default on 127.0.0.1, H.264 encoded on the GPU by NVENC (the NVIDIA driver's libraries opened at run time, also under WSL2), drawn by the page at its on-screen size; a page left open on an off phone no longer spins a core. See docs/x86sim.md, "The browser viewer" |
| `x86sim/aot-app-heat.diff` | x86sim `0387084b` + the launcher patches above (deploy order: after `serve-quality.diff`) | `x86sim aot`: app chunks compete with the system libraries for the AOT image by heat, both ways; installs had emptied the iOS 27.2 and 26.5 images of UIKitCore, SwiftUI and Foundation, and cold launches translated ~330-380K blocks live (2.5-2.9 s). See below |
| `x86sim/host-paths.diff` | x86sim `0387084b` + the launcher patches above (deploy order) | The boot links the host's `/root`, `/home` and `/mnt` into the guest at their own paths, where a Linux build's debug map names its object files |
| `mesa/dzn-x86sim.patch` | Mesa 26.1.6 release tarball | Dozen (Vulkan on Direct3D 12, for WSL2's GPU): see below |
| `mesa/dzn-format-features2.patch` | Mesa 26.1.6 + `dzn-x86sim.patch` + `dzn-unorm-round.patch` | Dozen reports VkFormatProperties3 (typed UAV load/store as read/write without a format): iOS 26.5's wallpaper on the GPU. See docs/x86sim.md, "iOS 26.5 on the GPU" |
| `mesa/dzn-unorm-round.patch` | Mesa 26.1.6 + `dzn-x86sim.patch` | Dozen writes UNORM colours rounded to nearest, as Apple's GPU and lavapipe do. See below |
| `mesa/dzn-x86sim-v017.patch` | x86sim/mesa `x86sim` at `7213c27` | x86Sim 0.17 on the RTX: GPU upload heaps (VRAM the CPU maps, the floor's last item), no pipeline-state disk cache on NVIDIA (its WSL driver aborts in `GetCachedBlob`), Vulkan 1.3's generic image layouts. See docs/x86sim.md, "x86Sim 0.17" |

## Upstream status (2026-12-25, x86sim v0.20.0)

**x86sim v0.20.0 needs two patches of this folder: `x86sim/v020-dyld-sim-padding.diff` (iOS 26.5) and
`x86sim/v020-mtlvk-discrete-copyback.diff` (a discrete GPU under WSL2).** The others are for the 0.11.0 tree
(`0387084b`): their changes are in v0.20.0, were ported by the maintainer in another form, or were dropped after a
measurement. x86sim/mesa's `x86sim` branch (`40ce4a8`) has the Dozen fixes too: rounding to UNORM, format features 2,
GPU upload heaps, no pipeline cache on NVIDIA. `scripts/x86sim-v020.sh` builds that release with both
([docs/x86sim.md](../docs/x86sim.md), "x86Sim 0.20").

`x86sim/v020-dyld-sim-padding.diff` (x86sim#936, merged 2026-12-25, after v0.20.0): `linux/arm64jit/dyldsim.cpp` replaces some of
`dyld_sim`'s routines with faster code, placed in the zero padding that ends `__TEXT`, at fixed addresses
(0x5b100-0x5b600). They are right for iOS 27.2, whose `__TEXT` ends at 0x5c000. iOS 26.5's ends at 0x50000, and there
the same addresses are in `__bss`: also zero when checked, then overwritten. On the release every process of an iOS
26.5 phone died with SIGILL, `launchd_sim` first, and the AOT image had 0 of 1219 chunks. The patch reads `__TEXT` from
the Mach-O header and keeps the same distance to its end, or leaves the routine alone when there is no room. iOS 27.2
gets the same code at the same place; iOS 26.5 gets 1222 of 1222 chunks and boots. Without the patch,
`X86SIM_A64_DYLD_ROUTINES=0` avoids the crash (no replacements, slower launches).

`x86sim/v020-mtlvk-discrete-copyback.diff` (x86sim#938, merged 2026-12-25, after v0.20.0): mtlvk draws the screen in VRAM and copies each
frame back to the surface's pages. On Dozen, upstream does that copy with the runtime's own compute kernel, because
Intel's Direct3D 12 driver is slow at the plain one (1.8 ms against 0.4 ms, integrated GPU). On a discrete GPU, where
that buffer is across the PCIe bus, command buffers with such a copy completed about 0.4 s apart (GeForce RTX 5070 Ti
Laptop), with mtlvk's threads idle; why the kernel is that slow there is not known. Presents queue up behind them, up to
15 s late, and the phone's screen stops while the app still counts 60 fps. The patch keeps the kernel for integrated
GPUs. Fluidity's scroll on iOS 27.2, `x86sim fps 5`: no frame before, 277 and 279 after (61 fps peak, 16.7 ms median
gap, no command buffer over 1 s). `MTLVK_VRAM_TARGETS=0` avoids the copy without the patch (285 frames). The 0.17
install had the same symptom ("`x86sim fps` printed nothing during scrolling"); its cause was not checked there. This
laptop's Intel GPU still loses its Direct3D device at boot ("D3D12: Removing Device"), with and without the patch.

The table below is the state of 2026-12-18, when #683-#691 had just been merged and the maintainer's answers on
x86sim#693 had decided the rest. Since then: x86sim/dynarmic#13 merged (2026-12-21); x86sim/mesa#2 and #3 closed, their
changes being in that branch.

Checked against x86sim `main` at `f0be962` (915 commits after `0387084b`). The pull requests come from the forks
`aristidew1/x86sim` and `aristidew1/dynarmic`. Each patch was ported to `main` and is built there; the measurements
quoted in them are this tree's, on `0387084b`.

| Patch | Upstream |
|---|---|
| `fp16-convert.diff` | x86sim#683 (conversion test passes on main) |
| `fp16-dynarmic.diff` | x86sim/dynarmic#13 (fp16jit_test and dynarmic's CTest pass on main's dynarmic `768aa58a`) |
| `ios26-gheap.diff` | x86sim#684 |
| `standin-package-errors.diff` | x86sim#685 (the doc comment moved back to `chained_build_failed`) |
| `symbolication-self-suspend.diff` | x86sim#686 |
| `symbolication-atlas.diff` | x86sim#687, on top of #686 (`atlas.cpp` documented in ARCHITECTURE.md) |
| `ios26-fidelity.diff` | split: x86sim#688 (own uid without an account; sources only, the dylibs need the project's SDKs), #689 (CoreTypes' POSIX error tables), #690 (external display properties). The "auto takes the CPU device" part is in #693: likely moot now that WSL has Dozen |
| `aot-app-heat.diff` | x86sim#691 |
| `ios26-aot.diff` | x86sim#692, closed: on an iOS 26.5 phone on main, the maintainer measured no gain (main ships the 26.5 AOT image `placement-23F77`, which made most of it), and two boots under load did not reach Home |
| `ios26-patches.diff`, `ios26-touch.diff` | already upstream: #363 (iOS 26.x runtimes, `PurpleMain`), `x86sim-dsc-builder` instead of `tools/simcache` |
| `gpu-patches.diff` | metal2vulkan's part upstream as #645 (Dozen above the floor); mtlvk's part in #693 |
| `swiftbuild-patches.diff` | already upstream (`0e6dddb`, the `libxml2.so.2` stand-in) |
| `host-paths.diff` | likely upstream (`7e4335e`, non-/home host roots linked into the prefix): to confirm for `/mnt` |
| `gpu-speed.diff`, `gpu-copyback.diff` | already in main (mtlvk synchronises only what a command buffer reaches; measured on main: encode p50 1.6-2 ms) |
| `gpu-finish.diff` | in main as `c2ceea27`, ported by the maintainer (two finisher threads, no knob); x86sim#700 closed as superseded |
| `gpu-start-wait.diff` | not opened: on main the GPU helper is ready in 1.1-1.4 s cold, far from the 5 s limit (branch `boot/mtlvk-start-wait` kept locally) |
| `simfb-pacing.diff` | in main as `c7ddfc11` (the copy without IOSurfaceLock, in 4 slices). The 13 ms floor and the knobs were not kept (no difference on the maintainer's host); x86sim#714 closed |
| `ipc-reply-spin.diff` | dropped: 0.17's darlingserver spins itself (`DARLING_RPC_SPIN`), and the call the patch changed is gone |
| `appintents-xcode.diff` | in main as `b3bb7b35`, ported by the maintainer (the App Shortcut strings check with Xcode's messages, per-locale models); x86sim#716 closed as superseded |
| `mesa/dzn-unorm-round.patch`, `mesa/dzn-format-features2.patch` | x86sim/mesa#2 and #3 (from the fork `aristidew1/mesa`) |
| `serve-quality.diff` | not for now: main's viewer changed too much (a small NVENC-only pull request welcome if it still measures) |
| `simfb-late-present.diff` | already upstream, made independently: `85e639c7` (#309, 2026-12-12, in v0.13.3 and later, so in `x017`) copies a present the watchdog copied early again once its GPU work completes, if it is still the newest |

`scripts/x86sim-v017.sh` builds x86Sim v0.17.0 with the upstreamed changes (the `orchard/v0.17.0` branch: the tag and
the commits of #683-#691; dynarmic `79dd6767` and #13) and installs it in a data root of its own, run by `x017`
(docs/x86sim.md, "x86Sim 0.17").

`x86sim/ios26-patches.diff` covers:

- `runtimefetch` accepts 26.x;
- arm64 translator fixes for the 26.5 runtime;
- `tools/simcache`, which builds the missing dyld shared cache with Apple's own builder taken from the user's
  runtime.

`x86sim/ios26-fidelity.diff` makes four differences match Apple:

- **Metal in apps**: GPU "auto" with no usable Vulkan driver, as on WSL, now takes the CPU device (lavapipe) instead of
  software rendering, so apps get a Metal device. MetalProbe goes from 0 to 9 of 9, with the same device name, compute
  results and render checksums as Apple, and the blur screens go from 0.81 to 0.998 SSIM. A CPU helper shared by
  phones is restarted as the CPU choice.
- **`SIMULATOR_EXTENDED_DISPLAY_PROPERTIES` and `IPHONE_TVOUT_EXTENDED_PROPERTIES`**: set for CarPlay-capable device
  types, as the reference app sees them.
- **`NSFileOwnerAccountName`**: no longer resolved for the process's own uid. This is a workaround in libsimshim.
- **POSIX error descriptions**: the runtime's CoreTypes.bundle tables are linked where CFError looks for them, so
  "No such file or directory" reads as on Apple.

`x86sim/ios26-aot.diff` speeds up iOS 26.5:

- the translator's dyld_sim shortcuts and the Swift conformance step are ported to 26.x's code. They match about 60
  instruction words, as upstream does for 27.x;
- a placement-list generator (`tools/simcache/placelist.py`) so the pre-translated (AOT) image covers the ~1650
  dylibs that iOS 26's cache leaves out.

Measured on a 26.5 phone, with the same probe values before and after:

| | Before | After |
|---|---|---|
| Settings launch | 23 s | 11 s |
| ProbeKit | 17.5 s | 7.3 s |
| Idle phone RSS | 3.0 GB | 1.8 GB |

`x86sim/ios26-touch.diff` makes touch input work on iOS 26.x. On iOS 26.5 every tap, swipe and keystroke was
dropped, because x86sim's indigohid created the main touchscreen for display `x86Sim-main-display`. iOS 26.5's
backboardd does not know that display; it attaches a touchscreen with no such display UUID to the built-in display.
Apple's SimulatorHID and SimFramebuffer use the legacy name `PurpleMain` for the primary display on runtimes without
the `framebuffer.27` feature. indigohid now uses `PurpleMain` on those runtimes. Verified with home-screen taps, app
buttons (ProbeKit's counter 0 to 2), swipes, an alert button and typing.

`x86sim/appintents-xcode.diff` makes `x86sim tool xcodebuild` build App Intents and App Shortcuts as Xcode does. x86sim
already wrapped two of the App Intents tools Swift Build runs (`apple-tool-lines`) and now wraps the third; the
wrappers do the work with x86sim's own `ship/appintents.rs` instead of handing it to sweetpad 0.1.29's stand-ins:

- `appintentsmetadataprocessor`: sweetpad's stand-in still runs first (for the task's dependency info and strings
  data), then x86sim writes `Metadata.appintents` anew, as Xcode writes it. A Debug executable's stub
  (`ENABLE_DEBUG_DYLIB`) is looked through to its `.debug.dylib`, which links AppIntents.framework;
- `appshortcutstringsprocessor`: sweetpad's refusal stands only when x86sim's own check of the catalog finds the
  problem too (each translation names `${applicationName}` and only AppEntity or AppEnum parameters of its intent);
- `appintentsnltrainingprocessor`: x86sim trains every language of the bundle and writes `root.ssu.yaml` and
  `<lang>.lproj/nlu.appintents/`, from Xcode's SiriSSUKitModel resources (`x86sim dev setup sdk --xip`, or
  `SSU_RESOURCES`). `SOURCE_DATE_EPOCH` sets the archives' time.

Whatever x86sim's code cannot reproduce (an `AppIntentsPackage`, App Shortcuts in a dependency, a regional `.lproj`,
plural variations in the catalog) goes to sweetpad's stand-in as before, with a line that says why. The patch adds unit
tests (`cargo test -p x86sim-core --lib appintents`): Xcode 26.6's hashes and `root.ssu.yaml` for the Shortcuts corpus
app with and without localized phrases, French expansion, and the phrase resources read as YAML. The x86sim command
must run its own launcher for these steps: the wrappers it writes in `~/.local/share/x86sim-dev/shims/apple-tool-lines`
run `$X86SIM_ROOT/tools/launcher/target/release/x86sim` when that exists, so rebuild the launcher of the tree
`X86SIM_ROOT` names.

`x86sim/ios26-gheap.diff` (libarm64jit's `gheap.cpp`) stops the translator's heap from reporting a false "double free".
VieLift on iOS 26.5 printed `arm64host: gheap: double free` with a 128-frame backtrace and leaked the block. SwiftUI
copies the first 16 bytes of a just-freed Swift object into a live coroutine frame
(`_VariadicView_Children.subscript.read`). Those 16 bytes are gheap's free-list header, and gheap took the frame for an
already-free block. A block whose body is not all zero is now treated as live; real free blocks are zero after the
header (zero-on-free). Verified with a repro of our own: a real double free is still reported, and VieLift went from
1 false report per launch to 0 in 3 launches. It goes into the translator (`libarm64jit.so`), not the launcher.

`mesa/dzn-x86sim.patch` adds to Dozen:

- extended dynamic state;
- robustness2 null descriptors;
- Bresenham lines through aliased rasterisation;
- calibrated timestamps;
- maintenance4;
- the extensions metal2vulkan needs.

`x86sim/gpu-speed.diff` removes the fixed ~40 ms every frame waited for the GPU on WSL2. Dozen imports no host memory
(WSL's Direct3D 12 answers `E_NOTIMPL` to `OpenExistingHeapFromAddress1`, and WSL has no `/dev/udmabuf`), so mtlvk
mirrors each guest buffer in GPU-visible memory of its own and merges the two copies around command buffers. It merged
every mirror of the connection around every command buffer, whatever the command buffer used: 114 MB while the Fluidity
app animated, twice per command buffer. A command buffer now synchronises only the mirrors its commands reach: the
buffers it binds or declares with `useResource`, the buffers under the textures it uses (IOSurface planes), and the
surfaces its VRAM render targets are copied back to. Metal makes resident only what a command buffer binds or declares
in the same way. `MTLVK_MIRROR_ALL=1` restores the old behaviour, and `MTLVK_TIMING=1` now also prints the
synchronisation's share. Per command buffer, 300 command buffers of the Fluidity app's SwiftUI animation on an iOS 27.2
iPhone 16 Pro phone (RTX 5070 Ti through Dozen):

| | Before | After |
|---|---|---|
| mirrors synchronised per command buffer | 113.6 MB | 12.4 MB (the screen's surface) |
| encode (CB_COMMIT received → committed), of which the merge to the GPU (ms) | 13.3 / 12.7 | 1.9 / 1.4 |
| commit → completed handler, of which the GPU (ms) | 10.4 / 8.4 | 5.7 / 4.3 |
| merge back in the completed handler, before the guest hears of the completion (ms) | 12.0 | 1.6 |
| a present's wait for the GPU in simfb (ms) | 44.1 | 9.6 |
| frames on the screen per second (over 10 s; best 1 s window) | 22 (25) | 59 (61) |

`x86sim/gpu-start-wait.diff` keeps GPU phones on the GPU. x86sim's launcher waited 5 s for the GPU helper's socket,
whatever the helper was doing, then treated it as missing: the "auto" choice went on to the CPU device and the helper
was stopped half way, its log empty. On WSL2, Dozen's first start after its files left the page cache took 4.5 s just
to enumerate the adapters, and at least 4 of 9 GPU boots of one afternoon on this shared host ended on lavapipe
(`x86sim gpu` then says "renders on CPU (llvmpipe)"). The launcher now waits for the socket as long as the helper
runs, up to 30 s; a helper that finds no device exits at once and ends the wait as before. Measured with a launcher
built with it into a directory of its own: every GPU boot after it rendered through Dozen (fluidity runs
`gpuperf-fluid-27-gpu-final` and `gpuperf-fluid-27-gpu-before2`, the iOS 26.5 phone's first boot and its MetalProbe
and Screens runs). `scripts/x86sim-deploy.sh` applies it last.

`x86sim/symbolication-self-suspend.diff` keeps an app running when it symbolicates its own stack. Kotlin/Native's
`Throwable.stackTraceToString()`, and the trace it prints when a Kotlin exception reaches the top of a thread, ask
CoreSymbolication for `CSSymbolicatorCreateWithPid(getpid())`. That call:

1. takes a task read port of the process itself (`task_read_for_pid`: another port than `mach_task_self()`, so another
   name, on XNU as under Darling);
2. hands it to Dyld.framework's process info, which reads the struct `task_info(TASK_DYLD_INFO)` points at and looks
   there for the compact image info (the "atlas") that the host dyld keeps for every process on a Mac;
3. finding none, takes the process for one whose dyld has not run yet and "scavenges" it, starting with `task_suspend`
   on that port. XNU's `task_suspend` takes a read port; Darling suspends every thread of the task, the caller
   included, and nothing ever resumes it. The app froze at 0 % CPU (the translator's guest backtrace, `X86SIM_A64_GBT`:
   one thread in `task_suspend`, called from Dyld.framework's `scavengeProcess`).

Under x86sim the translator stands in for the host dyld: `TASK_DYLD_INFO` of `mach_task_self()` is its copy of
dyld_sim's image list (upstream's fix for XCTest's file and line). It keeps no atlas, and through the read port the
struct was Darling's own x86_64 dyld's. The translator now:

- answers `TASK_DYLD_INFO` for any name of the process's own task with that copy, as XNU answers per task, not per name;
- refuses (`KERN_FAILURE`) `task_suspend` and `task_suspend2` of the own task through a name other than
  `mach_task_self()`, a suspension only another process could ever undo, and logs it once per process. The control
  port and other tasks' ports go to Darling as before.

Dyld.framework then gives up its scavenge, CoreSymbolication answers with a symbolicator, and Kotlin/Native prints its
frames with the function names `dladdr` gives. Measured with SymRepro (a small Objective-C app) and KotlinKit on phones
of their own; before: the translators the phones run (iOS 26.5: orchard's iOS 26 build; iOS 27.2: the installed
0.11.0), after: the same source with this patch (27.2: x86sim `0387084b` with it), each in a private Darling tree:

| | Before | After |
|---|---|---|
| `CSSymbolicatorCreateWithPid(getpid())`, iOS 26.5 and 27.2 | never returns (0 % CPU, the whole task suspended) | returns in 0.16-0.42 s, a symbolicator that finds no owner |
| KotlinKit built by Xcode 26.6, iOS 26.5 | 21 of 84 probes, then frozen at `kotlin.throwable.stackTrace` | 84 / 84 in each of 5 launches; 81 / 81 scored probes equal to Apple's iOS 26.5 Simulator (`ios bench compare`, framework 100.0) |
| KotlinKit built by Xcode 26.6, iOS 27.2 | the same 21, then frozen | 84 / 84 in each of 3 launches; 81 / 81 equal (framework 100.0) |
| KotlinKit built on Linux (default `sourceInfoType`), iOS 26.5 and 27.2 | frozen at the same probe on iOS 26.5 (`docs/kotlin.md`) | 84 / 84; 81 / 81 equal on both |
| `Throwable.stackTraceToString()` (a local KotlinKit variant printing its first lines) | never returns | `at 0 KotlinKit.debug.dylib 0x… kfun:kotlin.Throwable#<init>(kotlin.String?){} + 99`, a function name on every frame |
| `backtrace_symbols`, `[NSThread callStackSymbols]`, Swift's `Thread.callStackSymbols` | function names | the same (no CoreSymbolication there) |

`x86sim/symbolication-atlas.diff` writes the atlas whose absence caused the self-suspension. On a Mac the host dyld
keeps, for every process, a compact image info in `dyld_all_image_infos.compact_dyld_image_info_addr/_size`: an Apple
Archive holding `process.plist`, a binary property list of the images outside the shared cache (path, address,
install name, UUID, segments), the shared cache (address, path, UUID, a bitmap of its loaded images), pid, platform,
timestamp and dyld state. Dyld.framework reads it for `_dyld_process_info_create()`, so for CoreSymbolication. The
translator, which stands in for the host dyld, now writes it as macOS's dyld writes it for a simulator process
(dyld-1378's open source, `ExternallyViewableState::notifyMonitorOfImageListChangesSim`; the reader's checks in
`framework/AtlasSchema.swift`). The archive entry ends with the attribute `com.apple.dyld.crc32c` (entry length,
CRC-32C), which Dyld.framework checks; its layout was read from an archive Dyld.framework's own encoder wrote, in our
test app's memory. The atlas is published in `task_info(TASK_DYLD_INFO)`'s copy and, once Dyld.framework is loaded,
in dyld_sim's own struct at each image list change; the shared cache's images come from the cache's own `.atlas`.
`X86SIM_A64_ATLAS=0` publishes none. A ProbeKit run builds no atlas at all; AtlasProbe builds one of 4,008 bytes.

AtlasProbe (an Objective-C test app), before (be955788 / 5f3e869a) and after (iOS 26.5 7454e109, iOS 27.2 cdd3c1a8):

| | Before | After |
|---|---|---|
| `CSSymbolicatorCreateWithPid` / `CreateWithTask`, the app's own function | owner (null) | AtlasProbe, `cs_lookups` |
| The same, other images | owner (null) | UIKitCore / `UIApplicationMain`, libsystem_malloc / `malloc` |
| Source line, with ld64's debug map layout and the object file reachable | none | `main.m:126:0`, from the `.o`, no dSYM |

Source lines of a Linux-built app also need the debug map in Apple ld64's layout (`N_SO <dir/>` + `N_SO <file>`,
`N_FUN` pairs between `N_BNSYM` / `N_ENSYM`; with ld64.lld's layout CoreSymbolication opens the object file and finds
no line), which orchard's x86sim backend writes after each link (`orchard/backends/x86sim_ld.py`, which then signs the
image again exactly as ld64.lld signs), and the object files at their host paths (`host-paths.diff`). DWARF in a
static library's members (`lib.a(member.o)`) is not read: CoreSymbolication checks `access()` of that whole string and
stops. KotlinKit's Kotlin code is in such members (Kotlin/Native's static framework), so its Kotlin frames keep
function names while its Swift frames get file, line and column (`KotlinProbes.swift:25:22`); with a dSYM next to the
app the Kotlin frames read `(…/Throwable.kt:30:51)`. Apple's Simulator has not been measured beyond a trace's first
line. Regression runs (KotlinKit, ProbeKit, ObjCMix, against `ref8-ios26`): KotlinKit 81/81, tests 14/14 on iOS 26.5;
ProbeKit and ObjCMix as before (evidence: `bench/baselines/2026-12-08-translator/`).

The translator is not built by `scripts/x86sim-deploy.sh` (the launcher only): build `linux/arm64jit`
(`linux/arm64jit/install.sh`, or its CMake project) and replace `libarm64jit.so` in the Darling tree by a rename, as
install.sh does, so that running processes keep the one they mapped.

`mesa/dzn-unorm-round.patch` makes Dozen write UNORM colours as Apple's GPU and lavapipe do. Direct3D 12 allows
0.6 ULP of error when a float becomes UNORM, and NVIDIA's hardware uses it: on the RTX 5070 Ti, 0.5 becomes 127 in an
8-bit channel (Apple and lavapipe: 128), and fractions of up to about 0.57 round down. Vulkan says the conversion
"should" round to nearest. So Dozen rounds before the hardware converts:

- a graphics pipeline whose colour attachment has a UNORM format of up to 16 bits per channel and no blending or
  logic op rounds each output channel in its fragment shader (saturate, times 2^bits - 1, round to even, divided back);
- clear colours of UNORM attachments are rounded the same way;
- Dozen's blit and resolve shader rounds its output for an 8- or 16-bit UNORM destination.

Blended draws are left alone: blending happens after the shader, before the conversion. `DZN_UNORM_ROUNDING=false`
turns all three off. A standalone Vulkan test that renders known values into a BGRA8 or RGBA8 attachment found:

| | Before | After |
|---|---|---|
| 1024 values `x / 1023` | 32 one below round-to-nearest | all equal |
| 0.5 | 127 | 128 |
| 1024 values `(k + 0.5) / 255` | 1024 below | 138 below: exactly those whose fp32 product with 255 is k + 0.5, which round to even |
| clear colour (0.25, 0.5, 0.75) | 64, 127, 191 | 64, 128, 191 |

MetalProbe (Xcode-built, iOS 26.5, the RTX 5070 Ti) against Apple's `ref7b-ios26`: 9 of 9 probes equal, both
triangles' checksums included (6 of 9 before: `x86sim-26-gpu`).

`x86sim/simfb-pacing.diff` changes how x86sim's SimFramebuffer stand-in (in the render server, backboardd) paces and
copies frames:

- `SIMFB_MAX_INFLIGHT` defaults to 2 (was 1): the render server may begin a frame while the previous one still waits
  for the GPU;
- `SIMFB_MIN_MS` (default 13): a frame whose GPU work is done is published at once when the last publish is at least
  that old, else at that age; the fixed 60 Hz grid, whose slot a ready frame could just miss (33 ms on screen), is
  gone (`SIMFB_MIN_MS=0` brings it back);
- the copy into the frame ring in `SIMFB_COPY_THREADS` (default 4) slices at once: 12.6 MB took 2.5-3 ms in one memcpy,
  0.6-0.8 ms in four;
- `SIMFB_SURFACE_LOCK=0` by default: the frame is read without IOSurfaceLock/Unlock, an IOKit call to the surface
  server that cost ~1.2 ms per frame (the present already waited for its GPU work's completion, after which the
  surface's pages hold the frame);
- settings from `<device dir>/simfb.env` (`SIMFB_*=value` lines): launchd jobs see only the device's Bootstrap.Child
  environment, which passes SIMFB_HZ alone;
- `SIMFB_TRACE=1`: a 64-byte record per present in `<ring>.trace` (SwapBegin, end of its backpressure wait, SwapSubmit,
  GPU done, publish start and end; superseded and repeated presents flagged).

Build it with the command of x86sim's `build/mac-build-arm64-shims.sh` (clang + ld64.lld, the iPhoneSimulator SDK) and
put it at `host/simfb/arm64/SimFramebuffer.framework/SimFramebuffer` of the data root the phones boot with (a phone
loads it at its next start). Measured on iOS 26.5 on the GPU (2 launches per scenario; bench/baselines/2026-12-09-fluidity):

| | deployed (fl-26-gpu-base) | 2 in flight (fl-26-gpu-inf2) | all of the above + gpu-copyback (fl-26-gpu-lat2) |
|---|---|---|---|
| scroll: frames on screen per second | 53.7 | 59.6 | 57.1 (load up to 19.9) |
| scroll: interval p95 / p99 (ms), hitches per 5 s | 29.6 / 34.0, 19 | 21.9 / 25.9, 0 | 26.3 / 32.9, 3 |
| render server's wait for the GPU per frame (simfb, ms) | 12.8 | 6.7 | 7.4 |
| a frame's age on screen (SwapSubmit -> publish) p50, scroll / animation (ms) | 18.2 / 15.3 | 13.4 / 9.6 | 6.8 / 7.3 |
| core animation: interval p99 (ms), hitches | 60.1, 10.5 | 31.2, 3.0 | 21.8, 0 |
| touch -> pixel p50 (ms), 20 touches | 28.2 | 26.9 | 34.8 (load 19.9) |

Two in flight brings the scroll to 60 frames on screen; the rest shortens how long a frame waits once drawn (a frame
reaches the screen 7 ms after SwapSubmit instead of 15-18). It does not make the intervals more even: without the grid
they follow the render server's own frame starts (their p95 is 24-28 ms in every arm). Fidelity guard with all of it:
see "Fidelity" below.

`x86sim/gpu-copyback.diff`: per command buffer, mtlvk merges the mirrors its commands reach to the GPU before the
commit and back after the completion (gpu-speed.diff). The screen's surface was reached only by the VRAM render
target's copy back: no command reads its device copy, and the copy back writes the texture's rows, so its 12.4 MB
merge to the GPU (two 12.4 MB comparisons) was done for nothing every frame. Encode (CB_COMMIT received -> committed)
p50 1.7-1.9 -> 0.43-0.56 ms, to_gpu 1.3-1.5 -> 0.03 ms (MTLVK_TIMING, 300 command buffers). The merge back stays.
`MTLVK_COPYBACK_TO_GPU=1` restores both ways.

`x86sim/gpu-finish.diff`: metal2vulkan-runtime leaves a pipeline state's `finish_pipeline` to its consumer, and mtlvk
never called it, so every pipeline was made at the first draw or dispatch that used it, on the thread that encodes the
render server's frames. With empty shader caches that was 0.78-1.10 s of waiting per boot and fluidity run (one wait of
0.44-0.77 s during the boot, 121 ms at an app's first launch); with full caches 174-187 ms. Two finisher threads
(`MTLVK_FINISH_THREADS`, 0 = off) now make them as soon as a state is created: 53-56 ms of waiting is left, cold or warm,
all of it pipeline variants and line-topology pipelines that `finish_pipeline` does not make (iOS 27.2 GPU phone,
same binary, finisher off/on alternated: bench/baselines/2026-12-09-fluidity, "Pipelines made when their state is").

`x86sim/fp16-convert.diff`: dynarmic does not translate FEAT_FP16 vector instructions; `fp16.cpp` interprets them,
computing each lane in binary64 and rounding to binary16. Its conversions were `_Float16` casts, which clang lowers on
x86-64 without AVX512-FP16 to libgcc's soft-float `__extendhfsf2` / `__truncsfhf2` / `__truncdfhf2`; their exception
bookkeeping (`__sfp_handle_exceptions`) and the half-to-float conversion took 62 % of the CPU of VideoToolbox's 420f to
BGRA conversion (`vt_Copy_420vf_rgb_BGRA_neon_fp16`, FEAT_FP16 throughout). The new `fp16conv.h` does the three
conversions (half to float; float and double to half, round to nearest even) in integer arithmetic.
`fp16conv_test.cpp` compares them with the casts, built by the same compiler: all 65536 halves, all 2^32 floats,
1.15 million chosen doubles (every half and every midpoint between neighbouring halves with their neighbours up to 4
ulps, specials, NaNs) and 800 million random doubles, 0 differences. AVRepro reading VieLift's 1080x2400 intro as BGRA:
13.5-14.4 fps before, 29.8-36.2 after, on iOS 26.5 (orchard's tree) and 27.2 (the installed translator); frame
checksums identical (bench/baselines/2026-12-09-video). Build `linux/arm64jit` and swap `libarm64jit.so` (above).

`x86sim/fp16-dynarmic.diff`: after `fp16-convert.diff` dynarmic still ended a block at every FADD, FSUB, FMUL, FMAX,
FMIN, FCVTZU and UCVTF of the BGRA conversion for `fp16.cpp` to interpret it (449 million in one 504-frame pass), and
called a host function for every FMLA. The patch translates FADD, FSUB, FMUL (vector and by element), FMAX, FMIN and
FCVTZS / FCVTZU / SCVTF / UCVTF (vector, integer), `.4h` and `.8h`, to new 16-bit IR operations. With AVX2 and F16C
and FPCR at round to nearest without FZ16, they run inline on eight lanes: halves widen to binary32 exactly and
round once back to binary16, which is the correctly rounded half for a sum, difference or product of two halves; the
fused multiply-add rounds its binary32 sum to odd (TwoSum's exact error picks the last bit), so its half is correctly
rounded too, midpoints included. Lanes where x86 and Arm could differ (tiny inexact products: Arm detects tininess
before rounding; NaNs; conversions out of range; infinite multiply-add sums) and any other FPCR go through dynarmic's
exact FP library. It also fixes dynarmic's `FPToFixed`: an unsigned conversion of a negative value that rounds to
zero (FCVTZU of -0.5) raises IXC, not IOC, as Arm rounds before saturating. `fp16jit_test.cpp` runs dynarmic with
and without the inline paths and against `fp16.cpp`: every operand pair of the five binary operations (2^32 each),
every half for the conversions, 2.4 million random vectors per instruction over nine FPCR settings (`.4h`, `.8h`,
every by-element index), 19.7 million FMLA and FMLS vectors sweeping every accumulator, aliased registers and an
eight-instruction kernel: 0 differences in results and FPSR; deliberately broken builds fail it. AVRepro's BGRA pass:
58.1-58.9 fps on iOS 26.5 and 57.0 on 27.2 (29.8-36.2 with `fp16-convert.diff` alone), frame checksums identical
(bench/baselines/2026-12-09-fp16-dynarmic). Translated code changes in no block an AOT image can hold (every block
with these instructions called the host before), so `kCodegenVersion` stays 0x47 and existing images stay valid.
Still interpreted by `fp16.cpp`: FEAT_FP16 comparisons, FABD, FMULX, FMAXNM / FMINNM, pairwise forms, FDIV, the
other conversions and the scalar forms. `X86SIM_A64_FP16_INLINE=0` turns the inline paths off for code translated
after it is set (blocks loaded from an AOT image keep theirs). Build `linux/arm64jit` and swap `libarm64jit.so`.

`x86sim/ipc-reply-spin.diff`: on Darling every Mach trap of a phone's processes (mach_msg, port and timer calls) is
an RPC to darlingserver, one thread for the whole phone: the calling thread sends the request on its socket and
blocks in `recvmsg` for the reply. darlingserver handles a call in ~10 µs, but both sides sleep between calls, and on
WSL2 a sleeping thread is woken on a halted vCPU: the round trip took 40-47 µs at the median, three quarters of it
wake-ups, ~1,500 times a second on VieLift's main thread and ~2,500 on backboardd's render thread during a drag. The
patch adds `ipcspin.cpp`: at start-up, each translated process finds the one `recvmsg` call in Darling's native
`libsystem_kernel` (`dserver_rpc_hooks_receive_message`, matched by its exact bytes and its target, the
`linux_syscall` stub; anything else and nothing is changed) and points it at a function that calls `recvmsg` with
`MSG_DONTWAIT` for up to 60 µs before the blocking call. The reply and the result are the same; only the wait changes.
`X86SIM_A64_IPCSPIN_US` (environment, or `* X86SIM_A64_IPCSPIN_US=N` in the device's `translator.conf`, a
runtime-only setting that leaves the AOT cache key alone) sets the time, 0 turns it off. A file
`<scratch>/a64-ipcspin-us` present at process start is re-read every second, so one booted phone can be measured both
ways. darlingserver's side, a poll of its epoll set for up to 100 µs before it sleeps, is `scripts/x86sim-dsspin.c`,
linked into darlingserver by `scripts/x86sim-ipc-spin.sh install` (darlingserver comes prebuilt with x86sim; its
setting is `$X86SIM_STATE/darlingserver-spin-us`, per phone). Each half alone gave 44-51 frames per second, both
together 59-60 (bench/baselines/2026-12-10-ipc-spin; docs/x86sim.md, "Mach IPC: the wake-ups"). Build
`linux/arm64jit` and swap `libarm64jit.so` (above). iOS 27.2 only here: on iOS 26.5, once its AOT image held its
libraries, Settings' drags gained nothing and hitched more (its translator is built without the patch, and
`X86SIM_IPCSPIN_SKIP="<the iOS 26 Darling trees>" scripts/x86sim-ipc-spin.sh install` keeps their darlingserver
original).

`x86sim/aot-app-heat.diff` (the launcher's `x86sim aot`): app chunks compete with the system libraries for the AOT
image by heat (profile hits per slot byte), as the libraries already did among themselves. An app chunk that found
the image full evicted the coldest library whatever its heat, and was never evicted itself, so every app ever installed
on any phone of a runtime stayed in and the libraries left: on this host the iOS 27.2 image held 75 app chunks (774 MB,
52 of them never run) and 43 library chunks (61 MB; UIKitCore, SwiftUI, SwiftUICore, Foundation, CoreFoundation,
QuartzCore, libobjc and libdispatch all out), and iOS 26.5's was the same. Every process translated those libraries
live: Settings 376K blocks and 2.7 s of translation per cold launch, 2K and 0.1 s once they were back
(bench/baselines/2026-12-10-aot-image; docs/x86sim.md, "The AOT image's system libraries"). Now an app chunk evicts
only chunks colder than itself and is evicted like any other, and a full build leaves out the coldest chunks, apps
included. An app with no room runs live until its runs make it hot. An image already emptied this way needs one
`x86sim aot --device <the phone's device dir> build --full` (24 s here); without `--device` the build leaves out every
app chunk (no phone to find the files in).

One launcher with every patch that touches it, for builds and phones alike: `scripts/x86sim-deploy.sh` checks out
x86sim `0387084b`, applies these in this order (each applies cleanly on the ones before it, checked 2026-12-07) and
builds the launcher:

1. `ios26-patches.diff`
2. `ios26-fidelity.diff`
3. `ios26-touch.diff`
4. `ios26-aot.diff`
5. `swiftbuild-patches.diff`
6. `standin-package-errors.diff`
7. `appintents-xcode.diff`
8. `gpu-start-wait.diff`
9. `host-paths.diff`
10. `serve-quality.diff`
11. `aot-app-heat.diff`

It installs the launcher by a rename (`~/x86sim/deploy/bin/x86sim`, so running phones keep the binary they started
with), writes the wrapper orchard's x86sim backend prefers (`~/x86sim/deploy/x86sim`) and, with `X86SIM_DEPLOY_ROOT`,
makes a private data root's `tools/launcher/target/release/x86sim` a link to it: the path x86sim's own wrappers run.
`gpu-patches.diff` and `gpu-speed.diff` (metal2vulkan, mtlvk) build other programs and are applied on their own.

Apply them like this:

```bash
git -C x86sim checkout 0387084b && git -C x86sim apply ../orchard/patches/x86sim/ios26-patches.diff
# the GPU on WSL2: mtlvk and metal2vulkan (build mtlvk: cd x86sim/linux/mtlvk && cargo build --release)
git -C x86sim apply ../orchard/patches/x86sim/gpu-patches.diff \
  && git -C x86sim apply ../orchard/patches/x86sim/gpu-speed.diff \
  && git -C x86sim apply ../orchard/patches/x86sim/gpu-copyback.diff \
  && git -C x86sim apply ../orchard/patches/x86sim/gpu-finish.diff
# the launcher, after ios26-fidelity.diff (scripts/x86sim-deploy.sh applies its patches in order and builds it)
git -C x86sim apply ../orchard/patches/x86sim/gpu-start-wait.diff
# the translator, alone or after the others (build linux/arm64jit, then swap libarm64jit.so: see above)
git -C x86sim apply ../orchard/patches/x86sim/symbolication-self-suspend.diff \
  && git -C x86sim apply ../orchard/patches/x86sim/symbolication-atlas.diff \
  && git -C x86sim apply ../orchard/patches/x86sim/fp16-convert.diff \
  && git -C x86sim apply ../orchard/patches/x86sim/fp16-dynarmic.diff \
  && git -C x86sim apply ../orchard/patches/x86sim/ipc-reply-spin.diff
# darlingserver's half of the IPC spin (prebuilt in x86sim's Darling tree; phones stopped first)
scripts/x86sim-ipc-spin.sh install
cd mesa-26.1.6 && patch -p1 < ../orchard/patches/mesa/dzn-x86sim.patch \
  && patch -p1 < ../orchard/patches/mesa/dzn-unorm-round.patch \
  && patch -p1 < ../orchard/patches/mesa/dzn-format-features2.patch
meson setup build -Dbuildtype=release -Dprefix=/opt/mesa-dzn -Dvulkan-drivers=microsoft-experimental \
  -Dgallium-drivers= -Dplatforms=x11,wayland -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dllvm=disabled -Dvideo-codecs=
ninja -C build install
```

Then run x86sim with `VK_ADD_DRIVER_FILES=/opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json`. Nothing is installed
system-wide.
