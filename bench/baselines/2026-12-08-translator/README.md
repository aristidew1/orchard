# The dyld atlas in x86sim's translator, and where launches spend their time (2026-12-08)

Console output of our own apps on phones of their own (iPhone 16 Pro; iOS 26.5 `23F77` through orchard's iOS 26 port,
`orchard-tr-26`; iOS 27.2 `24B8117`, `orchard-tr-27`), each on a private copy of its Darling tree whose libarm64jit is
the translator under test: iOS 26.5 `7454e109` (orchard's iOS 26 translator tree + `symbolication-atlas.diff`), iOS
27.2 `cdd3c1a8` (x86sim `0387084b` + `symbolication-self-suspend.diff` + `symbolication-atlas.diff`). "Before" is
`../2026-12-07-kotlin/symbolication/` (the translators then installed, be955788 / 5f3e869a).

- `atlasprobe/`: AtlasProbe, SymRepro's steps plus `cap` (libatlascap hex-dumps any freed heap block holding
  "process.plist": Dyld.framework's own archive encoder output), `atlas` (the compact image info TASK_DYLD_INFO's struct
  names), `oso` (stat of the object file the debug map names), `cstrace` (the files CoreSymbolication opens), and
  `aarcheck.py`, which decodes such a dump and checks the CRC-32C attribute.
- `ios26.5-dyld-scavenger-archive-*`: the archive Dyld.framework's scavenger wrote with the installed translator
  (no atlas): one entry `process.plist`, attribute `com.apple.dyld.crc32c` = entry length + CRC-32C of the entry before
  it (residue 0x48674bc7), and a snapshot listing Darling's x86_64 dyld and arm64host as the process's images.
- `ios26.5-after-atlasprobe.txt`, `ios27.2-after-atlasprobe.txt`: CSSymbolicatorCreateWithTask(mach_task_self()) and
  CreateWithPid(getpid()) find AtlasProbe (cs_lookups), UIKitCore (UIApplicationMain) and libsystem_malloc (malloc),
  and the source line main.m:126:0 (debug map in ld64's layout, the object file reachable through host-paths.diff).
- `ios26.5-atlas-v1-lld-debug-map-atlasprobe.txt`: owners found, no source line, with ld64.lld's debug map layout;
  `ios26.5-lld-debug-map-file-trace.txt`: CoreSymbolication opened obj/main.o all the same;
  `ios26.5-ld64-debug-map-atlasprobe.txt`: the same binary with N_SO split and N_BNSYM / N_ENSYM: main.m:126:0.
- `ios26.5-static-library-member-file-trace.txt`: with main.o linked from libmain.a, CoreSymbolication checks
  access("…/libmain.a(main.o)") = -1 and reads nothing more: no source line.
- `ios26.5-kotlinkit-variant-full-trace.txt`: a local KotlinKit variant (one more probe printing
  Throwable.stackTraceToString() whole) built on Linux through the backend: Swift frames with file, line and column,
  Kotlin frames (static KotlinKitCore.framework) with function names; `…-with-dsym.txt`: with a dSYM made by
  dsymutil next to the installed app, the Kotlin frames read (Throwable.kt:30:51), (Probes.kt:206:36), ...
- `ios26.5-after-backtrace.txt`, `ios26.5-after-swiftsym.txt`: backtrace_symbols, [NSThread callStackSymbols] and
  Swift's Thread.callStackSymbols as before (no CoreSymbolication there).
- `ios26.5-launch-timings.txt`: seconds from `x86sim launch` to ORCHARD-PROBE-BEGIN / -DONE, the first launch after
  an install and two more, with the process's page faults and CPU seconds and its translator's statistics (SIGUSR1:
  live-translated code and translation time):
  - `ab-stock-*` / `ab-atlas-*`: the KotlinKit variant with the installed translator (be955788) and with 7454e109,
    alternating;
  - `aot-on-*` / `aot-off-*`: ProbeKit (Xcode 26.6's build, ref8-ios26) installed with x86sim's install-time AOT of
    the app's code (default) and without (`X86SIM_APP_AOT=0`), alternating.
- `comparison-*.json`: `ios bench compare` against ref8-ios26 of `ios bench run --backend x86sim --apps kotlinkit
  probekit objcmix --repeats 2` (apps built on Linux, through the linker change) on the phones above:
  - `tr-atlas-26`: KotlinKit 81/81, ObjCMix 99.0 % of 104 (number.objCType, the 27.2 SDK), ProbeKit 99.5 % of 404:
    system.bundle.infoKeys as before, and system.environment.values, the phone's name (orchard-tr-26, not
    orchard-bench-iphone16pro-26); 14/14 test outcomes, 3/3 runs stable;
  - `tr-atlas-27`: KotlinKit 81/81, ObjCMix 99.0 %, ProbeKit 97.2 %, 12/14 test outcomes (the UI test runner's
    launch got "no answer in 50 s"; uikit.application read applicationState 1, inactive);
  - `tr-stock-27-probekit` (the installed 27.2 translator, 5f3e869a) and `tr-atlas-27b-probekit` (cdd3c1a8 again):
    ProbeKit 97.4 % with the same 9 differing probes (iOS 27 against Apple's iOS 26.5) and 14/14 test outcomes
    each: the two differences of `tr-atlas-27` did not come back.
- In ProbeKit's process no atlas is built at all (X86SIM_A64_ATLAS_LOG=1: 0 lines; it never asks for its own
  TASK_DYLD_INFO and never loads Dyld.framework); AtlasProbe's builds one (10 images outside the shared cache, 591
  in it, 4,008 bytes).
