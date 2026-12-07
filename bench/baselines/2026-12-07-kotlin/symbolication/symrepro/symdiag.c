// libsymdiag.dylib (diagnostics, inserted with DYLD_INSERT_LIBRARIES): logs the sysctlbyname names and task_suspend
// calls of images outside the dyld cache, and refuses task_suspend of the process's own task when
// SYMDIAG_REFUSE_SUSPEND=1 (to see what CoreSymbolication returns then). Lines start with "SYMDIAG".
#include <dlfcn.h>
#include <errno.h>
#include <mach/mach.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <unistd.h>
#include <stdarg.h>
static void out(const char *fmt, ...) {
    char b[1024];
    va_list a;
    va_start(a, fmt);
    int n = vsnprintf(b, sizeof b, fmt, a);
    va_end(a);
    if (n > 0) write(1, b, n < (int)sizeof b ? n : (int)sizeof b - 1);
}

#define DYLD_INTERPOSE(_replacement, _replacee) \
    __attribute__((used)) static struct { const void *replacement; const void *replacee; } _interpose_##_replacee \
    __attribute__((section("__DATA,__interpose"))) = {(const void *)(unsigned long)&_replacement, (const void *)(unsigned long)&_replacee};

extern boolean_t mach_task_is_self(task_name_t);

static const char *where(void *ra, unsigned long *off) {
    Dl_info d = {0};
    dladdr(ra, &d);
    *off = (unsigned long)((char *)ra - (char *)d.dli_fbase);
    const char *s = d.dli_fname ? strrchr(d.dli_fname, '/') : NULL;
    return s ? s + 1 : (d.dli_fname ? d.dli_fname : "?");
}

static int diag_sysctlbyname(const char *name, void *oldp, size_t *oldlenp, void *newp, size_t newlen) {
    int r = sysctlbyname(name, oldp, oldlenp, newp, newlen);
    int e = errno;
    out("SYMDIAG sysctlbyname(%s) = %d errno=%d lr=%p\n", name, r, r ? e : 0, __builtin_return_address(0));
    errno = e;
    return r;
}
DYLD_INTERPOSE(diag_sysctlbyname, sysctlbyname)

static kern_return_t diag_task_suspend(task_read_t task) {
    unsigned long off;
    const char *w = where(__builtin_return_address(0), &off);
    const int self = mach_task_is_self(task);
    const int refuse = self && getenv("SYMDIAG_REFUSE_SUSPEND");
    out("SYMDIAG task_suspend(%#x) self=%d control=%d from %s+%#lx%s\n", task, self, task == mach_task_self(), w, off,
            refuse ? " -> refused" : "");
    if (refuse) return KERN_INVALID_ARGUMENT;
    if (self && task != mach_task_self() && getenv("SYMDIAG_FAKE_SUSPEND")) { out("SYMDIAG   faked\n"); return KERN_SUCCESS; }
    return task_suspend(task);
}
DYLD_INTERPOSE(diag_task_suspend, task_suspend)

static kern_return_t diag_task_resume(task_read_t task) {
    const int self = mach_task_is_self(task);
    out("SYMDIAG task_resume(%#x) self=%d control=%d\n", task, self, task == mach_task_self());
    if (self && task != mach_task_self() && getenv("SYMDIAG_FAKE_SUSPEND")) return KERN_SUCCESS;
    return task_resume(task);
}
DYLD_INTERPOSE(diag_task_resume, task_resume)
