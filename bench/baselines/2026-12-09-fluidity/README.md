# Fluidity on the GPU, night of 2026-12-08/09: evidence

The phone's display pipeline on WSL2 (simfb, mtlvk, Dozen; iOS 26.5 and 27.2 on the RTX 5070 Ti), measured with the
`fluidity` corpus app built on Linux (2 launches per scenario, `ios bench run --apps fluidity --repeats 2`) on phones
of their own (`orchard-fl-26`, `orchard-fl-27`, own GPU helper each), and with `inputab.py` for touch latency. Numbers
of orchard's own corpus app only; no Apple files. The display side is read from the phone's frame ring by the harness
(`orchard/backends/x86sim_ring.py`): `display_interval_ms_*` are the intervals between published frames, `display_age`
the time from the render server's SwapSubmit to the publish, `touch_to_pixel` a touch to the first published frame
showing it, `frame_to_pixel` the app's next display-link callback to that frame.

Files:

- `<run>.fluidity.json`: each launch's numbers (fluidity.json); `ios26-arms.md`, `ios27-arms.md`: the summaries side by
  side (medians of the 2 launches; per-launch display fps, ring p99 and hitches below each table).
- `<run>.simfb-trace.txt`: where each published frame's time went, per launch, from the patched simfb's present trace
  (`SIMFB_TRACE=1`): the render server's backpressure wait (begin_wait), its encoding (encode), SwapSubmit to the GPU
  work's completion (gpu), the refresh pacing (vsync_hold), the copy into the ring (copy: surface lock, compare,
  memcpy; memcpy alone), SwapSubmit to the publish.
- `inputab-prio.json` / `.txt`: 12 rounds alternating nice 0 and nice -5 for the display path on one booted phone, 72
  touches each.
- `video-*.json`, `video-*.txt`: the frame numbers the display published while AVRepro played VieLift's intro with its
  frame number drawn in (`vlnum`: one slice as shipped; `vlnum8`: 8 slices).
