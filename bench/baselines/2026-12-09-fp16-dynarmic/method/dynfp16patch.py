"""dynfp16patch.py DYNARMIC_ROOT: x86sim's dynarmic translates the FEAT_FP16 vector instructions VideoToolbox's BGRA
conversion and RenderBox run (FADD, FSUB, FMUL vector and by element, FMAX, FMIN, FCVTZS/FCVTZU and SCVTF/UCVTF vector
integer, .4h/.8h) instead of ending the block in an interpreter fallback, and FMLA/FMLS .8h run inline instead of
calling a host function. Every edit asserts its anchor occurs exactly once."""
import re
import sys

root = sys.argv[1].rstrip("/") + "/src/dynarmic/"


def edit(rel, fn):
    p = root + rel
    s = open(p).read()
    t = fn(s)
    assert t != s, rel
    open(p, "w").write(t)


def once(s, old, new):
    assert s.count(old) == 1, (old[:80], s.count(old))
    return s.replace(old, new)


# 1. decoder
def decoder(s):
    for name in ["FADD_1", "FSUB_1", "FMUL_vec_1", "FMAX_1", "FMIN_1", "FMUL_elt_3", "FCVTZS_int_3", "FCVTZU_int_3",
                 "SCVTF_int_3", "UCVTF_int_3"]:
        s = once(s, "//INST(%s," % name, "INST(%s," % name)
    return s


edit("frontend/A64/decoder/a64.inc", decoder)

# 2. translators
THREE_SAME = """
// x86Sim: FEAT_FP16 FADD / FSUB / FMUL / FMAX / FMIN (vector, .4h / .8h), on the 16-bit IR operations (the x64 emitter
// computes them with F16C: emit_x64_vector_floating_point.cpp)
bool TranslatorVisitor::FADD_1(bool Q, Vec Vm, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    const IR::U128 operand1 = V(datasize, Vn);
    const IR::U128 operand2 = V(datasize, Vm);
    V(datasize, Vd, ir.FPVectorAdd(16, operand1, operand2));
    return true;
}

bool TranslatorVisitor::FSUB_1(bool Q, Vec Vm, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    const IR::U128 operand1 = V(datasize, Vn);
    const IR::U128 operand2 = V(datasize, Vm);
    V(datasize, Vd, ir.FPVectorSub(16, operand1, operand2));
    return true;
}

bool TranslatorVisitor::FMUL_vec_1(bool Q, Vec Vm, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    const IR::U128 operand1 = V(datasize, Vn);
    const IR::U128 operand2 = V(datasize, Vm);
    V(datasize, Vd, ir.FPVectorMul(16, operand1, operand2));
    return true;
}

bool TranslatorVisitor::FMAX_1(bool Q, Vec Vm, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    const IR::U128 operand1 = V(datasize, Vn);
    const IR::U128 operand2 = V(datasize, Vm);
    V(datasize, Vd, ir.FPVectorMax(16, operand1, operand2));
    return true;
}

bool TranslatorVisitor::FMIN_1(bool Q, Vec Vm, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    const IR::U128 operand1 = V(datasize, Vn);
    const IR::U128 operand2 = V(datasize, Vm);
    V(datasize, Vd, ir.FPVectorMin(16, operand1, operand2));
    return true;
}

bool TranslatorVisitor::FMLA_vec_2("""
edit("frontend/A64/translate/impl/simd_three_same.cpp",
     lambda s: once(s, "\nbool TranslatorVisitor::FMLA_vec_2(", THREE_SAME))


def by_element(s):
    s = once(s, """    // TODO: We currently don't implement half-precision paths for
    //       regular multiplies and extended multiplies.
    const IR::U128 result = [&] {
        switch (extra_behavior) {
        case ExtraBehavior::None:
            break;
""", """    // TODO: We currently don't implement half-precision paths for
    //       extended multiplies.
    const IR::U128 result = [&] {
        switch (extra_behavior) {
        case ExtraBehavior::None:  // x86Sim: FMUL (by element, FEAT_FP16)
            return v.ir.FPVectorMul(esize, operand1, operand2);
""")
    return once(s, "bool TranslatorVisitor::FMUL_elt_4(", """bool TranslatorVisitor::FMUL_elt_3(bool Q, Imm<1> L, Imm<1> M, Imm<4> Vmlo, Imm<1> H, Vec Vn, Vec Vd) {
    return FPMultiplyByElementHalfPrecision(*this, Q, L, M, Vmlo, H, Vn, Vd, ExtraBehavior::None);
}

bool TranslatorVisitor::FMUL_elt_4(""")


edit("frontend/A64/translate/impl/simd_vector_x_indexed_element.cpp", by_element)

