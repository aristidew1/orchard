# The x86sim path: Apple's own iOS runtime on Linux

The most faithful option orchard has on Linux. The app runs on **Apple's** iOS simulator runtime: Apple's UIKit,
SwiftUI, Foundation, Core Data, Metal and SpringBoard. Nothing is re-implemented, so it behaves the way iOS behaves
by construction. Where it differs from Apple's Simulator on a Mac, the difference comes from the translation layer
(timing, environment, GPU), and the benchmark shows each one.

[x86sim](https://github.com/x86sim/x86sim) (GPL-3.0-or-later) does the heavy lifting:

- a Darling fork for the Mach-O and XNU layer;
- an arm64→x86-64 translator with ahead-of-time images;
- Metal on Vulkan (mtlvk and metal2vulkan), or lavapipe on the CPU.

orchard adds four things:

- a benchmark backend (`--backend x86sim`);
- a port to **iOS 26.5**, the iOS version that GitHub's Macs can serve as a reference;
- GPU rendering on WSL2 through Mesa's Dozen driver (Vulkan on Direct3D 12);
- the measurements below.

## Licence boundary — read first

Apple's simulator runtime, SDK and the Xcode parts x86sim needs (`CoreSimulatorBridge`, `SimulatorHID`) are licensed
for Apple-branded hardware only (*Xcode and Apple SDKs Agreement*, see [LIMITATIONS.md](../LIMITATIONS.md)). This
path is for **personal, experimental use** on the user's own machine:

- `--backend x86sim` is never the default;
- the user downloads Apple's files themselves: the runtime through `x86sim runtime fetch`, and Xcode.xip from
  developer.apple.com with their own Apple ID;
- orchard never commits, uploads or redistributes anything from Apple. The repository holds orchard's code, the
  measurements, and patches to open-source projects (`patches/`), never Apple binaries, headers or screenshots of
  Apple's UI beyond the corpus apps' own screens.

## What works here (measured 2026-12-06)

Host: Windows 11, WSL2 (Kali), Intel Core Ultra 7 255HX (20 threads), RTX 5070 Ti Laptop GPU, 15 GB given to WSL.

| | iOS 27.2 (x86sim upstream) | iOS 26.5 (orchard's port) |
|---|---|---|
| Boots to the home screen | yes (8.5 min the first time; AOT images then make it minutes) | yes |
| Runs apps built by Xcode (arm64 simulator) | yes | yes: 13 corpus and real-world apps |
| Builds on Linux with Apple's SDK (`x86sim tool xcodebuild`) | all 8 corpus apps | runs those builds |
| GPU (RTX 5070 Ti through Dozen) | yes, with patched Dozen + metal2vulkan | not yet measured |
| Apple reference on the same iOS | none: GitHub has no Xcode 27 yet | **yes**: `macos-26`, Xcode 26.6, iOS 26.5 |

### iOS 26.5 against Apple's iOS 26.5 Simulator

The comparison uses the same app binaries. The reference run (`ref7b-ios26`: Xcode 26.6, Swift 6.3.3, iOS 26.5,
GitHub `macos-26`, Apple M1 virtual machine) built the corpus and kept the apps (`--keep-apps`). The x86sim run
(`x86sim-26`) installed exactly those `.app` bundles (`--prebuilt`) on an iPhone 16 Pro running iOS 26.5 under x86sim.
Both runs use:

- the same device name;
- the same locale, time zone and status bar;
- the same harness code.

| Score | Value | Detail |
|---|---|---|
| Framework compatibility | **98.1** | 621 API behaviour probes. DataKit, Packages and Swift6Lab: 100 %. ProbeKit: 99.5 % of 403. ObjCMix: 99.0 % of 104. MetalProbe: 0 of 9 comparable (below) |
| Rendering parity | **99.1** | mean content SSIM over 32 screenshots: Screens 0.988 (24), Resources 0.9999 (6), SwiftUI-Kit 1.000 (2) |
| Stability | **100** | 38/38 runs reproducible, no crash |
| Compilation, runtime (tests), performance | untested on this lane | the apps come from Xcode, without their test bundles (tests: see Tests below). Timings are not comparable without calibration of both hosts |

For comparison, isim (the clean-room backend) scores 86.7 for framework compatibility and 94.1 for rendering
against iOS 18.6.

The remaining differences, all measured:

| Probe / screen | Apple | x86sim | Cause |
|---|---|---|---|
| MetalProbe (9 probes) | Metal device "Apple iOS simulator GPU" | `MTLCreateSystemDefaultDevice()` returns nil in apps | x86sim's Metal device is not offered to apps on the iOS 26.5 runtime yet |
| `system.environment.simulatorKeys` | includes `SIMULATOR_EXTENDED_DISPLAY_PROPERTIES` | missing | x86sim's device launch environment |
| `system.filemanager` | no `NSFileOwnerAccountName` for app container files | present | the Linux user database seen through Darling |
| ObjCMix `error.defaultDescriptions` | "No such file or directory" | "(POSIX error 2 - …)" | the POSIX error text lookup |
| Screens `materials-*` (blur) | — | SSIM 0.80–0.98 | materials are drawn without the GPU's blur here |

### Builds on Linux with Apple's SDK

`x86sim tool xcodebuild` runs Apple's open-source Swift Build with Apple's iOS 27.2 SDK, unpacked from the user's
Xcode.xip (`x86sim dev setup sdk --xip Xcode.xip`). It takes xcodebuild's arguments, and the products are arm64 iOS
simulator apps.

- All 8 corpus apps build: Screens, Swift6Lab, ObjCMix, DataKit, Packages, Resources, ProbeKit and MetalProbe.
- **MetalProbe**'s shaders compile with Apple's own Metal toolchain, run under Darling by x86sim's
  `build/linux-metal.sh`. The toolchain is a public Apple download fetched by `build/metal-toolchain.py`.
  `ORCHARD_X86SIM_METAL=<x86sim checkout>/build/linux-metal.sh` puts it on the build's PATH as `metal` and `metallib`;
  without it, Swift Build stops at "unable to spawn process 'metal'".
- The Linux `default.metallib` matches Xcode's (`linux-metal.sh inspect`):
  - the same five functions (`add_multiply`, `hash_reduce`, `triangle_vertex`, `triangle_fragment`,
    `solid_fragment`);
  - the same AIR 2.6 / MSL 3.1 versions, platform and minimum OS;
  - each function's bitcode is 80–176 bytes smaller: source paths in the line tables.
- The Linux-built apps behave like the Xcode-built ones. Comparing probe outputs on the same device:
  - ProbeKit: 99.8 % of 403 identical;
  - DataKit, Packages and Swift6Lab: 100 %;
  - ObjCMix: 99.0 %.

  The residual comes from the different SDK, 27.2 instead of Xcode 26.6's 26.5.
- **App extensions in Debug** (widgets, share extensions): Xcode 16+ splits a Debug executable into a stub and
  `<Name>.debug.dylib`, and Swift Build links an extension's dylib with
  `-alias _NSExtensionMain ___debug_main_executable_dylib_entry_point`. LLVM's ld64.lld aliases only symbols the link
  defines, and stopped at Foundation's: "TODO: support aliasing to symbols of kind 3". The backend points sweetpad's
  LLVM tools (`SWEETPAD_LLVM`) at a small program that sends such links to `orchard/backends/x86sim_ld.py`, which
  writes what Apple's ld64 writes: a re-export in the export trie,
  `[re-export] ___debug_main_executable_dylib_entry_point (_NSExtensionMain from Foundation)`, and an indirect
  symbol. SwiftUI Kit's bundle then has the same files as Xcode's, its widget is registered with PlugInKit on the
  phone, and dyld on iOS 27.2 resolves the dylib's entry point to Foundation's `NSExtensionMain`, as for the
  Xcode-built dylib.

orchard's `x86sim` backend calls this for `ios bench run --backend x86sim` without `--prebuilt`.

### Tests

Without `--prebuilt`, `ios bench run --backend x86sim` runs an app's tests the way `xcodebuild test` does:

- `x86sim tool xcodebuild … build-for-testing` builds the test bundles and the XCUITest runner on Linux, into the
  app's DerivedData;
- `x86sim test --xctestrun` runs them on the phone: XCTest and Swift Testing hosted in the app, and XCUITest through
  the UI test runner. XCTest's frameworks come from the user's Xcode.xip;
- the outcomes come from x86sim's `results.json`, under the names orchard reads from xcodebuild's log. An expected
  failure (`XCTExpectFailure`) counts as passed, as XCTest itself reports it.

ProbeKit on iOS 27.2 (iPhone 16 Pro, two runs): **14/14 outcomes match Apple's**, against both Xcode 26.6 on
iOS 26.5 and Xcode on iOS 18.6. That is 11 passed, `testIntentionalFailure` failed with its message, `testSkipped`
skipped, and both UI tests (launch, wait for an element, two taps, read a label) passed. A run takes about 115 s:
about 10 s to build for testing, then about 50 s per test target, mostly installing and launching.

- x86sim 0.11.0's `test` looks for XCTest's frameworks only under `~/.config/swiftpm/swift-sdks`, but the Darwin SDK
  is registered under `~/.swiftpm/swift-sdks`, so the backend passes `--platform`. `X86SIM_XCTEST_PLATFORMS`
  overrides it.
- iOS 27 has no Apple reference, so this comparison crosses iOS versions: outcomes only, not timings. Tests on the
  iOS 26.5 phone have not been run yet.
- `--prebuilt` runs no tests: the Xcode reference keeps the app, not its test bundles.

### GPU on WSL2

WSL2 has no native Vulkan driver for NVIDIA. Mesa's **Dozen** (`dzn`) driver implements Vulkan on Direct3D 12, which
WSL exposes through `/dev/dxg`. orchard builds Mesa 26.1.6 with Dozen into `/opt/mesa-dzn`, and installs nothing
system-wide.

Patches were needed on both sides:

- **Dozen**: extended dynamic state, robustness2 null descriptors, Bresenham lines through aliased rasterisation,
  calibrated timestamps and maintenance4 (`patches/mesa/dzn-x86sim.patch`);
- **metal2vulkan and mtlvk**: accept Vulkan 1.2 plus extensions instead of requiring Vulkan 1.3
  (`patches/x86sim/gpu-patches.diff`).

Result:

- x86sim reports "renders on Microsoft Direct3D12 (NVIDIA GeForce RTX 5070 Ti Laptop GPU) · discrete";
- the Screens app renders **the same pixels** as with lavapipe;
- launch times are the same on both paths (3–15 s per screen), because translated CPU code dominates them.

  A first measurement had the materials screen take 481 s on both paths. That was the detection timeout, not
  rendering: `x86sim wait app` never recognises that full-screen blur as an app page and waited its whole 480 s. The
  backend now starts the screenshots at the app's own appear marker.

Use it with `x86.sh --gpu` (sets `VK_ADD_DRIVER_FILES` to Dozen's ICD and points x86sim at the patched mtlvk).

## Setting it up (this machine's recipe)

1. **x86sim 0.11.0**: download the AppImage from the project's releases and check it against `SHA256SUMS`. Run it with
   `APPIMAGE_EXTRACT_AND_RUN=1`, because WSL lacks FUSE.
2. **Developer tools**: run `x86sim dev setup swift`, which installs Swift 6.4 for x86sim's build tools, then
   `apt install` the libraries it asks for. Keep x86sim's Swift first on PATH, ahead of any other Swift in
   `/usr/local/bin`.
3. **iOS 27.2**: `x86sim runtime fetch 24B8117`. Decrypting it needs `ipsw` on PATH.
4. **Xcode.xip**: download Xcode 27.2 from developer.apple.com (free Apple ID, sign-in by the user), then run
   `x86sim dev setup sdk --xip Xcode_27.2.xip`. This provides `CoreSimulatorBridge` and `SimulatorHID`, needed to
   install apps and send input, and the iOS SDK for Linux builds.
5. **iOS 26.5** (orchard's port; x86sim 0.11.0 only accepts 27.x):
   - build x86sim's launcher and `libarm64jit` from source with `patches/x86sim/ios26-patches.diff`
     (`runtimefetch` accepts 26.x; translator fixes for the 26.5 runtime);
   - `x86sim runtime fetch 23F77`;
   - iOS 26.5's simulator runtime ships no dyld shared cache, so build it with **Apple's own**
     `update_dyld_sim_shared_cache` from that runtime, run under x86sim's translator on the 27.2 runtime
     (`tools/simcache` in the patched tree);
   - run the iOS 26.5 phone through a wrapper that points `X86SIM_ROOT` / `X86SIM_PREFIX` at the private tree and turns
     off automatic AOT runs.

   `patches/x86sim/ios26-fidelity.diff` adds the launch-environment fixes from the fidelity work.
6. **GPU (optional)**: build Mesa with `-Dvulkan-drivers=microsoft-experimental -Dplatforms=x11,wayland` and the Dozen
   patch, then build mtlvk with `patches/x86sim/gpu-patches.diff`.
7. **Metal shaders in Linux builds (optional)**: in an x86sim checkout, run `python3 build/metal-toolchain.py fetch`.
   It downloads Apple's public Metal toolchain (about 840 MB, no Apple ID) and needs a MacOSX.sdk under `sdks/`,
   taken from the Xcode.xip setup. Then set `ORCHARD_X86SIM_METAL=<checkout>/build/linux-metal.sh`.
8. **orchard**: point it at the x86sim command with `ORCHARD_X86SIM=<AppImage or wrapper>`, then run:

   ```bash
   ios bench run --backend x86sim --os 26 --prebuilt bench/results/<Xcode reference run>   # Xcode-built apps
   ios bench run --backend x86sim --os 26                                                # built on Linux
   ios bench compare bench/results/<x86sim run> --reference bench/results/<Xcode reference run>
   ```

## Everyday use: `ios native`

```bash
export ORCHARD_X86SIM=/path/to/x86sim-0.11.0-x86_64.AppImage     # or the iOS 26.5 wrapper (step 5)
ios native run -project MyApp.xcodeproj -scheme MyApp --os 26    # Linux build with Apple's SDK, phone, install, launch
ios native run --app MyApp.app --os 27 --console                 # an app built elsewhere; follow its output
ios native x screenshot shot.png                                 # any x86sim command on the same phone
ios native x logs com.example.MyApp --follow
ios native x ui appearance dark
ios native stop
```

- The phone is `orchard-<model>-<os>`: by default `orchard-iphone16pro-26`, on the newest installed runtime of that iOS
  version.
- `--gpu` starts the phone with the Vulkan driver named by `ORCHARD_X86SIM_GPU_ICD` and, optionally, the patched mtlvk
  named by `ORCHARD_X86SIM_MTLVK`.
- `x86sim serve` shows the phones in a browser at `http://127.0.0.1:7380`; WSL forwards it to Windows.

## Known limits

- **Speed**: translated code runs several times slower than native. The first boot of a runtime takes minutes,
  launches take seconds, and the blur-heavy materials screen takes minutes. The backend allows 4× the Mac timeouts
  and waits for the app's frame before taking screenshots.
- **Metal inside apps on iOS 26.5**: no device yet (see above). Metal works on 27.2 through x86sim's own path.
- **Tests**: measured on iOS 27.2 only, against references on other iOS versions (see Tests above). Runs with
  `--prebuilt` run no tests.
- **iOS 27 has no Apple reference** until GitHub's images get Xcode 27, so iOS 27.2 results are labelled as
  unreferenced.
- **Appearance switches**: on iOS 26.5, switching to dark appearance has restarted the device's UI more than once.
  This is under investigation.
