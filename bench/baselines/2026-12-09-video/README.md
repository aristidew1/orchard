# Video on x86sim: decode limits and the FP16 frame conversion (2026-12-09)

Host: Intel Core Ultra 7 255HX (20 threads, AVX2, no AVX-512), WSL2, RTX 5070 Ti through Dozen. Phones on the GPU, one
at a time: `orchard-fl-26` (iOS 26.5, orchard's translator tree) and `orchard-fl-27` (iOS 27.2, the installed one).
App: AVRepro (orchard's video test app) with `vlnum.mp4`, VieLift's intro with its frame number drawn in (1080x2400,
60 fps, H.264 High, one slice per frame), and `vlnum8.mp4` (the same with 8 slices). Decode mode reads the file twice
with AVAssetReader: 420f output (the decoder alone), then BGRA output (decoder plus VideoToolbox's pixel conversion),
and logs a checksum of every 30th frame. Scripts in `method/`.

## The decoder (H264SW.videocodec)

- `profile-decode-1slice.txt` (`x86sim profile`, 6 s while decoding, iOS 26.5): 91 % translated guest code, 3.3 %
  translator, 5.5 % native. One thread does 83 % of the work (the second is AVPlayer's own decode): Apple's software
  decoder decodes a single-slice frame on one thread. 41-46 fps.
- `profile-decode-8slices.txt`: with 8 slices the decoder uses many threads and reaches 76 fps. That profile's
  58 % "translator" is the BGRA pass that started inside the window: the FP16 conversion, below.
- `profile-play-8slices.txt`: plain AVPlayerLayer playback (no video output) runs no pixel conversion in the app
  (translator 2 %): VieLift's intro, shown in a player layer, is limited by the decoder only.
- `knobs.log`: the two translator settings an independent review (OpenAI Codex, read-only on x86sim's translator and
  dynarmic sources, brief in `method/codex-facts.md`) ranked first for this code, 3 decodes each (AVRepro's own
  figure over 504 frames, fps): default 43.7, 46.0, 45.3; `X86SIM_A64_PIN=32,0,31` 37.4, 43.5, 41.2;
  `PIN=32,0,8,31` 42.6, 41.7, 41.6; `SIDE_EXITS=1` 44.4, 43.6, 42.6; `SIDE_EXITS=2` 44.7, 45.7, 42.9. The defaults stay.
  The review found no dynarmic C++ fallback for the decoder's NEON instructions on this host (sshl, tbl, zip/uzp,
  sqxtun, smull, urhadd... are all emitted inline) and estimated its other ideas (get-set elimination across memory
  accesses, shorter saturating narrows, fused cbz/cbnz, immediate shifts, smull2 halves) at a few percent each: far
  from the 1.7x the intro needs. A faster decode needs a native decoder (not started).

## The BGRA conversion (vt_Copy_420vf_rgb_BGRA_neon_fp16)

VideoToolbox converts 420f to BGRA with FEAT_FP16 vector code (it checks `hw.optional.neon_fp16`, true on a Mac as
here; its other variant is not used): `fmla`, `fmax`, `fmin`, `fcvtzu`, `ucvtf`, `fmul`, `fsub`, `fadd` on `.8h`.
dynarmic does not translate FEAT_FP16; x86sim's `fp16.cpp` interprets each such instruction.

- `perf-bgra-before.txt` (host `perf`, cpu-clock, 4 s of the BGRA pass, iOS 26.5): `__extendhfsf2` 31.8 %,
  `__sfp_handle_exceptions` 30.6 %, `fp16_interpret` 18.7 %, dynarmic's block exits 7.4 %, `__truncsfhf2` /
  `__truncdfhf2` 3.9 %, translated code 3.4 %. clang lowers `fp16.cpp`'s `_Float16` casts to libgcc's soft-fp, whose
  exception bookkeeping costs more than the arithmetic.
- `patches/x86sim/fp16-convert.diff` replaces the three conversions (half to float, float to half, double to half,
  round to nearest even) by integer code, checked bit for bit against the casts by `fp16conv_test.cpp`: all 65536
  halves, all 2^32 floats, 1.15 million chosen doubles (every half and every midpoint between neighbouring halves,
  with their neighbours up to 4 double ulps away, both signs, specials, NaNs) and 800 million random doubles: 0
  differences. The library then calls none of the soft-fp routines (95 call sites before).
- `perf-bgra-after.txt`: `fp16_interpret` 32 %, block exits 19 %, the FP16 lane helpers (fused multiply-add, min,
  max, add, rounding) 35 %.

| BGRA pass, fps (`ios26-after.log`, `ios27-before-after.log`) | before | after |
|---|---|---|
| iOS 26.5 | 13.5, 14.0 | 35.1, 29.8 |
| iOS 27.2 | 13.8, 14.4 | 34.6, 36.2 |

The before runs stop at AVRepro's 20 s limit (271-289 of 504 frames). Checksums (`sums-*.txt`): the 420f pass and
every BGRA frame both runs logged are identical before and after, on both systems.

## VieLift's playback with the FP16 translation (`fp16-dynarmic.diff`)

`vielift-translators-ios27.log` (`method/vlcheck.sh`, evening): iOS 27.2 on the GPU (`orchard-fl-27`), the installed
translator swapped between the one before `fp16-dynarmic.diff` (63b8dbde, with `fp16-convert.diff`) and the one with
it (a5fcd6d0), a fresh boot each. Two measurements per translator:

- AVRepro plays `vlnum.mp4` in an AVPlayerLayer, as VieLift does, 3 rounds (`vidplay.sh` and `vidring.py`, in
  `2026-12-09-fluidity/method`). The player's clock runs at rate 1.0 to the end (8.40 s) in every round; the screen
  shows few of the frames.

  | translator | frames shown, per round (of ~350) | longest hold, s | decode 420f, fps | decode BGRA, fps |
  |---|---|---|---|---|
  | before (63b8dbde) | 31, 29, 2 | 4.76, 4.34, 4.57 | 45.2 | ~35 (450 frames in ~12.8 s, cut by the run's end) |
  | with (a5fcd6d0) | 17, 2, 20 | 4.69, 4.48, 4.48 | 43.8 | 56.7 |

- VieLift itself (a local build of the user's app, bundle id not recorded here, freshly installed), launched twice
  for 30 s. `method/ringchange.py` signs every frame the display publishes (a 24-pixel grid below the status bar)
  and counts the content changes, and keeps one frame per second (not archived: the app is private). With both
  translators the same screens come in the same order: about 5 s of black while it launches, its home screen
  briefly, then the welcome screen with the intro video (Bob, then the V, then the logo) and its loop. Content changes
  over the 30 s: 136 and 128 before, 111 and 136 with. The screen holds still for 4.9-5.0 s one to three times
  per launch once the welcome screen is up (once 7.4 s, before), with both translators.

The FP16 translation does not change AVPlayerLayer playback, as `profile-play-8slices.txt` predicts: that path
converts no pixels in the app. The single-slice decoder (41-46 fps for a 60 fps stream) is still what holds the frames.

## VieLift's welcome videos with 8 slices per frame

`method/encode.sh OUT KEYINT` re-encodes VieLift's two welcome videos (intro 8.4 s with audio, loop 6 s; 1080x2400,
60 fps, H.264 High, one slice per frame, keyframes 6 s apart, x264 CRF 21 as shipped) with 8 slices per frame and
otherwise the originals' x264 settings (read from their SEI): CRF 19, High@4.2 as labelled, full-range yuvj420p,
BT.601, the same 504 / 360 frames and timestamps, the audio copied (decoded MD5 identical), the originals' container
durations (`method/mp4dur.py` copies mvhd, tkhd and edit-list durations; ffmpeg's own would end the audio 5 ms
later), moov first. Against the originals: SSIM Y 0.9988 / 0.9981, PSNR Y 53.6 / 52.6 dB (worst frame 49.5 / 50.5
dB), size +7.4 % / +3.1 %. With a keyframe every second as well (`s8k60`): +20.5 % / +30.8 %. Both videos change on
every frame (504 / 360 distinct frames, 59-60 per second on `ringchange.py`'s grid).

`vielift-8slices-ios27.log` (`method/vlenctest.sh`, iOS 27.2, translator a5fcd6d0) and `vielift-8slices-ios26.log`
(`method/vlenctest2.sh`, iOS 26.5, translator cd7f1e0d; its "translator" line prints the 27.2 one), GPU, one boot
each. AVRepro plays the numbered intro in an AVPlayerLayer, 3 rounds (vidring.py starts about a second into the video,
so the first 55-93 numbers are before it):

| file | iOS | frames shown per round | shown per s | longest gap, ms | decode 420f / BGRA, fps |
|---|---|---|---|---|---|
| `vlnum` (1 slice, keyframes at 0 and 6 s) | 27.2 | 33, 31, 19 | 3.6-5.3 | 4455-4907 | 45.2 / 60.8 |
| `vlnum8` (8 slices, same keyframes) | 27.2 | 421, 421, 414 | 59.1-59.2 | 33-37 | 79.5 / 146.5 |
| `vlnum8k60` (8 slices, a keyframe every second) | 27.2 | 415, 415, 415 | 59.0-59.2 | 36-42 | 75.4 / 149.5 |
| `vlnum` | 26.5 | 39, 27 (from frame 360 on), 36 | 6.2 (45.5) | 4572-4855 | 51.9 / 66.0 |
| `vlnum8` | 26.5 | 438, 407, 406 | 59.1-59.3 | 28-34 | 84.7 / 143.6 |

VieLift (copies of a local build, only the two videos replaced), freshly installed, 2 launches of 30 s,
`ringchange.py`; rates after the first 15 s (the welcome screen with the intro, then the loop):

| videos | iOS | screen changes per s | holds of the video |
|---|---|---|---|
| as shipped | 27.2 | 2.5, 3.4 | 4.9-5.0 s, 2-3 per launch |
| 8 slices | 27.2 | 36.8, 36.1 | none; the first launch after install starts the video ~1 s late |
| 8 slices, keyframe every second | 27.2 | 36.3, 35.4 | none (same start) |
| as shipped | 26.5 | 4.3, 4.7 | 4.7-4.9 s, 2-3 per launch |
| 8 slices | 26.5 | 44.2, 44.1 | none |

With 8 slices the decoder keeps ahead of the 60 fps stream on both systems and AVPlayer never falls back to a
keyframe: the frame holds are gone (the earlier 8-slice run on iOS 26.5, `ring-v26s8-2` at 01:23, before the
day's display fixes, still held 4.7 s). AVRepro shows 59 of 60 frames per second; VieLift's welcome screen 36 (27.2)
and 44 (26.5), every frame the display publishes there being a new one: the display publishes no more over that
screen (its buttons over the video; not investigated). The keyframe every second brings nothing measurable, so the
8-slice files without it replaced the originals in the VieLift checkout (uncommitted there; the user's decision).
