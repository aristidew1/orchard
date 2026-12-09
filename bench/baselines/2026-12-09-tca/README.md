# TCA examples for iOS 26.5, and the iOS 26.5 corpus with internet (2026-12-09)

Host and setup as in docs/x86sim.md (iOS 26.5 phone `orchard-bench-iphone16pro-26` on the GPU, mtlvk with
`gpu-finish.diff`, the display-priority keeper running). References: `ref8-ios26` (Xcode 26.6, run 47753940263),
`ref9-screens`, and `ref11-kotlin-ios26` (Xcode 26.6, KotlinKit only, run 48321562606).

- `tca633.py`: the experiment before the backend change: TCA Todos built with orchard's iOS 26 environment and argv,
  plus a PATH directory whose `swift` is Swift 6.3.3 (its `dump-pif` with `--build-system swiftbuild`) and a swbuild
  that takes that directory off its PATH. Steps: resolution with Swift 6.3.3 alone failed "PIF generation is not
  applicable to the native build system"; with `--build-system swiftbuild` Swift Build failed "Unexpected toolchain
  layout for Swift installation path"; with both fixes BUILD SUCCEEDED (154 s).
- `q1209-26-gpu-b-vs-ref8-ios26.json`, `q1209-26-gpu-b-vs-ref9-screens.json`: the whole corpus after the backend
  change (packages resolved with the build's Swift): compilation 85.7 (12 of 14: the TCA examples were still built
  with the registered SDK, the second bug, below), framework 99.7, rendering 98.7 (99.9 against `ref9-screens`; the
  appearance-switch failures of the morning's run did not recur), tests 100, stability 100, performance 45.8.
- `q1209-26-tca-vs-ref8-ios26.json`: TCA Todos and SyncUps after the second fix (build-only apps built for the run's
  iOS, `run_os`): compilation 2 of 2, Todos 199.0 s and SyncUps 137.8 s (Xcode on GitHub's Mac 553.7 and 575.5 s),
  imported symbols 0.9973 and 0.9883 of Xcode's (Xcode's SyncUps is instrumented for code coverage: the profile
  runtime's libc imports), linked dylibs 0.97 (`libswift_DarwinFoundation2.dylib` in Xcode's only).
- `q1209-26-gpu-b-kotlinkit-vs-ref11-kotlin-ios26.json`: KotlinKit against the new reference: 81 of 81 scored probes
  identical; `info.kotlin.throwable.stackTraceFrames` (not scored) identical, no file and line on either side.
