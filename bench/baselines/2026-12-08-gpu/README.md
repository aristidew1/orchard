# iOS 26.5 on the GPU, 2026-12-08: evidence

`x86sim-26-gpu-final-vs-ref9-screens.json` and `...-vs-ref10-ios26.json`: Screens and MetalProbe built on Linux (Xcode
26.6's SDK + Swift 6.3.3), run on Apple's iOS 26.5 runtime on a phone booted on the GPU (Mesa's Dozen with
`patches/mesa/dzn-format-features2.patch`, RTX 5070 Ti through Direct3D 12) through the deployed x86sim, host load 4-5.
Screens 24 of 24 at 99.9 against Apple's `ref9-screens`; MetalProbe 9/9 against `ref10-ios26`. The run that made iOS
26.5 render on the GPU by default in `ios native`. Numbers of orchard's own corpus apps only; no Apple files.
Details: [docs/x86sim.md](../../../docs/x86sim.md), "iOS 26.5 on the GPU".
