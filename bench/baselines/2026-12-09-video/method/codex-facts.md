# Slow H.264 video in an iOS simulator on Linux: facts

## Setup
- x86sim (open source): runs Apple's arm64 iOS 26.5 simulator runtime on Linux x86-64 (Darling for the Darwin
  kernel/userland, plus `libarm64jit`, which translates arm64 guest code to x86-64 with **dynarmic**, A64 frontend,
  x64 backend). `x86sim-arm64jit/jit.cpp` configures dynarmic (fastmem identity-mapped and unchecked, block linking,
  RSB, fast dispatch, code cache, AOT image of pre-translated blocks). `dynarmic/src` is x86sim's dynarmic fork.
- Host CPU: Intel Core Ultra 7 255HX (Arrow Lake, 20 threads). Flags: avx2, avx_vnni, bmi2, fma, gfni, movbe,
  sha_ni, vaes, lzcnt. **No AVX-512.** WSL2. GPU rendering works (RTX 5070 Ti via Mesa Dozen), not the issue.
- x86sim already replaces two hot guest functions with native host code: ASTC texture decode (`astc.cpp`, ARM's
  astc-encoder) and LZFSE decode (`lzfse.cpp`, Apple's open-source reference decoder). Look at how those hooks work.

## Symptom
A 1080x2400, 60 fps, H.264 High profile video, one slice per frame, keyframes at frames 0 and 360, played by
AVPlayer. Apple's software decoder (`/System/Library/VideoCodecs/H264SW.videocodec` in the runtime, arm64, ~1.7 MB of
code, stripped; `VTIsHardwareDecodeSupported(h264) == 0` in the simulator) decodes at **41-43 fps** (AVAssetReader,
504 frames in ~12 s). With 8 slices per frame it decodes at 64-69 fps. AVPlayer then shows every other frame for about
a second and jumps to the next keyframe, holding one frame for ~4.7 s. The display path keeps up (each decoded frame
is on screen within ~7 ms, 60 Hz compositor). Real devices decode in hardware.
- Decode is essentially **one core**: 6060 ms of CPU sampled in 6 s across the app's threads; the app shows 140 % CPU
  in top including other threads. Per frame: ~24 ms translated; 60 fps needs < ~14 ms to leave headroom: ~1.7x.

## Profile while decoding (x86sim profile, 6 s, 1 ms CPU sampling) : profile-decode-6s.txt
- guest code 91.3 %, native library functions 5.5 % (platform_memmove 4.1 %), translator 3.3 %.
  So it is the speed of the translated code, not translation itself. Decode runs on MediaToolbox's figThreadMain ->
  vmc2DecodeUntilHighWaterMet -> vtDecompressionSessionDecodeFrame -> H264SW.
- Hot functions (self time): 0x9cef8 12.5 % (9569 instructions, 0x870-byte stack frame, mostly scalar: likely
  macroblock-level decode/reconstruction), 0x11b60c 6.8 %, 0x9bd54 6.2 % (72 insns), 0x24300 5.9 % (1552 insns,
  branchy byte-table lookups: likely CABAC/syntax decode), 0x9a11c 5.7 % and 0x9a4d4 3.2 % (deblocking: QP averaging,
  `tbl`), 0xc4a0 4.5 % (58 insns), 0x1161cc, 0x117444 (NEON), 0x17f38, 0x16439c ...

## Static instruction mix of the hot functions, weighted by their self time (percent)
add 11.5, ldr 9.8, mov 9.3, str 3.9, ldrb 3.4, cmp 3.3, add.4s 2.8, add.8h 2.5, ldp 2.2, b 2.2, zip1.16b 2.1,
sub 1.8, tbl.16b 1.8, adrp 1.8, b.ne 1.8, lsl 1.6, bl 1.3, sshl.4s 1.2, zip1.8h 1.2, cbz 1.1, strb 1.1, zip2.8h 1.1,
stp 1.0, ldur 0.9, orr 0.9, csel 0.8, mul.8h 0.8, sqxtun.8b 0.8, sqxtun2.16b 0.8, smull.4s 0.8, smull2.4s 0.8,
uzp2.8h 0.8, and 0.8, stur 0.8, subs 0.8, mov.16b 0.8, umaddl 0.8, sxtw 0.7, mul 0.6, zip2.16b 0.6, b.eq 0.6,
lsr 0.6, movi.2d 0.6, sqxtn.4h 0.6, sqxtn2.8h 0.6, ldrh 0.6, ext.16b 0.5, ret 0.5, ushll.8h 0.5, shl.8h 0.4,
sub.8h 0.4, cbnz 0.4, urhadd.8h 0.4, dup.4s 0.3, mov.s 0.3, tst 0.3, strh 0.3, addp.16b 0.3, cset 0.3, neg 0.3,
madd 0.2, rev 0.2, ushr.8h 0.2, and.16b 0.2, asr 0.2, sqshrun.8b 0.2, umov.b 0.2 ...
(static, not executed counts: 0x9cef8 is huge, its mix dominates.)

## Constraints
- Faithful: apps must see Apple's decoder output (same frames, same API behaviour). No mocks, no fake frames, no
  skipping deblocking or lowering quality. Changing the video file is not a simulator fix.
- **Not a big project.** A rewrite of the decoder path (e.g. a native FFmpeg VideoToolbox plugin) is out for now.
  Looking for small, reliable changes: a translator fast path, a configuration knob, a scheduling fix, a native
  replacement of a small, well-defined leaf function with a stable contract, etc.
- Apple's binaries cannot be shared; you get descriptions only.

## Ideas already on my list (give me others, or tell me which of these is wrong or best)
1. Check dynarmic's x64 backend for vector IR ops that take a slow fallback (C++ call) on a host without AVX-512, for
   the NEON instructions above (sshl.4s, sqxtun/sqxtn/sqshrun with the QC flag, tbl, zip/uzp, smull, mul.8h,
   urhadd, addp, ext ...), and add SSE4.1/AVX2 fast paths for those that do.
2. Pre-translate (AOT) the decoder's code; but the translator is only 3.3 % in steady state.
3. kVTDecompressionPropertyKey_ThreadCount or another decoder setting for frame-level threading (single-slice
   streams only parallelise by slices, it seems).
4. Nice/priority/affinity for the decode thread.
