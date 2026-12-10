# Mach IPC wake-ups on x86sim iOS 27.2, night of 2026-12-09/10: evidence

What the IPC spins (`patches/x86sim/ipc-reply-spin.diff`, the translator's side; `scripts/x86sim-dsspin.c` linked into
darlingserver by `scripts/x86sim-ipc-spin.sh`) change in how smooth a phone is. One phone at a time (`orchard-fl-27`,
iOS 27.2 on the GPU: Dozen on the RTX 5070 Ti, the patched simfb and mtlvk of 2026-12-09-fluidity), on the WSL2 host
of the other baselines (Core Ultra 7 255HX, 20 threads), no accessibility runtime in the apps (except in the
transitions, tapped through x86sim's snapshot). Every A/B changes the
spins live on one booted phone (both settings files are re-read every second by processes that found them at their
start), so the arms share the boot, the AOT
image and the app's state. Numbers only; no Apple files, no app code; VieLift is a private app (its drags are
coordinates; the bundle id is passed in `APP`).

Files:

- `abba-vielift.txt`: the first A/B, with the prototypes (darlingserver's spin read `/root/work/ipc/dsspin_us`, the
  translator's `a64-ipcspin-us`): off / server 50 µs / reply 30 µs / both, then the reverse order. Each line: the
  arm (server µs : reply µs), the median frames on screen per second of 3 up and 3 down drags in VieLift's main list
  (constant speed, 1.5 s, `method/dragfps.py` with `vlscreens.py` from 2026-12-09-vielift-screens), hitches, and the
  VM's CPU over the arm.
- `tuning-vielift.txt`: one pass over other settings with the prototypes (anchored by 50:30 at both ends), then the VM's
  CPU at idle on the home screen, 10 s per arm. The last two idle lines (100:60 and 0:0) overlapped a translator build
  (12 jobs) and are not counted.
- `confirm.txt`: the final builds (the defaults, 100 µs / 60 µs, from the installer and the patch), ABBA in VieLift and
  in Apple's Settings, the RPC round trip of VieLift's main thread during a drag (`method/rpclat.py`: tracefs
  `raw_syscalls` of the app's thread and of darlingserver; per call: request to server, server, reply to client), the
  idle CPU, and how long the app had spent translating code itself (`memlog` line on SIGUSR1).
- `fluidity-ab.md`: orchard's `fluidity` corpus app (built on Linux; animation, Core Animation, table scroll, input),
  one launch per scenario per run, runs off / on / on / off (`method/flab.sh`), side by side (`fltab.py` of
  2026-12-09-fluidity).
- `transitions-ab.txt`: Settings push / pop and VieLift's full-screen editor and view switches, off / on / on / off,
  2 rounds per arm (`method/transab.py`, measured as in 2026-12-09-vielift-screens: the tap to the first frame changing
  1000+ rows, then those frames in the next 350 ms). The published script has the app's program label replaced.
- `ios26-settings.txt`: iOS 26.5 (`orchard-fl-26`, its translator built with the same patch): Settings drags, a first
  ABBA right after the boot, then 8 arms after a settle with each half alone too; idle CPU.
- `recheck-after-aot.txt`: the spins again once both AOT images held their system libraries
  (2026-12-10-aot-image): each half alone and both, ABCDDCBA, Settings on iOS 26.5, VieLift and Settings on 27.2
  (`method/recheck.sh`).
- `method/`: `ab.sh` (drag A/B), `idle.sh`, `confirm.sh`, `transab.py`, `recheck.sh`, `flab.sh`,
  `dragfps.py`, `rpclat.py` (round trip of one
  thread's darlingserver calls) and `rpcmix.py` (which calls: `perf record -e syscalls:sys_enter_sendmsg
  --call-graph=fp -t <app>,<render>` during two drags, `perf script -F tid,ip`, symbolized against Darling's
  `libsystem_kernel`).

The call mix during drags (`rpcmix.py`, VieLift's main thread, 5,997 calls in 4 s; backboardd's render thread, 10,228):

| call | app main thread | render thread |
|---|---|---|
| `mach_msg_overwrite` | 59.9 % | 79.9 % |
| port-set extract / insert member | 11.3 % / 11.3 % | — |
| `mk_timer_arm` / `arm_leeway` / `cancel` | 4.8 % / 4.2 % / 3.0 % | — |
| `mach_port_deallocate` | 4.4 % | 4.7 % |
| port construct / guard, `evfilt_machport` knote create | — | 4.1 % each |
| `sq_server_receive`, mod_refs | 1.0 % | 3.2 % |

Before the spins (`rpclat.py`, the app idle in front, 396 calls in 0.5 s; and during drags in the earlier passes):
round trip p50 40-47 µs; with darlingserver's spin alone p50 34 µs, the request reaching the server at once (p50
0 µs) while the reply still took 19 µs (p50) to wake the caller.