TWO_REG = """// x86Sim: FEAT_FP16 FCVTZS / FCVTZU / SCVTF / UCVTF (vector, integer, .4h / .8h)
bool TranslatorVisitor::FCVTZS_int_3(bool Q, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    V(datasize, Vd, ir.FPVectorToSignedFixed(16, V(datasize, Vn), 0, FP::RoundingMode::TowardsZero));
    return true;
}

bool TranslatorVisitor::FCVTZU_int_3(bool Q, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    V(datasize, Vd, ir.FPVectorToUnsignedFixed(16, V(datasize, Vn), 0, FP::RoundingMode::TowardsZero));
    return true;
}

bool TranslatorVisitor::SCVTF_int_3(bool Q, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    V(datasize, Vd, ir.FPVectorFromSignedFixed(16, V(datasize, Vn), 0, ir.current_location->FPCR().RMode()));
    return true;
}

bool TranslatorVisitor::UCVTF_int_3(bool Q, Vec Vn, Vec Vd) {
    const size_t datasize = Q ? 128 : 64;
    V(datasize, Vd, ir.FPVectorFromUnsignedFixed(16, V(datasize, Vn), 0, ir.current_location->FPCR().RMode()));
    return true;
}

bool TranslatorVisitor::FCVTZS_int_4("""
edit("frontend/A64/translate/impl/simd_two_register_misc.cpp",
     lambda s: once(s, "bool TranslatorVisitor::FCVTZS_int_4(", TWO_REG))

# 3. IR: opcodes, emitter, FPSR classification
NEW = ["FPVectorAdd", "FPVectorFromSignedFixed", "FPVectorFromUnsignedFixed", "FPVectorMax", "FPVectorMin",
       "FPVectorMul", "FPVectorSub"]


def opcodes(s):
    for n in NEW:
        m = re.search(r"^OPCODE\(%s32,.*\n" % n, s, re.M)
        assert m and s.count("OPCODE(%s32," % n) == 1, n
        line = m.group(0)
        s = s.replace(line, line.replace("%s32," % n, "%s16," % n) + line)
    return s


edit("ir/opcodes.inc", opcodes)


def ir_emitter(s):
    for n in NEW:
        m = re.search(r"    case 32:\n        return Inst<U128>\(Opcode::%s32, (.*)\n" % n, s)
        assert m and s.count("Opcode::%s32," % n) == 1, n
        s = s.replace(m.group(0), "    case 16:\n        return Inst<U128>(Opcode::%s16, %s\n" % (n, m.group(1)) + m.group(0))
    return s


edit("ir/ir_emitter.cpp", ir_emitter)


def micro(s):
    # ReadsFromAndWritesToFPSRCumulativeExceptionBits (the binary32 opcodes are there, except Max / Min: the 16-bit
    # ones go in all the same, a signalling NaN raises IOC)
    for n in NEW:
        anchor = "    case Opcode::%s32:\n" % n
        if s.count(anchor) == 1:
            s = s.replace(anchor, "    case Opcode::%s16:\n" % n + anchor)
        else:
            assert s.count(anchor) == 0, n
            s = once(s, "    case Opcode::FPVectorMulAdd16:\n", "    case Opcode::FPVectorMulAdd16:\n    case Opcode::%s16:\n" % n)
    return s


edit("ir/microinstruction.cpp", micro)

# 4. FPToFixed: Arm rounds before it saturates (shared/functions/float/fptofixed: int_result = RoundDown(value), the
# rounding mode's increment, then SatQ): an unsigned conversion of a negative value that rounds to zero returns 0 with
# IXC only (FCVTZU of -0.5); dynarmic returned 0 with IOC for every negative value
edit("common/fp/op/FPToFixed.cpp", lambda s: once(s, """    if (sign && unsigned_) {
        FPProcessException(FPExc::InvalidOp, fpcr, fpsr);
        return 0;
    }
""", """    if (sign && unsigned_) {
        // x86Sim: Arm rounds first, then saturates: a negative value that rounds to zero gives 0 with IXC only
        // (FCVTZU of -0.5), one that rounds to -1 or below gives 0 with IOC. |value| * 2^fbits is in [2^e, 2^(e+1)).
        const int e = value.exponent + static_cast<int>(fbits);
        const bool half = e == -1 && value.mantissa == (u64{1} << normalized_point_position);
        bool to_zero = false;
        switch (rounding) {
        case RoundingMode::ToNearest_TieEven:
            to_zero = e < -1 || half;
            break;
        case RoundingMode::ToNearest_TieAwayFromZero:
            to_zero = e < -1;
            break;
        case RoundingMode::TowardsPlusInfinity:
        case RoundingMode::TowardsZero:
            to_zero = e < 0;
            break;
        case RoundingMode::TowardsMinusInfinity:
            to_zero = false;
            break;
        case RoundingMode::ToOdd:
            UNREACHABLE();
        }
        FPProcessException(to_zero ? FPExc::Inexact : FPExc::InvalidOp, fpcr, fpsr);
        return 0;
    }
"""))

