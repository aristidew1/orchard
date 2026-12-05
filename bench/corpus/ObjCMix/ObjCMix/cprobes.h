// Plain C helpers (cprobes.c): no Objective-C, no Foundation.

#ifndef ORCHARD_CPROBES_H
#define ORCHARD_CPROBES_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/// CRC-32 (IEEE 802.3, reflected, init/xorout 0xFFFFFFFF) of a byte buffer.
uint32_t op_c_crc32(const void *data, size_t length);
/// FNV-1a 64-bit hash of a NUL-terminated string.
uint64_t op_c_fnv1a(const char *text);
/// Writes a fixed mix of printf conversions into buf; returns snprintf's result.
int op_c_format(char *buf, size_t size);
/// Sorts with qsort (descending by absolute value, ties by value) and writes "a,b,c" into buf.
void op_c_sorted(char *buf, size_t size);
/// Parses numbers with strtol / strtod / strtoul and writes the results into buf.
void op_c_parse(char *buf, size_t size);
/// libm results at 17 significant digits, separated by '|'.
void op_c_math(char *buf, size_t size);
/// sizeof / offsetof facts about a fixed struct, separated by ','.
void op_c_layout(char *buf, size_t size);
/// Integer results: fib(30), gcd, 20!, bit reversal, popcount, signed shift / division / remainder.
void op_c_integers(char *buf, size_t size);

#ifdef __cplusplus
}
#endif

#endif
