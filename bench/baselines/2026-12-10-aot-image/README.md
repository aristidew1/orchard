# x86sim's AOT image without its system libraries, 2026-12-10: evidence

Why apps on x86sim still translated hundreds of thousands of blocks at every cold launch, and what restoring the system
libraries in the AOT image changes. One phone at a time on the WSL2 host of the other baselines (Core Ultra 7 255HX,
20 threads): `orchard-fl-27` (iOS 27.2, image `jc-24B8117`) and `orchard-fl-26` (iOS 26.5, `jc-23F77`), the GPU path
and the IPC spins of 2026-12-10-ipc-spin on. Numbers only; no Apple files; VieLift is a private app (its bundle id is
passed in `APP_ID` / `APPS`, not recorded).

Files:

- `composition.txt`: what the iOS 27.2 image held (`method/composition.py` over x86sim-aot's `aot/manifest.json`):
  as incremental updates and app installs had left it, after `x86sim aot build --full` (stock launcher, no
  `--device`: every app chunk left out), and after the launcher with `patches/x86sim/aot-app-heat.diff` ran
  `x86sim aot --device <orchard-fl-27> update` (the phone's 9 app chunks placed in free space, nothing evicted).
- `cold-before.txt`, `cold-after-full.txt`, `cold-final.txt`: 3 cold launches each of VieLift and Apple's Settings
  in those three states (`method/coldlaunch.py`: the app terminated, launched by `x86sim launch`, the frames changing
  1000+ rows of the screen over the next 10 s recorded from the display ring, then SIGUSR1 to the app for the
  translator's `memlog` line: blocks in the shared code cache minus the image's, seconds spent translating).
  `first_big_ms` / `last_big_ms`: the first and last such frame after the launch command. `cold-after-full.txt` also
  has VieLift's list drags afterwards.
- `ios26/`: the same on iOS 26.5, with the full build done by the patched launcher for `orchard-fl-26`'s device:
  Settings' cold launches before and after, the image's composition, Settings drags off / on / on / off.
- `method/`: `coldlaunch.py`, `composition.py`, `lever2.sh` (iOS 27.2: stop, full build, boot, launches, drags),
  `lever2-26.sh` (iOS 26.5). `coldlaunch.py` imports `vlscreens.py` of 2026-12-09-vielift-screens.

Where the app's own translation went before (VieLift's `.live` feedback, blocks translated live at some point,
attributed by address to the image's chunks): UIKitCore 24.3 %, SwiftUICore 16.8 %, SwiftUI 7.9 %, CoreFoundation
4.9 %, Foundation 4.4 %, libswiftCore 4.4 %, QuartzCore 3.3 %, CoreText 2.8 %, CoreGraphics 2.7 %, AnimationKit 2.5 %:
all of them chunks whose record said "evicted".