# 5. x64 backend
HELPERS = r'''
// x86Sim: FEAT_FP16 vector arithmetic (FADD, FSUB, FMUL, FMAX, FMIN, FMLA / FMLS, FCVTZS / FCVTZU, SCVTF / UCVTF on
// .4h / .8h). Inline with F16C: halves widen to binary32 exactly (vcvtph2ps), the operation runs on eight lanes and
// vcvtps2ph rounds to binary16 once more. That gives the correctly rounded half:
//  - a sum, difference or product of two halves rounded to binary32 and then to binary16 equals its direct rounding
//    (binary32 has 24 >= 2 * 11 + 2 bits, Figueroa); the product is even exact in binary32;
//  - a fused multiply-add: the product of two halves is exact in binary32, the sum is rounded to odd in binary32
//    (round to nearest, then TwoSum's exact error decides the last bit), and a value rounded to odd with 2 bits or more
//    to spare rounds to the correctly rounded half, midpoints included;
//  - a 16-bit integer is exact in binary32 (one rounding), and truncating the binary32 of a half truncates the half.
// FPSR flags come from MXCSR as for binary32 code: vcvtps2ph raises PE / OE / UE where Arm raises IXC / OFC / UFC
// (measured: 65504 < x < 65520 rounds to 65504 with PE only, as on Arm), except that x86 detects tininess after
// rounding and Arm before. So lanes whose result can be tiny and inexact (products, fused multiply-adds: nonzero
// results at or below 2^-14) take the slow path; a sum of halves below 2^-14 is exact. The slow path (also: NaN
// operands or results, for Arm's NaN operand order and default NaN; infinite multiply-add sums; conversions out of
// range) recomputes all lanes with
// dynarmic's exact FP library (FPMulAdd, FPToFixed, FPRound, FPProcessNaNs), as does the whole operation when FPCR
// asks for FZ16 or a rounding mode other than to nearest. The checks look at the binary32 values before vcvtps2ph, so
// the fast attempt raises no flag the exact computation would not. F16C ignores MXCSR's FTZ / DAZ (FPCR.FZ; measured),
// and the binary32 values involved are never denormal. X86SIM_A64_FP16_INLINE=0: every lane through the exact path.
bool HalfInline(BlockOfCode& code, EmitContext& ctx, bool fpcr_controlled, bool needs_round_to_nearest) {
    if (!g_fp16_inline || !fpcr_controlled || !code.HasHostFeature(HostFeature::AVX2 | HostFeature::F16C)) {
        return false;
    }
    const FP::FPCR fpcr = ctx.FPCR(fpcr_controlled);
    return !fpcr.FZ16() && (!needs_round_to_nearest || fpcr.RMode() == FP::RoundingMode::ToNearest_TieEven);
}

// the exact lanes: a + b * 1.0 is one rounding of a + b with FPAdd's NaN order and zero signs; a + b * -1.0 likewise
// for a - b (a NaN b comes back unnegated, as from FPSub); a * b + 0 with the product's sign on the zero keeps an exact
// zero product's sign in every rounding mode
u16 HalfAdd(u16 a, u16 b, FP::FPCR fpcr, FP::FPSR& fpsr) {
    return FP::FPMulAdd<u16>(a, b, 0x3c00, fpcr, fpsr);
}
u16 HalfSub(u16 a, u16 b, FP::FPCR fpcr, FP::FPSR& fpsr) {
    return FP::FPMulAdd<u16>(a, b, 0xbc00, fpcr, fpsr);
}
u16 HalfMul(u16 a, u16 b, FP::FPCR fpcr, FP::FPSR& fpsr) {
    return FP::FPMulAdd<u16>(static_cast<u16>((a ^ b) & 0x8000), a, b, fpcr, fpsr);
}
// FPMax / FPMin: NaNs by FPProcessNaNs, zeros of both signs give +0 (max) / -0 (min), FZ16 flushes inputs (FPUnpack)
template<bool is_max>
u16 HalfMinMax(u16 a, u16 b, FP::FPCR fpcr, FP::FPSR& fpsr) {
    const auto [type1, sign1, value1] = FP::FPUnpack<u16>(a, fpcr, fpsr);
    const auto [type2, sign2, value2] = FP::FPUnpack<u16>(b, fpcr, fpsr);
    if (const auto r = FP::FPProcessNaNs<u16>(type1, type2, a, b, fpcr, fpsr)) {
        return *r;
    }
    const auto real = [](FP::FPType type, bool sign, const FP::FPUnpacked& v) {
        const double m = type == FP::FPType::Infinity ? std::numeric_limits<double>::infinity()
                       : type == FP::FPType::Zero     ? 0.0
                                                      : std::ldexp(static_cast<double>(v.mantissa), v.exponent - static_cast<int>(FP::normalized_point_position));
        return sign ? -m : m;
    };
    const double x = real(type1, sign1, value1), y = real(type2, sign2, value2);
    const bool first = is_max ? x > y : x < y;
    const FP::FPType type = first ? type1 : type2;
    if (type == FP::FPType::Infinity) {
        return FP::FPInfo<u16>::Infinity(first ? sign1 : sign2);
    }
    if (type == FP::FPType::Zero) {
        return FP::FPInfo<u16>::Zero(is_max ? (sign1 && sign2) : (sign1 || sign2));
    }
    return FP::FPRound<u16>(first ? value1 : value2, fpcr, fpsr);
}
// FixedToFP: zero is +0, anything else x / 2^fbits rounded once
template<bool unsigned_>
u16 HalfFromFixed(u16 x, size_t fbits, FP::FPCR fpcr, FP::RoundingMode rounding, FP::FPSR& fpsr) {
    if (x == 0) {
        return 0;
    }
    const bool sign = !unsigned_ && (x & 0x8000) != 0;
    const u64 magnitude = sign ? static_cast<u64>(0x10000 - x) : static_cast<u64>(x);
    return FP::FPRound<u16>(FP::ToNormalized(sign, -static_cast<int>(fbits), magnitude), fpcr, rounding, fpsr);
}

// the slow path of an inline operation, out of line: emit_call recomputes every lane through the exact fallback
template<typename EmitCall>
void DeferHalfSlowPath(BlockOfCode& code, EmitContext& ctx, SharedLabel slow, SharedLabel end, Xbyak::Xmm result, EmitCall emit_call) {
    ctx.deferred_emits.emplace_back([=, &code, &ctx] {
        code.L(*slow);
        code.vzeroupper();
        code.sub(rsp, 8);
        ABI_PushCallerSaveRegistersAndAdjustStackExcept(code, HostLocXmmIdx(result.getIdx()));
        emit_call();
        ABI_PopCallerSaveRegistersAndAdjustStackExcept(code, HostLocXmmIdx(result.getIdx()));
        code.add(rsp, 8);
        code.jmp(*end, code.T_NEAR);
    });
}

Xbyak::Ymm ScratchYmm(EmitContext& ctx) {
    return Xbyak::Ymm(ctx.reg_alloc.ScratchXmm().getIdx());
}

enum class HalfArith {
    Add,
    Sub,
    Mul,
};

template<HalfArith op>
void EmitFPVectorHalfArith(BlockOfCode& code, EmitContext& ctx, IR::Inst* inst) {
    constexpr auto fallback = [](VectorArray<u16>& result, const VectorArray<u16>& a, const VectorArray<u16>& b, FP::FPCR fpcr, FP::FPSR& fpsr) {
        for (size_t i = 0; i < result.size(); i++) {
            if constexpr (op == HalfArith::Add) {
                result[i] = HalfAdd(a[i], b[i], fpcr, fpsr);
            } else if constexpr (op == HalfArith::Sub) {
                result[i] = HalfSub(a[i], b[i], fpcr, fpsr);
            } else {
                result[i] = HalfMul(a[i], b[i], fpcr, fpsr);
            }
        }
    };

    const bool fpcr_controlled = inst->GetArg(2).GetU1();
    if (!HalfInline(code, ctx, fpcr_controlled, true)) {
        EmitThreeOpFallback(code, ctx, inst, fallback);
        return;
    }

    auto args = ctx.reg_alloc.GetArgumentInfo(inst);

    const Xbyak::Xmm a = ctx.reg_alloc.UseXmm(args[0]);
    const Xbyak::Xmm b = ctx.reg_alloc.UseXmm(args[1]);
    const Xbyak::Xmm result = ctx.reg_alloc.ScratchXmm();
    const Xbyak::Ymm f = ScratchYmm(ctx);
    const Xbyak::Ymm t = ScratchYmm(ctx);
    SharedLabel slow = GenSharedLabel(), end = GenSharedLabel();

    code.vcvtph2ps(f, a);
    code.vcvtph2ps(t, b);
    if constexpr (op == HalfArith::Add) {
        code.vaddps(f, f, t);
    } else if constexpr (op == HalfArith::Sub) {
        code.vsubps(f, f, t);
    } else {
        code.vmulps(f, f, t);
    }
    if constexpr (op == HalfArith::Mul) {
        // nonzero products below 2^-14 (exact in binary32): |f|'s bits in [1, 0x387fffff], i.e. |f| + 0x7fffffff
        // below 0xb87fffff as signed integers
        const Xbyak::Ymm u = ScratchYmm(ctx);
        code.vpslld(u, f, 1);
        code.vpsrld(u, u, 1);
        code.vpbroadcastd(t, code.BConst<32>(dword, 0x7fffffff));
        code.vpaddd(u, u, t);
        code.vpbroadcastd(t, code.BConst<32>(dword, 0xb87fffff));
        code.vpcmpgtd(u, t, u);
        code.vcmpunordps(t, f, f);
        code.vpor(t, t, u);
    } else {
        code.vcmpunordps(t, f, f);
    }
    code.vptest(t, t);
    code.jnz(*slow, code.T_NEAR);
    code.vcvtps2ph(result, f, 0b000);  // to nearest, ties to even (HalfInline checked FPCR.RMode)
    code.L(*end);
    code.vzeroupper();

    DeferHalfSlowPath(code, ctx, slow, end, result, [=, &code, &ctx] {
        EmitThreeOpFallbackWithoutRegAlloc(code, ctx, result, a, b, fallback, true);
    });
    ctx.reg_alloc.DefineValue(inst, result);
}

template<bool is_max>
void EmitFPVectorHalfMinMax(BlockOfCode& code, EmitContext& ctx, IR::Inst* inst) {
    constexpr auto fallback = [](VectorArray<u16>& result, const VectorArray<u16>& a, const VectorArray<u16>& b, FP::FPCR fpcr, FP::FPSR& fpsr) {
        for (size_t i = 0; i < result.size(); i++) {
            result[i] = HalfMinMax<is_max>(a[i], b[i], fpcr, fpsr);
        }
    };

    const bool fpcr_controlled = inst->GetArg(2).GetU1();
    if (!HalfInline(code, ctx, fpcr_controlled, false)) {
        EmitThreeOpFallback(code, ctx, inst, fallback);
        return;
    }

    auto args = ctx.reg_alloc.GetArgumentInfo(inst);

    const Xbyak::Xmm a = ctx.reg_alloc.UseXmm(args[0]);
    const Xbyak::Xmm b = ctx.reg_alloc.UseXmm(args[1]);
    const Xbyak::Xmm result = ctx.reg_alloc.ScratchXmm();
    const Xbyak::Xmm t = ctx.reg_alloc.ScratchXmm();
    const Xbyak::Address non_sign = code.BConst<16>(xword, 0x7fff);
    const Xbyak::Address infinity = code.BConst<16>(xword, 0x7c00);
    SharedLabel slow = GenSharedLabel(), end = GenSharedLabel();

    // NaN lanes (|x|'s bits above infinity's) take the slow path; otherwise no flags (FPMax / FPMin of numbers)
    code.vpand(t, a, non_sign);
    code.vpcmpgtw(t, t, infinity);
    code.vpand(result, b, non_sign);
    code.vpcmpgtw(result, result, infinity);
    code.vpor(t, t, result);
    code.vptest(t, t);
    code.jnz(*slow, code.T_NEAR);
    // sign-magnitude to two's-complement order (x ^ ((x >> 15) & 0x7fff): -0 just below +0), signed max / min,
    // and back (the map is its own inverse)
    code.vpsraw(t, a, 15);
    code.vpand(t, t, non_sign);
    code.vpxor(t, t, a);
    code.vpsraw(result, b, 15);
    code.vpand(result, result, non_sign);
    code.vpxor(result, result, b);
    if constexpr (is_max) {
        code.vpmaxsw(result, result, t);
    } else {
        code.vpminsw(result, result, t);
    }
    code.vpsraw(t, result, 15);
    code.vpand(t, t, non_sign);
    code.vpxor(result, result, t);
    code.L(*end);

    DeferHalfSlowPath(code, ctx, slow, end, result, [=, &code, &ctx] {
        EmitThreeOpFallbackWithoutRegAlloc(code, ctx, result, a, b, fallback, true);
    });
    ctx.reg_alloc.DefineValue(inst, result);
}

void EmitFPVectorMulAdd16Inline(BlockOfCode& code, EmitContext& ctx, IR::Inst* inst) {
    constexpr auto fallback = [](VectorArray<u16>& result, const VectorArray<u16>& addend, const VectorArray<u16>& op1, const VectorArray<u16>& op2, FP::FPCR fpcr, FP::FPSR& fpsr) {
        for (size_t i = 0; i < result.size(); i++) {
            result[i] = FP::FPMulAdd<u16>(addend[i], op1[i], op2[i], fpcr, fpsr);
        }
    };

    auto args = ctx.reg_alloc.GetArgumentInfo(inst);
    const Xbyak::Xmm addend = ctx.reg_alloc.UseXmm(args[0]);
    const Xbyak::Xmm op1 = ctx.reg_alloc.UseXmm(args[1]);
    const Xbyak::Xmm op2 = ctx.reg_alloc.UseXmm(args[2]);
    const Xbyak::Xmm result = ctx.reg_alloc.ScratchXmm();
    const Xbyak::Ymm c = ScratchYmm(ctx);
    const Xbyak::Ymm p = ScratchYmm(ctx);
    const Xbyak::Ymm q = ScratchYmm(ctx);
    const Xbyak::Ymm s = ScratchYmm(ctx);
    const Xbyak::Ymm t = ScratchYmm(ctx);
    const Xbyak::Ymm u = ScratchYmm(ctx);
    SharedLabel slow = GenSharedLabel(), end = GenSharedLabel();

    code.vcvtph2ps(c, addend);
    code.vcvtph2ps(p, op1);
    code.vcvtph2ps(q, op2);
    code.vmulps(p, p, q);  // exact (11 x 11 bits, no underflow)
    code.vaddps(s, p, c);  // p * q + addend rounded once to binary32
    // slow lanes: nonzero |s| <= 2^-14 (|s|'s bits in [1, 0x38800000]: + 0x7fffffff, below 0xb8800000 as signed
    // integers), infinite or NaN (bits above 0x7f7fffff); checked before TwoSum, whose s - c of an infinity would raise
    // a spurious IE
    code.vpslld(t, s, 1);
    code.vpsrld(t, t, 1);
    code.vpbroadcastd(u, code.BConst<32>(dword, 0x7f7fffff));
    code.vpcmpgtd(u, t, u);
    code.vpbroadcastd(q, code.BConst<32>(dword, 0x7fffffff));
    code.vpaddd(t, t, q);
    code.vpbroadcastd(q, code.BConst<32>(dword, 0xb8800000));
    code.vpcmpgtd(q, q, t);
    code.vpor(t, u, q);
    code.vptest(t, t);
    code.jnz(*slow, code.T_NEAR);
    // round to odd: s is the nearest binary32; TwoSum (Knuth) gives e = (p + c) - s exactly. An inexact s with an even
    // significand moves one ulp toward p + c, so it is the odd binary32 of the two around p + c. Rounding that to
    // binary16 (24 >= 11 + 2 bits) gives the correctly rounded half (Boldo and Melquiond), midpoints included. TwoSum's
    // operations are exact when s is (a' = p, b' = c, e = 0) and when s is not, vaddps already raised PE, which Arm
    // raises too (p + c is not even a binary32); every value is a multiple of 2^-48, never a binary32 denormal.
    code.vsubps(q, s, c);  // a' = s - c
    code.vsubps(t, s, q);  // b' = s - a'
    code.vsubps(q, p, q);  // da = p - a'
    code.vsubps(t, c, t);  // db = c - b'
    code.vaddps(q, q, t);  // e = da + db
    code.vxorps(t, t, t);
    code.vcmpps(p, q, t, 0x0c);  // e != 0 (NEQ_OQ)
    code.vpslld(t, s, 31);
    code.vpsrad(t, t, 31);      // odd significand
    code.vpandn(p, t, p);       // inexact and even
    code.vpxor(t, s, q);
    code.vpsrad(t, t, 31);      // -1 when e's sign is not s's, else 0
    code.vpbroadcastd(q, code.BConst<32>(dword, 1));
    code.vpor(t, t, q);         // -1 / +1: one ulp toward p + c
    code.vpand(t, t, p);
    code.vpaddd(s, s, t);
    code.vcvtps2ph(result, s, 0b000);
    code.L(*end);
    code.vzeroupper();

    DeferHalfSlowPath(code, ctx, slow, end, result, [=, &code, &ctx] {
        EmitFourOpFallbackWithoutRegAlloc(code, ctx, result, addend, op1, op2, fallback, true);
    });
    ctx.reg_alloc.DefineValue(inst, result);
}

// FCVTZS / FCVTZU (fbits 0, toward zero): lanes out of range (unsigned: not in (-1, 65536); signed: not in (-32769,
// 32768)) or NaN take the slow path (Arm saturates with IOC and no IXC); in range vcvttps2dq raises PE when inexact
template<bool unsigned_, typename Fallback>
void EmitFPVectorToFixed16Inline(BlockOfCode& code, EmitContext& ctx, IR::Inst* inst, Fallback fallback) {
    auto args = ctx.reg_alloc.GetArgumentInfo(inst);
    const Xbyak::Xmm a = ctx.reg_alloc.UseXmm(args[0]);
    const Xbyak::Xmm result = ctx.reg_alloc.ScratchXmm();
    const Xbyak::Ymm f = ScratchYmm(ctx);
    const Xbyak::Ymm t = ScratchYmm(ctx);
    const Xbyak::Ymm u = ScratchYmm(ctx);
    SharedLabel slow = GenSharedLabel(), end = GenSharedLabel();

    code.vcvtph2ps(f, a);
    code.vpbroadcastd(u, code.BConst<32>(dword, unsigned_ ? 0xbf800000 : 0xc7000100));  // -1.0 / -32769.0
    code.vcmpps(t, f, u, 0x1a);                                                          // NGT_UQ
    code.vpbroadcastd(u, code.BConst<32>(dword, unsigned_ ? 0x47800000 : 0x47000000));  // 65536.0 / 32768.0
    code.vcmpps(u, f, u, 0x15);                                                          // NLT_UQ
    code.vorps(t, t, u);
    code.vptest(t, t);
    code.jnz(*slow, code.T_NEAR);
    code.vcvttps2dq(f, f);
    code.vextracti128(Xbyak::Xmm(t.getIdx()), f, 1);
    if constexpr (unsigned_) {
        code.vpackusdw(result, Xbyak::Xmm(f.getIdx()), Xbyak::Xmm(t.getIdx()));
    } else {
        code.vpackssdw(result, Xbyak::Xmm(f.getIdx()), Xbyak::Xmm(t.getIdx()));
    }
    code.L(*end);
    code.vzeroupper();

    DeferHalfSlowPath(code, ctx, slow, end, result, [=, &code, &ctx] {
        EmitTwoOpFallbackWithoutRegAlloc(code, ctx, result, a, fallback, true);
    });
    ctx.reg_alloc.DefineValue(inst, result);
}

// SCVTF / UCVTF: fbits 0 and round to nearest inline (the integer is exact in binary32, vcvtps2ph rounds it once and
// raises PE, or OE + PE from 65520 up, as Arm does); anything else per lane with FPRound
template<bool unsigned_>
void EmitFPVectorFromFixed16(BlockOfCode& code, EmitContext& ctx, IR::Inst* inst) {
    const size_t fbits = inst->GetArg(1).GetU8();
    const auto rounding = static_cast<FP::RoundingMode>(inst->GetArg(2).GetU8());
    const bool fpcr_controlled = inst->GetArg(3).GetU1();

    if (fbits == 0 && rounding == FP::RoundingMode::ToNearest_TieEven && HalfInline(code, ctx, fpcr_controlled, true)) {
        auto args = ctx.reg_alloc.GetArgumentInfo(inst);
        const Xbyak::Xmm a = ctx.reg_alloc.UseXmm(args[0]);
        const Xbyak::Xmm result = ctx.reg_alloc.ScratchXmm();
        const Xbyak::Ymm f = ScratchYmm(ctx);
        if constexpr (unsigned_) {
            code.vpmovzxwd(f, a);
        } else {
            code.vpmovsxwd(f, a);
        }
        code.vcvtdq2ps(f, f);
        code.vcvtps2ph(result, f, 0b000);
        code.vzeroupper();
        ctx.reg_alloc.DefineValue(inst, result);
        return;
    }

    using fbits_list = mp::lift_sequence<std::make_index_sequence<17>>;
    using rounding_list = mp::list<
        mp::lift_value<FP::RoundingMode::ToNearest_TieEven>,
        mp::lift_value<FP::RoundingMode::TowardsPlusInfinity>,
        mp::lift_value<FP::RoundingMode::TowardsMinusInfinity>,
        mp::lift_value<FP::RoundingMode::TowardsZero>,
        mp::lift_value<FP::RoundingMode::ToNearest_TieAwayFromZero>>;

    static const auto lut = Common::GenerateLookupTableFromList(
        []<typename I>(I) {
            return std::pair{
                mp::lower_to_tuple_v<I>,
                Common::FptrCast(
                    [](VectorArray<u16>& output, const VectorArray<u16>& input, FP::FPCR fpcr, FP::FPSR& fpsr) {
                        constexpr size_t fbits = mp::get<0, I>::value;
                        constexpr FP::RoundingMode rounding_mode = mp::get<1, I>::value;

                        for (size_t i = 0; i < output.size(); ++i) {
                            output[i] = HalfFromFixed<unsigned_>(input[i], fbits, fpcr, rounding_mode, fpsr);
                        }
                    })};
        },
        mp::cartesian_product<fbits_list, rounding_list>{});

    EmitTwoOpFallback<3>(code, ctx, inst, lut.at(std::make_tuple(fbits, rounding)));
}

}  // anonymous namespace

template<size_t fsize>
void FPVectorAbs('''


