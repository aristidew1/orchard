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
