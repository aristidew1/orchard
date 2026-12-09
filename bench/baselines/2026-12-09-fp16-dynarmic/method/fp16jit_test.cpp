// fp16jit_test.cpp: x86sim's dynarmic translating FEAT_FP16 vector instructions (dynfp16patch.py), checked three ways:
//   jit  = the translation as deployed (inline F16C paths, X86SIM_A64_FP16_INLINE unset)
//   slow = the same translator with the inline paths off: every lane through dynarmic's exact FP library
//   ref  = fp16.cpp's lane functions, what x86sim's interpreter computed for these instructions before (results only:
//          fp16.cpp doesn't model FPSR, FZ16 or DN)
// jit == slow in result and FPSR, and jit == ref in result where ref models the FPCR. Binary operations: all 2^32
// operand pairs; conversions: all 65536 halves; FMLA / FMLS and by-element forms, .4h forms, register aliasing, a
// multi-instruction kernel and other FPCR settings: random vectors weighted toward special values.
// Build: see fp16jit.sh. Run: fp16jit_test [threads].
#include <array>
#include <atomic>
#include <chrono>
#include <cinttypes>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "dynarmic/interface/A64/a64.h"
#include "dynarmic/interface/A64/config.h"
#include "fp16conv.h"

namespace ref {
using u64 = std::uint64_t;
#include "fp16ref.inc"
}  // anonymous (opened by fp16ref.inc)
}  // namespace ref

namespace Dynarmic::Backend::X64 {
extern bool g_fp16_inline;
}

using u16 = std::uint16_t;
using u32 = std::uint32_t;
using u64 = std::uint64_t;
using Vec8 = std::array<u16, 8>;

static Dynarmic::A64::Vector pack(const Vec8& v) {
    Dynarmic::A64::Vector r{0, 0};
    for (int i = 0; i < 8; i++) r[i / 4] |= (u64)v[i] << (16 * (i % 4));
    return r;
}
static Vec8 unpack(const Dynarmic::A64::Vector& v) {
    Vec8 r;
    for (int i = 0; i < 8; i++) r[i] = (u16)(v[i / 4] >> (16 * (i % 4)));
    return r;
}

constexpr u64 kBase = 0x10000;
constexpr u32 kSvc = 0xd4000001;  // svc #0: the test block's end

struct Env final : Dynarmic::A64::UserCallbacks {
    std::vector<u32> code;
    Dynarmic::A64::Jit* jit = nullptr;
    std::atomic<u64>* interp = nullptr;
    std::optional<u32> MemoryReadCode(u64 a) override {
        const u64 i = (a - kBase) / 4;
        return a >= kBase && i < code.size() ? code[i] : kSvc;
    }
    std::uint8_t MemoryRead8(u64) override { return 0; }
    std::uint16_t MemoryRead16(u64) override { return 0; }
    std::uint32_t MemoryRead32(u64) override { return 0; }
    std::uint64_t MemoryRead64(u64) override { return 0; }
    Dynarmic::A64::Vector MemoryRead128(u64) override { return {0, 0}; }
    void MemoryWrite8(u64, std::uint8_t) override {}
    void MemoryWrite16(u64, std::uint16_t) override {}
    void MemoryWrite32(u64, std::uint32_t) override {}
    void MemoryWrite64(u64, std::uint64_t) override {}
    void MemoryWrite128(u64, Dynarmic::A64::Vector) override {}
    void InterpreterFallback(u64 pc, size_t n) override {
        interp->fetch_add(1);
        jit->SetPC(pc + 4 * n);
    }
    void CallSVC(u32) override { jit->HaltExecution(); }
    void ExceptionRaised(u64, Dynarmic::A64::Exception) override { jit->HaltExecution(); }
    void AddTicks(u64) override {}
    u64 GetTicksRemaining() override { return 1u << 30; }
    u64 GetCNTPCT() override { return 0; }
};

static std::mutex g_compile_mu;
static std::atomic<u64> g_interp{0};