def backend(s):
    s = once(s, "#include <cstring>\n", "#include <cstdlib>\n#include <cstring>\n")
    s = once(s, '#include "dynarmic/common/fp/op.h"\n',
             '#include "dynarmic/common/fp/op.h"\n#include "dynarmic/common/fp/process_nan.h"\n#include "dynarmic/common/fp/unpacked.h"\n')
    s = once(s, "namespace Dynarmic::Backend::X64 {\n\nusing namespace Xbyak::util;\nnamespace mp = mcl::mp;\n\nnamespace {\n",
             "namespace Dynarmic::Backend::X64 {\n\nusing namespace Xbyak::util;\nnamespace mp = mcl::mp;\n\n"
             "// x86Sim: FP16 vector operations inline (see HalfInline); X86SIM_A64_FP16_INLINE=0 turns it off (tests flip it)\n"
             "bool g_fp16_inline = [] {\n    const char* e = std::getenv(\"X86SIM_A64_FP16_INLINE\");\n    return !(e && e[0] == '0');\n}();\n\n"
             "namespace {\n")
    s = once(s, "}  // anonymous namespace\n\ntemplate<size_t fsize>\nvoid FPVectorAbs(", HELPERS)
    s = once(s, "void EmitFPVectorMulAdd(BlockOfCode& code, EmitContext& ctx, IR::Inst* inst) {\n    using FPT = mcl::unsigned_integer_of_size<fsize>;\n",
             "void EmitFPVectorMulAdd(BlockOfCode& code, EmitContext& ctx, IR::Inst* inst) {\n    using FPT = mcl::unsigned_integer_of_size<fsize>;\n\n"
             "    if constexpr (fsize == 16) {\n"
             "        if (HalfInline(code, ctx, inst->GetArg(3).GetU1(), true) && code.HasHostFeature(HostFeature::FMA)) {\n"
             "            EmitFPVectorMulAdd16Inline(code, ctx, inst);\n"
             "            return;\n"
             "        }\n"
             "    }\n")
    s = once(s, "    EmitTwoOpFallback<3>(code, ctx, inst, lut.at(std::make_tuple(fbits, rounding)));\n}\n\nvoid EmitX64::EmitFPVectorToSignedFixed16(",
             "    if constexpr (fsize == 16) {\n"
             "        if (fbits == 0 && rounding == FP::RoundingMode::TowardsZero && HalfInline(code, ctx, fpcr_controlled, false)) {\n"
             "            EmitFPVectorToFixed16Inline<unsigned_>(code, ctx, inst, lut.at(std::make_tuple(fbits, rounding)));\n"
             "            return;\n"
             "        }\n"
             "    }\n\n"
             "    EmitTwoOpFallback<3>(code, ctx, inst, lut.at(std::make_tuple(fbits, rounding)));\n}\n\nvoid EmitX64::EmitFPVectorToSignedFixed16(")
    tail = '''
// x86Sim: FEAT_FP16 vector operations (see HalfInline)
void EmitX64::EmitFPVectorAdd16(EmitContext& ctx, IR::Inst* inst) {
    EmitFPVectorHalfArith<HalfArith::Add>(code, ctx, inst);
}

void EmitX64::EmitFPVectorSub16(EmitContext& ctx, IR::Inst* inst) {
    EmitFPVectorHalfArith<HalfArith::Sub>(code, ctx, inst);
}

void EmitX64::EmitFPVectorMul16(EmitContext& ctx, IR::Inst* inst) {
    EmitFPVectorHalfArith<HalfArith::Mul>(code, ctx, inst);
}

void EmitX64::EmitFPVectorMax16(EmitContext& ctx, IR::Inst* inst) {
    EmitFPVectorHalfMinMax<true>(code, ctx, inst);
}

void EmitX64::EmitFPVectorMin16(EmitContext& ctx, IR::Inst* inst) {
    EmitFPVectorHalfMinMax<false>(code, ctx, inst);
}

void EmitX64::EmitFPVectorFromSignedFixed16(EmitContext& ctx, IR::Inst* inst) {
    EmitFPVectorFromFixed16<false>(code, ctx, inst);
}

void EmitX64::EmitFPVectorFromUnsignedFixed16(EmitContext& ctx, IR::Inst* inst) {
    EmitFPVectorFromFixed16<true>(code, ctx, inst);
}

}  // namespace Dynarmic::Backend::X64
'''
    assert s.endswith("}  // namespace Dynarmic::Backend::X64\n")
    return s[: -len("}  // namespace Dynarmic::Backend::X64\n")] + tail.lstrip("\n")


edit("backend/x64/emit_x64_vector_floating_point.cpp", backend)
print("patched", root)
