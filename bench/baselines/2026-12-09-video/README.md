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