// one translator for one instruction sequence; inline or not is fixed when its block is compiled (first run per FPCR)
struct Runner {
    Env env;
    std::unique_ptr<Dynarmic::A64::Jit> jit;
    bool inline_paths;
    std::vector<u32> compiled_fpcrs;
    Runner(const std::vector<u32>& insns, bool inline_paths_) : inline_paths(inline_paths_) {
        env.code = insns;
        env.code.push_back(kSvc);
        env.interp = &g_interp;
        Dynarmic::A64::UserConfig conf;
        conf.callbacks = &env;
        conf.code_cache_size = 16 * 1024 * 1024;
        conf.enable_cycle_counting = false;
        jit = std::make_unique<Dynarmic::A64::Jit>(conf);
        env.jit = jit.get();
    }
    // regs: (index, value) pairs set before; returns FPSR
    u32 run(u32 fpcr) {
        jit->SetFpcr(fpcr);
        jit->SetFpsr(0);
        jit->SetPC(kBase);
        bool known = false;
        for (u32 f : compiled_fpcrs) known |= f == fpcr;
        if (!known) {
            std::lock_guard<std::mutex> l(g_compile_mu);
            Dynarmic::Backend::X64::g_fp16_inline = inline_paths;
            jit->Run();
            Dynarmic::Backend::X64::g_fp16_inline = true;
            compiled_fpcrs.push_back(fpcr);
        } else {
            jit->Run();
        }
        return jit->GetFpsr();
    }
    void set(int r, const Vec8& v) { jit->SetVector(r, pack(v)); }
    Vec8 get(int r) { return unpack(jit->GetVector(r)); }
};

struct Rng {
    u64 s;
    explicit Rng(u64 seed) : s(seed * 0x9E3779B97F4A7C15ull + 1) {}
    u64 next() {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        return s;
    }
};

static const u16 kSpecials[] = {
    0x0000, 0x8000, 0x0001, 0x8001, 0x03ff, 0x83ff, 0x0400, 0x8400, 0x7bff, 0xfbff, 0x7c00, 0xfc00, 0x7e00, 0xfe00,
    0x7c01, 0xfc01, 0x7d00, 0x7fff, 0xffff, 0x7e01, 0x3c00, 0xbc00, 0x4000, 0xc000, 0x3800, 0xb800, 0x3c01, 0x3bff,
    0x0200, 0x8200, 0x0401, 0x7bfe, 0x5bff, 0x5c00, 0x7800, 0x1400, 0x2400, 0x0800, 0x77ff, 0x7a00};

static u16 gen(Rng& r) {
    const u64 x = r.next();
    const u16 sign = (x >> 40) & 1 ? 0x8000 : 0;
    switch (x % 9) {
    case 0:
    case 1: return (u16)(x >> 16);
    case 2: return kSpecials[(x >> 16) % (sizeof kSpecials / sizeof kSpecials[0])];
    case 3: return sign | (u16)(((x >> 16) % 31) << 10) | (u16)(((x >> 24) & 0x7) << 7);  // short mantissas: exact products, midpoints
    case 4: return sign | (u16)((13 + (x >> 16) % 5) << 10) | (u16)((x >> 24) & 0x3ff);     // near 1
    case 5: return sign | (u16)(((x >> 16) % 5) << 10) | (u16)((x >> 24) & 0x3ff);          // tiny
    case 6: return sign | (u16)((26 + (x >> 16) % 5) << 10) | (u16)((x >> 24) & 0x3ff);     // large
    case 7: return fp16conv::f2h((float)((int)((x >> 16) % 140001) - 70000));                // integers
    default: return sign | (u16)((7 + (x >> 16) % 10) << 10) | (u16)((x >> 24) & 0x3ff);     // products near 2^-14
    }
}
static Vec8 genv(Rng& r) {
    Vec8 v;
    const u64 mode = r.next() % 4;  // a quarter of the vectors without any special lane, so the inline path runs
    for (auto& e : v) {
        e = gen(r);
        if (mode == 0)
            while ((e & 0x7c00) == 0x7c00) e = gen(r);
    }
    return v;
}

// ---- reference lanes (fp16.cpp) ----
static u16 ref_op3(int U, int a, int opc, u16 x, u16 y, u16 d, int m) {
    u16 r = 0;
    ref::op3(U, a, opc, x, y, d, r, m);
    return r;
}

