// Plain C: string formatting, sorting, parsing, libm, struct layout, integer arithmetic.

#include "cprobes.h"

#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

uint32_t op_c_crc32(const void *data, size_t length) {
    const unsigned char *p = (const unsigned char *)data;
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < length; i++) {
        crc ^= p[i];
        for (int k = 0; k < 8; k++) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return crc ^ 0xFFFFFFFFu;
}

uint64_t op_c_fnv1a(const char *text) {
    uint64_t h = 0xcbf29ce484222325ULL;
    for (const unsigned char *p = (const unsigned char *)text; *p; p++) {
        h ^= *p;
        h *= 0x100000001b3ULL;
    }
    return h;
}

int op_c_format(char *buf, size_t size) {
    return snprintf(buf, size, "[%08.3f|%-6s|%+d|%x|%5.1e|%c|%%|%.3s|%*d|%ld]",
                    3.14159, "ab", 7, 0xBEEF, 12345.678, 'z', "truncate", 4, 9, -123456789L);
}

static int op_c_compare(const void *a, const void *b) {
    int x = *(const int *)a, y = *(const int *)b;
    int ax = abs(x), ay = abs(y);
    if (ax != ay) return ay - ax;
    return x - y;
}

void op_c_sorted(char *buf, size_t size) {
    int values[] = {5, -3, 9, -9, 0, 3, 12, -1, 7, 2};
    size_t n = sizeof values / sizeof values[0];
    qsort(values, n, sizeof values[0], op_c_compare);
    size_t used = 0;
    buf[0] = 0;
    for (size_t i = 0; i < n && used < size; i++) {
        used += (size_t)snprintf(buf + used, size - used, i ? ",%d" : "%d", values[i]);
    }
}

void op_c_parse(char *buf, size_t size) {
    char *end = NULL;
    long hex = strtol("0x7fz", &end, 16);
    char hexRest = *end;
    long octal = strtol("0755", NULL, 0);
    unsigned long big = strtoul("18446744073709551615", NULL, 10);
    double d = strtod("  -1.25e-3abc", &end);
    double inf = strtod("inf", NULL);
    int upper = toupper('q');
    snprintf(buf, size, "%ld,%c,%ld,%lu,%.6g,%s,%g,%c,%d", hex, hexRest, octal, big, d, end, inf, upper, isdigit('7') != 0);
}

void op_c_math(char *buf, size_t size) {
    snprintf(buf, size, "%.17g|%.17g|%.17g|%.17g|%.17g|%.17g|%.17g|%.17g",
             sqrt(2.0), exp(1.0), log(10.0), sin(1.0), cos(1.0), atan2(1.0, -1.0), pow(2.0, 0.5), fmod(10.5, 3.0));
}

struct op_c_sample {
    char tag;
    double value;
    short count;
    int flags;
    char name[5];
};

void op_c_layout(char *buf, size_t size) {
    snprintf(buf, size, "%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu", sizeof(struct op_c_sample),
             offsetof(struct op_c_sample, value), offsetof(struct op_c_sample, count), offsetof(struct op_c_sample, flags),
             offsetof(struct op_c_sample, name), sizeof(long), sizeof(void *), sizeof(wchar_t));
}

static unsigned long op_c_fib(unsigned n) { return n < 2 ? n : op_c_fib(n - 1) + op_c_fib(n - 2); }

static unsigned long op_c_gcd(unsigned long a, unsigned long b) {
    while (b) {
        unsigned long t = a % b;
        a = b;
        b = t;
    }
    return a;
}

void op_c_integers(char *buf, size_t size) {
    unsigned long long fact = 1;
    for (unsigned i = 2; i <= 20; i++) fact *= i;
    uint32_t x = 0x12345678u, rev = 0;
    for (int i = 0; i < 32; i++) rev = (rev << 1) | ((x >> i) & 1u);
    int pop = __builtin_popcount(0xF0F0F0F0u);
    int shifted = -17 >> 2;
    int divided = -17 / 4;
    int remainder = -17 % 4;
    snprintf(buf, size, "%lu,%lu,%llu,%08x,%d,%d,%d,%d", op_c_fib(30), op_c_gcd(1071, 462), fact, rev, pop, shifted, divided, remainder);
}
