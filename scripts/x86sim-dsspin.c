// dsspin: darlingserver polls for the next request before it sleeps (orchard, x86sim fluidity, 2026-12-10).
//
// darlingserver serves every Mach trap of a phone's processes (mach_msg, port and timer calls: thousands a second
// while a list scrolls) on one thread that sleeps in epoll_wait between requests. Waking it from an idle CPU (WSL2: a
// halted vCPU) costs microseconds to tens of microseconds on every request, and a run-loop iteration makes ~5
// requests in a row, each a few microseconds after the previous reply. Linked into darlingserver (patchelf
// --add-needed, scripts/x86sim-ipc-spin.sh), this library interposes epoll_wait/epoll_pwait: before a wait that may
// sleep, it polls with a zero timeout for up to N microseconds (never past the caller's own timeout), so a request
// that follows closely is picked up at once. What darlingserver receives and does is unchanged.
//
// N: X86SIM_DSERVER_SPIN_US (environment), else the file $X86SIM_STATE/darlingserver-spin-us (the phone's state
// directory; re-read every second, so a running phone can be measured both ways), else DEFAULT_US. 0: off.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <time.h>

#define DEFAULT_US 100ull

static int (*real_wait)(int, struct epoll_event *, int, int);
static int (*real_pwait)(int, struct epoll_event *, int, int, const sigset_t *);
static unsigned long long spin_ns = DEFAULT_US * 1000ull, base_ns = DEFAULT_US * 1000ull, next_read;
static char path[PATH_MAX];   // the live setting's file; empty: none

static unsigned long long read_us(const char *p) {
    FILE *f = fopen(p, "r");
    if (!f) return ~0ull;
    char buf[32] = {0};
    unsigned long long v = ~0ull;
    if (fgets(buf, sizeof buf, f) && buf[0] >= '0' && buf[0] <= '9') v = strtoull(buf, NULL, 10);
    fclose(f);
    return v;
}

static inline unsigned long long now_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (unsigned long long)t.tv_sec * 1000000000ull + (unsigned long long)t.tv_nsec;
}

__attribute__((constructor)) static void dsspin_init(void) {
    real_wait = (int (*)(int, struct epoll_event *, int, int))dlsym(RTLD_NEXT, "epoll_wait");
    real_pwait = (int (*)(int, struct epoll_event *, int, int, const sigset_t *))dlsym(RTLD_NEXT, "epoll_pwait");
    const char *e = getenv("X86SIM_DSERVER_SPIN_US");
    if (e && *e) {
        spin_ns = base_ns = strtoull(e, NULL, 10) * 1000ull;
        return;
    }
    const char *st = getenv("X86SIM_STATE");
    if (st && *st && snprintf(path, sizeof path, "%s/darlingserver-spin-us", st) < (int)sizeof path) {
        unsigned long long v = read_us(path);
        if (v != ~0ull) spin_ns = v * 1000ull;
        next_read = now_ns() + 1000000000ull;
    } else {
        path[0] = 0;
    }
}

// polls for up to spin_ns (never past the caller's own timeout); returns the ready count (or -1), or 0 with *left set
// to the caller's timeout minus the time spent (-1 stays -1)
static int spin(int fd, struct epoll_event *ev, int n, int timeout, const sigset_t *mask, int *left) {
    *left = timeout;
    if (path[0]) {
        unsigned long long t = now_ns();
        if (t >= next_read) {
            next_read = t + 1000000000ull;
            unsigned long long v = read_us(path);
            spin_ns = v == ~0ull ? base_ns : v * 1000ull;
        }
    }
    if (timeout == 0 || spin_ns == 0) return 0;
    unsigned long long t0 = now_ns(), lim = spin_ns;
    if (timeout > 0 && (unsigned long long)timeout * 1000000ull < lim) lim = (unsigned long long)timeout * 1000000ull;
    for (;;) {
        int r = mask ? real_pwait(fd, ev, n, 0, mask) : real_wait(fd, ev, n, 0);
        if (r != 0) return r;
        unsigned long long el = now_ns() - t0;
        if (el >= lim) {
            if (timeout > 0) {
                long rem = timeout - (long)(el / 1000000ull);
                *left = rem > 0 ? (int)rem : 0;
            }
            return 0;
        }
        __builtin_ia32_pause();
    }
}

int epoll_wait(int fd, struct epoll_event *ev, int n, int timeout) {
    int left, r = spin(fd, ev, n, timeout, NULL, &left);
    if (r != 0) return r;
    return real_wait(fd, ev, n, left);
}

int epoll_pwait(int fd, struct epoll_event *ev, int n, int timeout, const sigset_t *mask) {
    int left, r = spin(fd, ev, n, timeout, mask, &left);
    if (r != 0) return r;
    return real_pwait(fd, ev, n, left, mask);
}
