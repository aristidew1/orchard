// OPProbe: see OPProbe.h. Plain C string handling only (malloc, memcpy, snprintf for numbers).

#import "OPProbe.h"

#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int op_count = 0;

// MARK: - a tiny growable byte buffer

typedef struct { char *p; size_t len, cap; } OPBuf;

static void op_put(OPBuf *b, const char *s, size_t n) {
    if (b->len + n + 1 > b->cap) {
        size_t cap = b->cap ? b->cap : 64;
        while (b->len + n + 1 > cap) cap *= 2;
        char *p = realloc(b->p, cap);
        if (!p) abort();
        b->p = p;
        b->cap = cap;
    }
    memcpy(b->p + b->len, s, n);
    b->len += n;
    b->p[b->len] = 0;
}

static void op_puts(OPBuf *b, const char *s) { op_put(b, s, strlen(s)); }

static OPJ op_finish(OPBuf *b) {
    if (!b->p) op_put(b, "", 0);
    return b->p;
}

static OPJ op_dup(const char *s) {
    OPBuf b = {0};
    op_puts(&b, s);
    return op_finish(&b);
}

/// JSON string escaping on UTF-8 bytes: quote, backslash and control characters are escaped,
/// every other byte (including multi-byte UTF-8 sequences) is copied unchanged.
static void op_quote(OPBuf *b, const char *s) {
    op_put(b, "\"", 1);
    for (const unsigned char *u = (const unsigned char *)s; *u; u++) {
        switch (*u) {
            case '"': op_put(b, "\\\"", 2); break;
            case '\\': op_put(b, "\\\\", 2); break;
            case '\n': op_put(b, "\\n", 2); break;
            case '\r': op_put(b, "\\r", 2); break;
            case '\t': op_put(b, "\\t", 2); break;
            default:
                if (*u < 0x20) {
                    static const char hex[] = "0123456789abcdef";
                    char esc[7] = {'\\', 'u', '0', '0', hex[*u >> 4], hex[*u & 15], 0};
                    op_put(b, esc, 6);
                } else {
                    op_put(b, (const char *)u, 1);
                }
        }
    }
    op_put(b, "\"", 1);
}

// MARK: - fragments

OPJ OPJNull(void) { return "null"; }
OPJ OPJBool(BOOL v) { return v ? "true" : "false"; }

OPJ OPJInt(long long v) {
    char tmp[32];
    snprintf(tmp, sizeof tmp, "%lld", v);
    return op_dup(tmp);
}

OPJ OPJUInt(unsigned long long v) {
    char tmp[32];
    snprintf(tmp, sizeof tmp, "%llu", v);
    return op_dup(tmp);
}

OPJ OPJDouble(double v) {
    if (isnan(v)) return "\"NaN\"";
    if (isinf(v)) return v > 0 ? "\"+Inf\"" : "\"-Inf\"";
    char tmp[40];
    for (int digits = 1; digits <= 17; digits++) {
        snprintf(tmp, sizeof tmp, "%.*g", digits, v);
        if (strtod(tmp, NULL) == v) break;
    }
    return op_dup(tmp);
}

OPJ OPJCString(const char *s) {
    if (!s) return "null";
    OPBuf b = {0};
    op_quote(&b, s);
    return op_finish(&b);
}

OPJ OPJString(NSString *s) {
    if (!s) return "null";
    return OPJCString(s.UTF8String);
}

OPJ OPJArray(OPJ first, ...) {
    OPBuf b = {0};
    op_put(&b, "[", 1);
    va_list ap;
    va_start(ap, first);
    int i = 0;
    for (OPJ item = first; item; item = va_arg(ap, OPJ)) {
        if (i++) op_put(&b, ",", 1);
        op_puts(&b, item);
    }
    va_end(ap);
    op_put(&b, "]", 1);
    return op_finish(&b);
}

OPJ OPJObject(const char *firstKey, ...) {
    OPBuf b = {0};
    op_put(&b, "{", 1);
    va_list ap;
    va_start(ap, firstKey);
    int i = 0;
    for (const char *key = firstKey; key; key = va_arg(ap, const char *)) {
        OPJ value = va_arg(ap, OPJ);
        if (i++) op_put(&b, ",", 1);
        op_quote(&b, key);
        op_put(&b, ":", 1);
        op_puts(&b, value ? value : "null");
    }
    va_end(ap);
    op_put(&b, "}", 1);
    return op_finish(&b);
}

OPJ OPJStrings(NSArray *strings) {
    if (!strings) return "null";
    OPJList list;
    OPJListInit(&list);
    for (id s in strings) {
        OPJListAdd(&list, [s isKindOfClass:[NSString class]] ? OPJString(s) : OPJNull());
    }
    return OPJListFinish(&list);
}

void OPJListInit(OPJList *list) {
    list->buf = NULL;
    list->len = list->cap = 0;
    list->n = 0;
}

void OPJListAdd(OPJList *list, OPJ item) {
    OPBuf b = {list->buf, list->len, list->cap};
    op_put(&b, list->n ? "," : "[", 1);
    op_puts(&b, item);
    list->buf = b.p;
    list->len = b.len;
    list->cap = b.cap;
    list->n += 1;
}

OPJ OPJListFinish(OPJList *list) {
    OPBuf b = {list->buf, list->len, list->cap};
    if (list->n == 0) op_put(&b, "[", 1);
    op_put(&b, "]", 1);
    OPJListInit(list);
    return op_finish(&b);
}

// MARK: - output

static void op_line(const char *line) {
    fputs(line, stdout);
    fputc('\n', stdout);
    fflush(stdout);
}

void OPBegin(const char *app) {
    OPBuf b = {0};
    op_puts(&b, "ORCHARD-PROBE-BEGIN {\"app\":");
    op_quote(&b, app);
    op_puts(&b, ",\"schema\":1}");
    op_line(b.p);
    free(b.p);
}

void OPEmit(const char *key, OPJ value) {
    OPBuf b = {0};
    op_puts(&b, "ORCHARD-PROBE {\"k\":");
    op_quote(&b, key);
    op_puts(&b, ",\"v\":");
    op_puts(&b, value ? value : "null");
    op_puts(&b, "}");
    op_line(b.p);
    free(b.p);
    op_count += 1;
}

void OPRun(const char *key, OPJ (^body)(void)) {
    OPJ value = NULL;
    @try {
        value = body();
    } @catch (NSException *e) {
        value = OPJObject("exception", OPJString(e.name), "reason", OPJString(e.reason), NULL);
    }
    OPEmit(key, value);
}

void OPDone(void) {
    char tmp[64];
    snprintf(tmp, sizeof tmp, "ORCHARD-PROBE-DONE {\"count\":%d}", op_count);
    op_line(tmp);
}

int OPCount(void) { return op_count; }
