# Stability on iOS 26.5, 2026-12-08: evidence

`stab-26-after-vs-ref10-ios26.json`: MetalProbe and Swift6Lab (built on Linux, 5 repeats, run on Apple's iOS 26.5
runtime under x86sim, host load 15-31) after the two probes were made deterministic (commits 8e16884 and 7878d18),
against Apple's refreshed reference `ref10-ios26` (Xcode 26.6, iOS 26.5 Simulator, GitHub `macos-26`, run
48056229096). Framework 100 (43/43 scored probes), stability 2/2 apps. Numbers of orchard's own corpus apps only; no
Apple files. The causes and measurements are in [docs/x86sim.md](../../../docs/x86sim.md) ("Stability: two races in
the probes").