struct Op {
    std::string name;
    u32 enc;     // .8h form with Vd=2, Vn=0, Vm=1 (by element: Vm=1, index set by the test)
    int kind;    // 0 binary three-same, 1 unary, 2 fmla/fmls (vector), 3 by element
    int U, a, opc;
    bool ref_any_mode;  // ref is right in every rounding mode (else round to nearest only)
};

static std::atomic<u64> g_fail{0};
static std::mutex g_print_mu;
static void fail(const std::string& what, u32 fpcr, const Vec8& n, const Vec8& m, const Vec8& d, const Vec8& got, const Vec8& want, u32 fs_got, u32 fs_want) {
    if (g_fail.fetch_add(1) >= 20) return;
    std::lock_guard<std::mutex> l(g_print_mu);
    printf("FAIL %s fpcr %08x\n  n", what.c_str(), fpcr);
    for (u16 e : n) printf(" %04x", e);
    printf("\n  m");
    for (u16 e : m) printf(" %04x", e);
    printf("\n  d");
    for (u16 e : d) printf(" %04x", e);
    printf("\n  got ");
    for (u16 e : got) printf(" %04x", e);
    printf(" fpsr %08x\n  want", fs_got);
    for (u16 e : want) printf(" %04x", e);
    printf(" fpsr %08x\n", fs_want);
}

// lane reference for op on (n, m, d) lanes; returns false when ref doesn't model this FPCR
static bool ref_vec(const Op& op, const Vec8& n, const Vec8& m, const Vec8& d, int index, u32 fpcr, bool q, Vec8& out) {
    const int mode = (fpcr >> 22) & 3;
    if (fpcr & ((1u << 19) | (1u << 25))) return false;  // FZ16, DN: not in fp16.cpp
    if (mode != 0 && !op.ref_any_mode) return false;
    for (int i = 0; i < 8; i++) {
        if (!q && i >= 4) {
            out[i] = 0;
            continue;
        }
        switch (op.kind) {
        case 0: out[i] = ref_op3(op.U, op.a, op.opc, n[i], m[i], 0, mode); break;
        case 1:
            if (op.name == "fcvtzu") out[i] = ref::cvt_int(fp16conv::h2f(n[i]), 3, true);
            else if (op.name == "fcvtzs") out[i] = ref::cvt_int(fp16conv::h2f(n[i]), 3, false);
            else if (op.name == "ucvtf") out[i] = fp16conv::f2h((float)n[i]);
            else out[i] = fp16conv::f2h((float)(int16_t)n[i]);
            break;
        case 2: out[i] = ref_op3(op.U, op.a, op.opc, n[i], m[i], d[i], mode); break;
        case 3: out[i] = ref_op3(op.U, op.a, op.opc, n[i], m[index], d[i], mode); break;
        }
    }
    return true;
}

static u32 with_index(u32 enc, int index) {  // H:L:M
    return enc | ((u32)(index >> 2 & 1) << 11) | ((u32)(index >> 1 & 1) << 21) | ((u32)(index & 1) << 20);
}

// one vector through jit, slow and ref
struct Pair {
    Runner jit, slow;
    Pair(const std::vector<u32>& insns) : jit(insns, true), slow(insns, false) {}
};
static void check(Pair& p, const Op& op, const Vec8& n, const Vec8& m, const Vec8& d, int index, u32 fpcr, bool q, u64& refd) {
    for (Runner* r : {&p.jit, &p.slow}) {
        r->set(0, n);
        r->set(1, m);
        r->set(2, d);
    }
    const u32 fj = p.jit.run(fpcr), fs = p.slow.run(fpcr);
    const Vec8 rj = p.jit.get(2), rs = p.slow.get(2);
    if (rj != rs || fj != fs) fail(op.name + " jit vs slow", fpcr, n, m, d, rj, rs, fj, fs);
    Vec8 want;
    if (ref_vec(op, n, m, d, index, fpcr, q, want)) {
        refd++;
        if (rj != want) fail(op.name + " jit vs ref", fpcr, n, m, d, rj, want, fj, 0);
    }
}

