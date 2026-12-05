// CLocalMath: plain C helpers exported to Swift through the package's generated module map.

#ifndef CLOCALMATH_H
#define CLOCALMATH_H

#include <stddef.h>
#include <stdint.h>

typedef struct clm_point {
    int32_t x;
    int32_t y;
} clm_point;

/// Greatest common divisor (Euclid), non-negative.
int32_t clm_gcd(int32_t a, int32_t b);
/// Adler-32 checksum of a byte buffer.
uint32_t clm_adler32(const uint8_t *data, size_t length);
/// Rotates a point by 90 degrees counter-clockwise around the origin.
clm_point clm_rotate90(clm_point p);
/// Number of set bits in each byte of `value`, packed as a decimal string "b0,b1,b2,b3" into buf.
void clm_popcounts(uint32_t value, char *buf, size_t size);

/// The C library's version string.
extern const char *const clm_version;

#endif