- `fl-26-gpu-guard-vs-*.json`, `fl-27-gpu-guard-vs-*.json`, `guard-*.txt`: the fidelity guard (Screens and MetalProbe
  against Apple's `ref9-screens` and `ref10-ios26`) with the final simfb and mtlvk.
- `renderer-test.txt`: a phone started without the GPU environment renders on llvmpipe; `ios native run`'s
  `ensure_renderer` restarts it on the GPU.

Runs (iOS 26.5 unless noted; host load = 1-minute load average per launch):

| run | what | load |
|---|---|---|
| `fl-26-gpu-base` | deployed x86sim (upstream simfb, one present in flight, 60 Hz grid; mtlvk with gpu-speed.diff) | 6.2-8.3 |
| `fl-26-gpu-ctl` | this work's simfb build, same settings, trace on (control) | 4.7-12.8 |
| `fl-26-gpu-inf2` | + `SIMFB_MAX_INFLIGHT=2` | 5.8-11.1 |
| `fl-26-gpu-lat` | + `SIMFB_MIN_MS=8`, `SIMFB_COPY_THREADS=4`, mtlvk without the copy-back merge to the GPU | 4.2-8.0 |
| `fl-26-gpu-lat2` | + `SIMFB_MIN_MS=13`, `SIMFB_SURFACE_LOCK=0` | 5.6-19.9 |
| `fl-26-gpu-prio` | lat2 + display path at nice -5 | 4.2-11.6 |
| `fl-27-gpu-base` | iOS 27.2, deployed x86sim | 7.3-15.8 |
| `fl-27-gpu-final` | iOS 27.2, the final simfb defaults, the new mtlvk, nice -5 | 2.4-4.1 |
| `fl-26-gpu-deployed` | after installing both for the data root (x26, deployed root, defaults), nice -5 as `ios native` sets it | see ios26-deployed.md |
| `fl-26-gpu-deployed-grid` | the same with `SIMFB_MIN_MS=0` (simfb.env): the 60 Hz grid back, for the pacing trade-off | see ios26-deployed.md |
| `fl-27-gpu-deployed` | iOS 27.2, deployed root with both, nice -5 | see ios27-deployed.md |

Fidelity guard (Screens built on Linux, one launch per screen; MetalProbe): `fl-26-gpu-guard2` (iOS 26.5, this work's
simfb and mtlvk): Screens 24 of 24 at 99.9 against `ref9-screens` (lowest `tabs-light` 0.988, Apple's own blank shot,
as in `x86sim-26-gpu-final`), MetalProbe 9/9 against `ref10-ios26`. `fl-27-gpu-guard` (iOS 27.2): Screens 24 of 24
at 98.4 against the iOS 26.5 reference (98.4 before), MetalProbe 9/9 (`fl-27-gpu-guard-mp`: rerun alone with a Metal
prefix of its own, `X86SIM_METAL_DPREFIX`, after "Cannot examine the Darling container" stopped its shader build in
the shared prefix, the known limit). `guard-26-cut-by-wsl-shutdown.txt`: the first iOS 26.5 guard, whose last five
launches failed in the 14 s before WSL shut down (01:45:28-01:45:42), not counted.

## WSL memory settings against the stalls (2026-12-09, 10:52-11:52)

`memab.txt`, from `method/memab.sh`: does a different reclaim policy remove the phone-wide stalls that coincide with
the host's memory stalls? A/B/A/B, each round a GPU phone (iOS 27.2, `orchard-memfg-27`) running the fluidity corpus
app (2 launches per scenario) while a second phone (iOS 26.5 on the CPU, `orchard-membg-26`, nice 5) installs and
launches DataKit, Packages and Swift6Lab in a loop; both phones booted fresh each round. A is this host's setting
(swappiness 60, compaction_proactiveness 100, watermark_boost_factor 15000), B the candidate (10, 20, 0);
`vm.min_free_kbytes` stays 1 GB in both. The vm and PSI deltas cover the foreground benchmark only (9-14.5 min).

| round | hitches (6 launches) | display fps, mean | frame gaps > 100 ms (max) | swap-in / swap-out pages | compaction stalls | PSI full |
|---|---|---|---|---|---|---|
| A1 | 28 | 52.6 | 3 (401 ms) | 77 758 / 249 286 | 2 233 | 18.6 s (about 3.4 %) |
| B1 | 0 | 59.6 | 0 (58 ms) | 9 572 / 37 195 | 3 983 | 62.3 s (about 7.2 %) |
| A2 | 8 | 57.9 | 2 (391 ms) | 41 445 / 108 830 | 4 438 | 57.4 s (about 6.8 %) |
| B2 | 7 | 58.3 | 2 (457 ms) | 71 748 / 177 234 | 5 248 | 66.5 s (about 8.9 %) |

No measurable gain from B. A1's hitches came at the run's highest CPU load (7-17, against 4.6-10.5 in the other
rounds; the first round after the background phone's first builds), not with more memory stalls (its PSI "full" is
the lowest of the four). The second pair is even (8 against 7 hitches, 57.9 against 58.3 fps), and gaps of 0.1-0.46 s
appear under both settings. Swap traffic and compaction stalls follow the session's age more than the setting. The
benchmark's launches also took 22-47 s from B1 on under both settings, against about 10 s in A1. A stays.

## Pipelines made when their state is (2026-12-09, 15:13-16:00)

`finish.txt`, from `method/e3.sh` (counters from mtlvk's "mtlvk metrics" line, which SIGUSR1 prints; `method/e2time.py`
splits them by 5 s snapshot). One GPU phone (iOS 27.2, `orchard-fl-27`) running the fluidity corpus app (2 launches per
scenario), one mtlvk binary with `patches/x86sim/gpu-finish.diff`, the finisher switched off with
`MTLVK_FINISH_THREADS=0` (the old behaviour) or left at its default (2 threads). Cold arms start with mtlvk's and Mesa's
shader caches moved aside, so every pipeline is compiled; warm arms keep them.

| arm | caches | waits of the encoding thread for a pipeline | of which on a pipeline not made yet | total wait | longest |
|---|---|---|---|---|---|
| off1 | cold | 115 | 111 | 778 ms | 444 ms |
| on1 | cold | 5 | 1 | 615 ms | 559 ms (the boot's first pipeline) |
| off2 | cold | 115 | 111 | 1102 ms | 769 ms |
| on2 | cold | 4 | 0 | 53 ms | 33 ms |
| warm-off1 | warm | 116 | 112 | 174 ms | 42 ms |
| warm-on | warm | 5 | 1 | 56 ms | 30 ms |
| warm-on2 | warm | 4 | 0 | 54 ms | 35 ms |
| warm-off2 | warm | 116 | 112 | 187 ms | 44 ms |

Without the finisher every pipeline was made at its first draw or dispatch, on the thread that encodes the render
server's frames: in off2, 923 ms of it during the boot (74 pipelines) and 121 ms at the fluidity app's first launch (22).
With it, the pipelines are ready by their first use (on2: 0.04 ms during the boot, 53 ms at the app's launch). Of the
waits left, two per run are pipeline variants (53-57 ms in all; `finish_pipeline` makes only a state's main pipelines)
and two are line-topology pipelines (0.04 ms); on1 and warm-on also had one pipeline still being made when the boot
first drew with it (559 ms cold, 1.6 ms warm).
The finisher makes about ten pipelines no draw uses (126 against 116), off the encoding thread.

The fluidity metrics are the same in every arm (60 fps, p95 16.67 ms; 0-2 hitches per arm, both ways): the scenarios
are measured after launch, when every pipeline exists. What changes is the boot and the first launch of an app, or of a
screen with new shaders. warm-on's first animation and Core Animation launches showed 54 fps on screen; warm-on2 did
not (60 / 59.0), and the app's own frames were at 60 in both.

A first try (15:01-15:08) is not counted: the test binary was named `mtlvk.finish-test`, and x86sim knows its GPU
helper by the process name `mtlvk`, so the phone fell back to lavapipe (37 fps animation, no counters). The binary is
now deployed as a link named `mtlvk` (`~/x86sim/deploy/bin/mtlvk -> mtlvk.fl-20261209-finish`; the previous one,
`mtlvk.fl-20261209`, is kept for a rollback).
