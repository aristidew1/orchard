// libatlascap.dylib (diagnostics, linked by AtlasProbe): while armed (atlascap_arm(1)), every free() of a heap block
// that holds the bytes "process.plist" (an Apple Archive entry's path, as Dyld.framework's scavenger writes its
// snapshot) is hex-dumped to stdout first, so the archive's layout can be read from Apple's own encoder output.
// Lines start with "ATLASCAP".
#include <malloc/malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define DYLD_INTERPOSE(_replacement, _replacee) \
    __attribute__((used)) static struct { const void *replacement; const void *replacee; } _interpose_##_replacee \
    __attribute__((section("__DATA,__interpose"))) = {(const void *)(unsigned long)&_replacement, (const void *)(unsigned long)&_replacee};

static volatile int armed;
static __thread int busy;
static volatile int dumps;

__attribute__((visibility("default"))) void atlascap_arm(int on) { armed = on; }
__attribute__((visibility("default"))) int atlascap_dumps(void) { return dumps; }

static void dump(const unsigned char *p, size_t n) {
    char line[256];
    int k = snprintf(line, sizeof line, "ATLASCAP block %p size %zu\n", (const void *)p, n);
    write(1, line, k);
    for (size_t off = 0; off < n; off += 32) {
        k = snprintf(line, sizeof line, "ATLASCAP %04zx:", off);
        for (size_t i = off; i < off + 32 && i < n; i++) k += snprintf(line + k, sizeof line - k, " %02x", p[i]);
        line[k++] = '\n';
        write(1, line, k);
    }
}

static void cap_free(void *p) {
    if ((armed & 1) && p && !busy) {
        busy = 1;
        size_t n = malloc_size(p);
        if (n >= 16 && n <= (1u << 20) && memmem(p, n, "process.plist", 13)) {
            dumps++;
            dump((const unsigned char *)p, n > 8192 ? 8192 : n);
        }
        busy = 0;
    }
    free(p);
}
DYLD_INTERPOSE(cap_free, free)

// armed & 2: the paths of open / stat / access / getattrlist calls, to see which files a symbolicator reads
#include <fcntl.h>
#include <stdarg.h>
#include <sys/stat.h>
#include <sys/attr.h>
static void trace_path(const char *what, const char *path, int r) {
    if (!(armed & 2) || busy || !path) return;
    busy = 1;
    char line[1200];
    int k = snprintf(line, sizeof line, "ATLASCAP file %s %s = %d\n", what, path, r);
    write(1, line, k > (int)sizeof line ? (int)sizeof line : k);
    busy = 0;
}
static int cap_open(const char *path, int flags, ...) {
    va_list a; va_start(a, flags); int mode = (flags & O_CREAT) ? va_arg(a, int) : 0; va_end(a);
    int r = open(path, flags, mode);
    trace_path("open", path, r);
    return r;
}
DYLD_INTERPOSE(cap_open, open)
static int cap_stat(const char *path, struct stat *st) { int r = stat(path, st); trace_path("stat", path, r); return r; }
DYLD_INTERPOSE(cap_stat, stat)
static int cap_lstat(const char *path, struct stat *st) { int r = lstat(path, st); trace_path("lstat", path, r); return r; }
DYLD_INTERPOSE(cap_lstat, lstat)
static int cap_access(const char *path, int m) { int r = access(path, m); trace_path("access", path, r); return r; }
DYLD_INTERPOSE(cap_access, access)
static int cap_getattrlist(const char *path, void *al, void *buf, size_t n, unsigned int o) {
    int r = getattrlist(path, al, buf, n, o); trace_path("getattrlist", path, r); return r;
}
DYLD_INTERPOSE(cap_getattrlist, getattrlist)

// ATLASCAP_TRACE=1 in the environment (an inserted copy, DYLD_INSERT_LIBRARIES): the file trace from the start
__attribute__((constructor)) static void atlascap_env(void) {
    if (getenv("ATLASCAP_TRACE")) armed |= 2;
}
