// f16c_probe.cpp: what F16C does on this host with MXCSR's FTZ / DAZ set, and which MXCSR flags vcvtps2ph raises
// near the half range's ends (decides the fast path's FPCR conditions in the dynarmic FP16 emitters). Each probe is one
// asm block (ldmxcsr; convert; stmxcsr), so the compiler can't move the conversion around the MXCSR accesses.
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <initializer_list>

static const char *fl(unsigned f) {
    static char b[8][64];
    static int k;
    char *p = b[k++ & 7];
    snprintf(p, 64, "%s%s%s%s%s%s", f & 1 ? "IE " : "", f & 2 ? "DE " : "", f & 4 ? "ZE " : "", f & 8 ? "OE " : "",
             f & 16 ? "UE " : "", f & 32 ? "PE " : "");
    return p;
}
static uint16_t cvt_ps2ph(float x, unsigned csr, unsigned &out) {
    uint32_t in;
    memcpy(&in, &x, 4);
    uint32_t r;
    unsigned c = csr;
    asm volatile(
        "ldmxcsr %[c]\n\t"
        "vmovd %[in], %%xmm0\n\t"
        "vcvtps2ph $0, %%xmm0, %%xmm1\n\t"
        "vmovd %%xmm1, %[r]\n\t"
        "stmxcsr %[c]\n\t"
        : [r] "=r"(r), [c] "+m"(c)
        : [in] "r"(in)
        : "xmm0", "xmm1");
    out = c & 0x3f;
    return (uint16_t)r;
}
static uint32_t cvt_ph2ps(uint16_t h, unsigned csr, unsigned &out) {
    uint32_t in = h, r;
    unsigned c = csr;
    asm volatile(
        "ldmxcsr %[c]\n\t"
        "vmovd %[in], %%xmm0\n\t"
        "vcvtph2ps %%xmm0, %%xmm1\n\t"
        "vmovd %%xmm1, %[r]\n\t"
        "stmxcsr %[c]\n\t"
        : [r] "=r"(r), [c] "+m"(c)
        : [in] "r"(in)
        : "xmm0", "xmm1");
    out = c & 0x3f;
    return r;
}
int main() {
    const unsigned base = 0x1f80, ftz = 0x8000, daz = 0x0040;
    unsigned f1, f2, f3;
    for (unsigned csr : {base, base | ftz, base | daz, base | ftz | daz}) {
        uint32_t r1 = cvt_ph2ps(0x0001, csr, f1);  // smallest half subnormal: 2^-24
        uint16_t r2 = cvt_ps2ph(0x1p-24f, csr, f2);  // exact half subnormal result
        uint16_t r3 = cvt_ps2ph(0x1.8p-24f, csr, f3);  // inexact subnormal (tie -> even 2^-23)
        printf("csr %04x: ph2ps(0x0001)=%08x [%s] ps2ph(2^-24)=%04x [%s] ps2ph(1.5*2^-24)=%04x [%s]\n", csr, r1, fl(f1), r2, fl(f2),
               r3, fl(f3));
    }
    for (float x : {65504.0f, 65505.0f, 65519.0f, 65519.996f, 65520.0f, 0x1.ffcp-15f, 0x1.ffep-15f, 0x1.fffp-15f, 1.0f, 1.0005f}) {
        uint16_t r = cvt_ps2ph(x, base, f1);
        printf("ps2ph(%a = %.8g) = %04x [%s]\n", x, x, r, fl(f1));
    }
    for (uint16_t h : {(uint16_t)0x7d00, (uint16_t)0x7e00, (uint16_t)0x3c00, (uint16_t)0x03ff}) {
        uint32_t r = cvt_ph2ps(h, base, f1);
        printf("ph2ps(%04x) = %08x [%s]\n", h, r, fl(f1));
    }
    return 0;
}
