# Symbolication on x86sim: before and after `patches/x86sim/symbolication-self-suspend.diff`

Console output of our own apps on phones of their own (iPhone 16 Pro; iOS 26.5 `23F77` through orchard's iOS 26 port,
iOS 27.2 `24B8117`), 2026-12-07. "Before": the translator the phones run (26.5: orchard's iOS 26 build,
`/root/x86sim/ios26/dar`; 27.2: the installed x86sim 0.11.0). "After": the same source with the patch (27.2: x86sim
`0387084b` with it), in a private Darling tree. Paths of app containers and the runtime root are shortened.

- `symrepro/`: SymRepro (Objective-C: `backtrace_symbols`, `[NSThread callStackSymbols]`, `dladdr`, CoreSymbolication
  three ways), SwiftSym (Swift's `Thread.callStackSymbols`), libsymdiag (an interposer used once to log Dyld.framework's
  calls and to refuse or fake its `task_suspend`), and the script that builds them on Linux.
- `*-before-symrepro.txt`: `CSSymbolicatorCreateWithPid(getpid())` never returns (the app stops at
  `step=cspid begin`, 0 % CPU; its 120 s watchdog never fires either, the whole task is suspended).
- `ios26.5-before-cspid-trace.txt`: the translator's call trace (`X86SIM_A64_TRACE`) of that step: `task_read_for_pid`
  of itself, `task_info(TASK_DYLD_INFO)` and `mach_vm_read` of Darling's struct through the read port, then
  `task_suspend` of that port.
- `ios26.5-before-cspid-guest-backtraces.txt`: the translator's guest backtrace (`X86SIM_A64_GBT`) of the frozen
  thread: in `task_suspend`, called from Dyld.framework (`scavengeProcess` at `+0x481a0`, from `_dyld_process_info_create`
  at `+0x464d4`), called from CoreSymbolication.
- `ios26.5-diag-suspend-refused.txt` / `-faked.txt`: with libsymdiag, the same call with `task_suspend` refused
  (returns in 305 ms, no owner) or faked (the scavenger runs, still no owner).
- `*-before-kotlinkit-xcode.txt`: the Xcode 26.6 build of KotlinKit (reference run 47728134887) prints 21 of 84 probes,
  then blocks in `kotlin.throwable.stackTrace` on both runtimes.
- `*-after-*.txt`: with the patch. SymRepro's `cspid` returns (0.16 s on 27.2, 0.42 s on 26.5; the translator logs the
  refused self-suspension once); KotlinKit prints 84 / 84, built by Xcode (`kx`), on Linux with the default
  `sourceInfoType` (`kl`), and a local variant (`kv`, not in the corpus) with one more probe,
  `kotlin.throwable.stackTraceTop`: the first lines of `stackTraceToString()`, a function name on every frame, no file
  and line.
- `comparison-*.json`: `ios bench compare` of the patched runs against reference run 47728134887 (Xcode 26.6 on
  Apple's iOS 26.5 Simulator).
