# FEAT_FP16 vector instructions translated by dynarmic (2026-12-09)

Host and phones as in [2026-12-09-video](../2026-12-09-video/README.md): Intel Core Ultra 7 255HX (AVX2, F16C, FMA, no
AVX-512), WSL2, phones on the GPU, one at a time: `orchard-fl-26` (iOS 26.5, orchard's translator tree) and
`orchard-fl-27` (iOS 27.2, the installed translator). Patch: `patches/x86sim/fp16-dynarmic.diff` (x86sim `0387084b`'s
dynarmic; written by `method/dynfp16patch.py`).

## Why

After `fp16-convert.diff`, VideoToolbox's 420f -> BGRA conversion (`vt_Copy_420vf_rgb_BGRA_neon_fp16`) still ran
through x86sim's FEAT_FP16 interpreter: dynarmic ended a block at every `fadd`, `fsub`, `fmul`, `fmax`, `fmin`,
`fcvtzu`, `ucvtf` on `.8h` (449 million interpreted instructions in one 504-frame pass, counted with a temporary
histogram build), and its own `fmla` called a host function per instruction (`VectorHalfMulAdd`, 19 % of the pass).

## What the patch does

- Decoder: FADD, FSUB, FMUL (vector and by element), FMAX, FMIN, FCVTZS / FCVTZU / SCVTF / UCVTF (vector, integer),
  `.4h` and `.8h`, translated to new 16-bit IR operations (were `Term::Interpret`).
- x64, FPCR at round to nearest without FZ16, AVX2 + F16C (+ FMA for FMLA / FMLS): inline. Halves widen to binary32
  exactly, eight lanes run at once, `vcvtps2ph` rounds once to binary16. A sum, difference or product of two halves
  rounded through binary32 is the correctly rounded half (24 >= 2 x 11 + 2 bits); the fused multiply-add's exact
  product is added and the binary32 sum rounded to odd (TwoSum's exact error picks the last bit), which then rounds
  to the correct half, midpoints included. FPSR flags come from MXCSR (F16C's flags, its overflow threshold and
  its indifference to FTZ / DAZ measured with `method/f16c_probe.cpp`, see the patch's comment).
- Lanes where x86 and Arm could differ take the slow path, which recomputes the vector with dynarmic's exact FP
  library: tiny inexact products and multiply-add results (Arm detects tininess before rounding, x86 after), NaNs
  (Arm's NaN order, default NaN), conversions out of range, infinite multiply-add sums. So does any other FPCR.
- `FPToFixed` (dynarmic's FP library): an unsigned conversion of a negative value that rounds to zero (FCVTZU of
  -0.5) now raises IXC, not IOC: Arm rounds before it saturates.
- `X86SIM_A64_FP16_INLINE=0` turns the inline paths off.
- `kCodegenVersion` stays 0x47: every block that held one of these instructions called the host before (the
  interpreter terminal, `VectorHalfMulAdd`), so no block in an AOT image changes and the 1.4-1.7 GB images stay
  valid. A first build bumped it; that was undone.

Other FEAT_FP16 instructions are still interpreted by `fp16.cpp`: comparisons (FCMGE, FCMGT, FCMLE, FCMLT, FACGE,
FACGT), FABD, FMULX, FMAXNM / FMINNM, pairwise forms (FADDP, FMAXP, FMINP, ...), FDIV, the FCVTN* / FCVTM* /
FCVTA* / FCVTP* conversions and the scalar forms.

## Tests (`jit-test-full.log`, `method/fp16jit_test.cpp`, `method/fp16jit.sh`)

Each test runs the same instructions three ways: dynarmic as deployed (inline paths), dynarmic with the inline paths
off (every lane through the exact FP library), and `fp16.cpp`'s lane functions (x86sim's interpreter, results only).
Results and FPSR must be equal between the first two; results equal to the third where it models the FPCR.

- every operand pair of FADD, FSUB, FMUL, FMAX, FMIN (2^32 each); every half for FCVTZU, FCVTZS, UCVTF, SCVTF;
- 2.4 million random vectors per instruction (13 forms: the above, FMLA, FMLS, FMLA and FMUL by element at every
  index), weighted toward special values, `.4h` and `.8h`, nine FPCR settings (rounding modes, FZ16, DN, FZ);
- FMLA and FMLS sweeps: 2400 random (a, b) pairs, each with all 65536 accumulators (19.7 million vectors each);
- aliased registers (7 forms) and an eight-instruction kernel shaped like the BGRA conversion;
- no interpreter fallback.

Result: 0 differences. Mutation checks (built and run in quick mode): computing FADD as a subtraction gives 3.2
million failures, dropping the round-to-odd step of FMLA gives 135 (random), 120 (FMLS), 97 (by element), 10 and
530 (sweeps): the tests reach the inline paths and their midpoint cases.

## Video: AVRepro's BGRA pass (decode mode, VieLift's 1080x2400 intro, 504 frames)

| BGRA pass, fps | `fp16-convert.diff` alone | first build | `fp16-dynarmic.diff` |
|---|---|---|---|
| iOS 26.5 | 35.1, 29.8 | 52.5, 51.1 | 58.1, 58.9 |
| iOS 27.2 | 34.6, 36.2 | | 57.0, 57.0 |

The first build (`ios26-first-build.log`) sent a whole FMLA vector to the slow path when one lane's binary32 sum
fell on a midpoint between two halves: dynarmic's FP library then took 50 % of the pass. Rounding to odd removed
that slow path. Frame checksums (`sums-ios26.txt`, `sums-ios27.txt`): the 420f pass and the BGRA pass are identical
to `fp16-convert.diff`'s ([2026-12-09-video](../2026-12-09-video/)) on both systems, in both runs. Profiles
(`perf-bgra-ios26.txt`, `perf-bgra-ios27.txt`): 96-97 % translated code (live and from the AOT image), the
translator below 1 %, no FP16 interpreter or FP library left. The BGRA pass now runs faster than the 420f pass before
it in the same runs (42-45 fps); not investigated.

`ios26-first-build.log` prints `translator 63b8dbde` (the iOS 27 translator's checksum): `vfp16c.sh` lost `OS`
after sourcing `fl-env.sh` (a prefix assignment to `.` is undone when it returns) and only its display used it; the
phone ran the new iOS 26 translator (`8c20131f`, installed two lines above; the profile shows its new functions).
`method/vfp16c.sh` is the fixed script.

## Files

- `method/dynfp16patch.py`: writes the patch into a dynarmic tree; `method/dynbuild.sh` builds libarm64jit on a
  patched copy; `method/dynsync.sh` copies the tested tree into the iOS 26 / 27 translator trees, rebuilds them and
  writes the diff; `method/dyndeploy.sh` installs a translator (by a rename, keeping the previous one) and runs
  `method/vfp16c.sh` (boot, AVRepro decode twice, perf during the first BGRA pass, checksums).
- Translators: iOS 26.5 `cd7f1e0d` (was `81e77036`), iOS 27.2 `a5fcd6d0` (was `63b8dbde`); the previous ones are kept
  as `libarm64jit.so.pre-dynfp16`.