static void parallel(int threads, const std::function<void(int)>& fn) {
    std::vector<std::thread> ts;
    for (int t = 0; t < threads; t++) ts.emplace_back(fn, t);
    for (auto& t : ts) t.join();
}

int main(int argc, char** argv) {
    const int threads = argc > 1 ? atoi(argv[1]) : 8;
    const bool quick = argc > 2 && !strcmp(argv[2], "quick");
    const std::vector<Op> ops = {
        {"fadd", 0x4e411402, 0, 0, 0, 0b010, true},
        {"fsub", 0x4ec11402, 0, 0, 1, 0b010, true},
        {"fmul", 0x6e411c02, 0, 1, 0, 0b011, true},
        {"fmax", 0x4e413402, 0, 0, 0, 0b110, true},
        {"fmin", 0x4ec13402, 0, 0, 1, 0b110, true},
        {"fcvtzu", 0x6ef9b802, 1, 0, 0, 0, true},
        {"fcvtzs", 0x4ef9b802, 1, 0, 0, 0, true},
        {"ucvtf", 0x6e79d802, 1, 0, 0, 0, false},
        {"scvtf", 0x4e79d802, 1, 0, 0, 0, false},
        {"fmla", 0x4e410c02, 2, 0, 0, 0b001, true},
        {"fmls", 0x4ec10c02, 2, 0, 1, 0b001, true},
        {"fmla_elt", 0x4f011002, 3, 0, 0, 0b001, true},
        {"fmul_elt", 0x4f019002, 3, 1, 0, 0b011, true},
    };
    // encodings: for unary ops Vn=0 -> Vd=2 (enc has Rn=0, Rd=2)
    printf("threads %d%s\n", threads, quick ? " (quick)" : "");

    // 1. exhaustive: binary ops over all operand pairs (lane i: a, b0 + i), conversions over all halves; FPCR 0
    for (const Op& op : ops) {
        if (op.kind > 1) continue;
        std::atomic<u64> vecs{0}, refd{0};
        const auto t0 = std::chrono::steady_clock::now();
        parallel(threads, [&](int t) {
            Pair p({op.enc});
            u64 nv = 0, nr = 0;
            const Vec8 zero{};
            if (op.kind == 0) {
                const u32 step = quick ? 257 : 1;
                for (u32 a = t * step; a < 65536; a += threads * step) {
                    Vec8 n;
                    n.fill((u16)a);
                    for (u32 b0 = 0; b0 < 65536; b0 += 8) {
                        Vec8 m;
                        for (int i = 0; i < 8; i++) m[i] = (u16)(b0 + i);
                        check(p, op, n, m, zero, 0, 0, true, nr);
                        nv++;
                    }
                }
            } else {
                for (u32 a0 = t * 8; a0 < 65536; a0 += threads * 8) {
                    Vec8 n;
                    for (int i = 0; i < 8; i++) n[i] = (u16)(a0 + i);
                    check(p, op, n, zero, zero, 0, 0, true, nr);
                    nv++;
                }
            }
            vecs += nv;
            refd += nr;
        });
        const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        printf("exhaustive %-7s %10" PRIu64 " vectors (%" PRIu64 " against ref) %.1fs  failures so far %" PRIu64 "\n", op.name.c_str(), vecs.load(), refd.load(), s, g_fail.load());
        fflush(stdout);
    }

    // 2. random: every op, .8h and .4h, FPCR variants, by-element indices, register aliasing
    const u32 fpcrs[] = {0, 1u << 22, 2u << 22, 3u << 22, 1u << 19, 1u << 25, 1u << 24, (1u << 24) | (1u << 25), (1u << 19) | (3u << 22)};
    const u64 per = quick ? 20000 : 400000;
    for (const Op& op : ops) {
        std::atomic<u64> vecs{0}, refd{0};
        parallel(threads, [&](int t) {
            Rng r(1000 + t + 17 * (u64)op.enc);
            u64 nv = 0, nr = 0;
            for (int q = 0; q < 2; q++) {
                for (int index = 0; index < (op.kind == 3 ? 8 : 1); index++) {
                    u32 enc = op.kind == 3 ? with_index(op.enc, index) : op.enc;
                    if (!q) enc &= ~(1u << 30);
                    Pair p({enc});
                    for (u32 fpcr : fpcrs) {
                        const u64 count = per / threads / (op.kind == 3 ? 8 : 1) / (fpcr ? 4 : 1);
                        for (u64 k = 0; k < count; k++) {
                            Vec8 n = genv(r), m = genv(r), d = genv(r);
                            if (!q)
                                for (int i = 4; i < 8; i++) n[i] = m[i] = d[i] = 0;  // .4h reads the low halves only
                            check(p, op, n, m, d, index, fpcr, q, nr);
                            nv++;
                        }
                    }
                }
            }
            vecs += nv;
            refd += nr;
        });
        printf("random     %-8s %9" PRIu64 " vectors (%" PRIu64 " against ref)  failures so far %" PRIu64 "\n", op.name.c_str(), vecs.load(), refd.load(), g_fail.load());
        fflush(stdout);
    }

    // 2b. fmla / fmls sweeps: random (a, b), every accumulator c (all 65536 halves): every position of c against the
    // exact product, so sums that round onto a midpoint of two halves in binary32 and every TwoSum error sign
    for (const Op* op : {&ops[9], &ops[10]}) {
        std::atomic<u64> vecs{0}, refd{0};
        const int pairs = quick ? 96 : 2400;
        parallel(threads, [&](int t) {
            Rng r(5000 + t + 31 * (u64)op->enc);
            Pair p({op->enc});
            u64 nv = 0, nr = 0;
            for (int k = t; k < pairs; k += threads) {
                u16 a = gen(r), b = gen(r);
                while ((a & 0x7c00) == 0x7c00) a = gen(r);
                while ((b & 0x7c00) == 0x7c00) b = gen(r);
                Vec8 n, m;
                n.fill(a);
                m.fill(b);
                for (u32 c0 = 0; c0 < 65536; c0 += 8) {
                    Vec8 d;
                    for (int i = 0; i < 8; i++) d[i] = (u16)(c0 + i);
                    check(p, *op, n, m, d, 0, 0, true, nr);
                    nv++;
                }
            }
            vecs += nv;
            refd += nr;
        });
        printf("sweep      %-8s %9" PRIu64 " vectors (%" PRIu64 " against ref)  failures so far %" PRIu64 "\n", op->name.c_str(), vecs.load(), refd.load(), g_fail.load());
        fflush(stdout);
    }

    // 3. aliasing: same register for several operands (fadd v1, v1, v1 / fmla v0, v0, v0 / fmax v0, v1, v0 ...)
    {
        struct A {
            const char* name;
            u32 enc;
            std::function<u16(u16, u16)> lane;  // lane(v0, v1) -> result written to Vd
            int rd;
        };
        const std::vector<A> as = {
            {"fadd v1,v1,v1", 0x4e411421, [](u16, u16 b) { return ref_op3(0, 0, 2, b, b, 0, 0); }, 1},
            {"fmul v0,v0,v1", 0x6e411c00, [](u16 a, u16 b) { return ref_op3(1, 0, 3, a, b, 0, 0); }, 0},
            {"fmax v1,v0,v1", 0x4e413401, [](u16 a, u16 b) { return ref_op3(0, 0, 6, a, b, 0, 0); }, 1},
            {"fmla v0,v0,v0", 0x4e400c00, [](u16 a, u16) { return ref_op3(0, 0, 1, a, a, a, 0); }, 0},
            {"fmla v1,v0,v1", 0x4e410c01, [](u16 a, u16 b) { return ref_op3(0, 0, 1, a, b, b, 0); }, 1},
            {"fcvtzu v0,v0", 0x6ef9b800, [](u16 a, u16) { return ref::cvt_int(fp16conv::h2f(a), 3, true); }, 0},
            {"ucvtf v1,v1", 0x6e79d821, [](u16, u16 b) { return fp16conv::f2h((float)b); }, 1},
        };
        for (const A& a : as) {
            Pair p({a.enc});
            Rng r(77);
            for (int k = 0; k < (quick ? 2000 : 50000); k++) {
                Vec8 v0 = genv(r), v1 = genv(r), want;
                for (Runner* x : {&p.jit, &p.slow}) {
                    x->set(0, v0);
                    x->set(1, v1);
                }
                const u32 fj = p.jit.run(0), fs = p.slow.run(0);
                const Vec8 rj = p.jit.get(a.rd), rs = p.slow.get(a.rd);
                for (int i = 0; i < 8; i++) want[i] = a.lane(v0[i], v1[i]);
                if (rj != rs || fj != fs) fail(std::string(a.name) + " jit vs slow", 0, v0, v1, {}, rj, rs, fj, fs);
                if (rj != want) fail(std::string(a.name) + " jit vs ref", 0, v0, v1, {}, rj, want, fj, 0);
            }
        }
        printf("aliasing   %zu forms  failures so far %" PRIu64 "\n", as.size(), g_fail.load());
    }

    // 4. a BGRA-like kernel: eight instructions in one block, all registers compared
    {
        const std::vector<u32> k = {
            0x6e411c03,  // fmul   v3.8h, v0.8h, v1.8h
            0x4e421463,  // fadd   v3.8h, v3.8h, v2.8h
            0x4f311003,  // fmla   v3.8h, v0.8h, v1.h[3]
            0x4e443463,  // fmax   v3.8h, v3.8h, v4.8h
            0x4ec53463,  // fmin   v3.8h, v3.8h, v5.8h
            0x6ef9b866,  // fcvtzu v6.8h, v3.8h
            0x6e79d8c7,  // ucvtf  v7.8h, v6.8h
            0x4ec314e8,  // fsub   v8.8h, v7.8h, v3.8h
        };
        Pair p(k);
        Rng r(4242);
        for (int it = 0; it < (quick ? 5000 : 200000); it++) {
            Vec8 v[6];
            for (auto& x : v) x = genv(r);
            for (int i = 0; i < 8; i++) {  // clamp bounds like the BGRA code: v4 low, v5 high
                v[4][i] = 0x0000;
                v[5][i] = 0x5bf8;  // 255
            }
            for (Runner* x : {&p.jit, &p.slow})
                for (int i = 0; i < 6; i++) x->set(i, v[i]);
            const u32 fj = p.jit.run(0), fs = p.slow.run(0);
            Vec8 w3, w6, w7, w8;
            for (int i = 0; i < 8; i++) {
                u16 t = ref_op3(1, 0, 3, v[0][i], v[1][i], 0, 0);
                t = ref_op3(0, 0, 2, t, v[2][i], 0, 0);
                t = ref_op3(0, 0, 1, v[0][i], v[1][3], t, 0);
                t = ref_op3(0, 0, 6, t, v[4][i], 0, 0);
                t = ref_op3(0, 1, 6, t, v[5][i], 0, 0);
                w3[i] = t;
                w6[i] = ref::cvt_int(fp16conv::h2f(t), 3, true);
                w7[i] = fp16conv::f2h((float)w6[i]);
                w8[i] = ref_op3(0, 1, 2, w7[i], t, 0, 0);
            }
            const Vec8 g[4] = {p.jit.get(3), p.jit.get(6), p.jit.get(7), p.jit.get(8)};
            const Vec8 s[4] = {p.slow.get(3), p.slow.get(6), p.slow.get(7), p.slow.get(8)};
            const Vec8 w[4] = {w3, w6, w7, w8};
            for (int j = 0; j < 4; j++) {
                if (g[j] != s[j] || fj != fs) fail("kernel jit vs slow reg " + std::to_string(j), 0, v[0], v[1], v[2], g[j], s[j], fj, fs);
                if (g[j] != w[j]) fail("kernel jit vs ref reg " + std::to_string(j), 0, v[0], v[1], v[2], g[j], w[j], fj, 0);
            }
        }
        printf("kernel     8 instructions  failures so far %" PRIu64 "\n", g_fail.load());
    }

    printf("interpreter fallbacks: %" PRIu64 " (want 0)\n", g_interp.load());
    printf("%s: %" PRIu64 " failures\n", g_fail.load() || g_interp.load() ? "FAIL" : "PASS", g_fail.load());
    return g_fail.load() || g_interp.load() ? 1 : 0;
}
