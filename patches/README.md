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
| `x86sim/swiftbuild-patches.diff` | x86sim `0387084b` | `x86sim dev setup` on Debian testing / Kali: finds `libxml2.so.16` in the multiarch directory and links it as `libxml2.so.2` (only `/usr/lib`, Arch's layout, was searched), and also checks that `ld.lld` starts (Swift Build runs it and stops otherwise) |
| `x86sim/standin-package-errors.diff` | x86sim `0387084b` | `x86sim tool xcodebuild`: a build that sweetpad stops before Swift Build runs a task now says why, as xcodebuild does. Package resolution prints "xcodebuild: error: Could not resolve package dependencies:" with each reason and exits 74; before, the log ended at "Building workspace … with scheme …" with no error at all (TCA Todos and SyncUps) |
| `x86sim/gpu-patches.diff` | x86sim `0387084b`, metal2vulkan `635a4c21` (`external/metal2vulkan`) | Vulkan 1.2 plus extensions accepted where Vulkan 1.3 was required ("promoted path"), so mtlvk and metal2vulkan run on Mesa's Dozen driver |
| `mesa/dzn-x86sim.patch` | Mesa 26.1.6 release tarball | Dozen (Vulkan on Direct3D 12, for WSL2's GPU): see below |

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

`mesa/dzn-x86sim.patch` adds to Dozen:

- extended dynamic state;
- robustness2 null descriptors;
- Bresenham lines through aliased rasterisation;
- calibrated timestamps;
- maintenance4;
- the extensions metal2vulkan needs.

Apply them like this:

```bash
git -C x86sim checkout 0387084b && git -C x86sim apply ../orchard/patches/x86sim/ios26-patches.diff
cd mesa-26.1.6 && patch -p1 < ../orchard/patches/mesa/dzn-x86sim.patch
meson setup build -Dbuildtype=release -Dprefix=/opt/mesa-dzn -Dvulkan-drivers=microsoft-experimental \
  -Dgallium-drivers= -Dplatforms=x11,wayland -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dllvm=disabled -Dvideo-codecs=
ninja -C build install
```

Then run x86sim with `VK_ADD_DRIVER_FILES=/opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json`. Nothing is installed
system-wide.
