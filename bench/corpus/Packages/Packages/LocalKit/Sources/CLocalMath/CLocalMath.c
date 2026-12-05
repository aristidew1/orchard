#include "CLocalMath.h"

#include <stdio.h>
#include <stdlib.h>

const char *const clm_version = "clm-2.3";

int32_t clm_gcd(int32_t a, int32_t b) {
    a = abs(a);
    b = abs(b);
    while (b != 0) {
        int32_t t = a % b;
        a = b;
        b = t;
    }
    return a;
}

uint32_t clm_adler32(const uint8_t *data, size_t length) {
    uint32_t a = 1, b = 0;
    for (size_t i = 0; i < length; i++) {
        a = (a + data[i]) % 65521u;
        b = (b + a) % 65521u;
    }
    return (b << 16) | a;
}

clm_point clm_rotate90(clm_point p) {
    clm_point r = {-p.y, p.x};
    return r;
}

static int clm_bits(uint32_t v) {
    int n = 0;
    while (v) {
        n += (int)(v & 1u);
        v >>= 1;
    }
    return n;
}

void clm_popcounts(uint32_t value, char *buf, size_t size) {
    snprintf(buf, size, "%d,%d,%d,%d", clm_bits(value & 0xFFu), clm_bits((value >> 8) & 0xFFu),
             clm_bits((value >> 16) & 0xFFu), clm_bits(value >> 24));
}
