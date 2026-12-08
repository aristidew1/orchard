// AtlasProbe (from SymRepro): does symbolicating a stack trace return inside an iOS app? Prints "ATLASPROBE ..." lines on stdout.
// Steps (launch arguments pick them, default: all in this order):
//   bt       backtrace() + backtrace_symbols()
//   nsthread [NSThread callStackSymbols]
//   dladdr   dladdr() of a function of this executable and of UIKit
//   cslist   CoreSymbolication with this image only (CSSymbolicatorCreateWithBinaryImageList, as Kotlin/Native does)
//   cspid    CoreSymbolication of the whole process (CSSymbolicatorCreateWithPid(getpid()))
//   cstask   CoreSymbolication of the whole process (CSSymbolicatorCreateWithTask(mach_task_self()))
// Each step runs on a worker thread; the main thread reports "ATLASPROBE HANG step=<name>" when one takes over 120 s.
#import <UIKit/UIKit.h>
#import <CoreFoundation/CFUUID.h>
#include <dlfcn.h>
#include <execinfo.h>
#include <mach/mach.h>
#include <mach-o/loader.h>
#include <mach-o/getsect.h>
#include <time.h>

typedef struct { unsigned long type; void *contents; } CSTypeRef;
typedef struct { unsigned long long location, length; } CSRange;
typedef struct { cpu_type_t cpu_type; cpu_subtype_t cpu_subtype; } CSArchitecture;
typedef struct { vm_address_t base, extent; char name[17]; } CSBinaryRelocationInformation;
typedef struct {
    vm_address_t base, extent;
    CFUUIDBytes uuid;
    CSArchitecture arch;
    const char *path;
    CSBinaryRelocationInformation *relocations;
    uint32_t relocationCount, flags;
} CSBinaryImageInformation;

static CSTypeRef (*CSSymbolicatorGetSourceInfoWithAddressAtTime)(CSTypeRef, unsigned long long, unsigned long long);
static uint32_t (*CSSourceInfoGetColumn)(CSTypeRef);
static void (*CSRelease)(CSTypeRef);
static CSTypeRef (*CSSymbolicatorCreateWithPid)(pid_t);
static CSTypeRef (*CSSymbolicatorCreateWithTask)(task_t);
static CSTypeRef (*CSSymbolicatorCreateWithBinaryImageList)(CSBinaryImageInformation *, uint32_t, uint32_t, void *);
static CSTypeRef (*CSSymbolicatorGetSymbolOwnerWithAddressAtTime)(CSTypeRef, unsigned long long, unsigned long long);
static CSTypeRef (*CSSymbolOwnerGetSymbolWithAddress)(CSTypeRef, unsigned long long);
static const char *(*CSSymbolOwnerGetName)(CSTypeRef);
static const char *(*CSSymbolGetName)(CSTypeRef);
static int (*CSSymbolForeachSourceInfo)(CSTypeRef, int (^)(CSTypeRef));
static const char *(*CSSourceInfoGetPath)(CSTypeRef);
static uint32_t (*CSSourceInfoGetLineNumber)(CSTypeRef);
static bool (*CSIsNull)(CSTypeRef);
static const unsigned long long kCSNow = 1ull << 63;

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1e3 + ts.tv_nsec / 1e6;
}
static void P(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void P(const char *fmt, ...) {
    char buf[4096];
    va_list a;
    va_start(a, fmt);
    vsnprintf(buf, sizeof buf, fmt, a);
    va_end(a);
    printf("ATLASPROBE %s\n", buf);
    fflush(stdout);
}

__attribute__((noinline)) static void probe_bt(void) {
    void *frames[64];
    int n = backtrace(frames, 64);
    P("bt frames=%d", n);
    char **s = backtrace_symbols(frames, n);
    for (int i = 0; s && i < n && i < 6; i++) P("bt %s", s[i]);
    free(s);
}
__attribute__((noinline)) static void probe_nsthread(void) {
    NSArray<NSString *> *s = [NSThread callStackSymbols];
    P("nsthread frames=%lu", (unsigned long)s.count);
    for (NSUInteger i = 0; i < s.count && i < 6; i++) P("nsthread %s", s[i].UTF8String);
}
__attribute__((noinline)) static void probe_dladdr(void) {
    Dl_info d;
    if (dladdr((void *)&probe_dladdr, &d)) P("dladdr self %s %s", d.dli_fname, d.dli_sname ? d.dli_sname : "(null)");
    else P("dladdr self failed");
    void *f = dlsym(RTLD_DEFAULT, "UIApplicationMain");
    if (f && dladdr(f, &d)) P("dladdr uikit %s %s", d.dli_fname, d.dli_sname ? d.dli_sname : "(null)");
}

static bool cs_load(void) {
    static void *cs;
    if (cs) return true;
    double t = now_ms();
    cs = dlopen("/System/Library/PrivateFrameworks/CoreSymbolication.framework/CoreSymbolication", RTLD_LAZY);
    if (!cs) { P("cs dlopen failed: %s", dlerror()); return false; }
#define L(n) n = (__typeof__(n))dlsym(cs, #n); if (!n) P("cs missing %s", #n);
    L(CSSymbolicatorCreateWithPid) L(CSSymbolicatorCreateWithTask) L(CSSymbolicatorCreateWithBinaryImageList)
    L(CSSymbolicatorGetSymbolOwnerWithAddressAtTime) L(CSSymbolOwnerGetSymbolWithAddress) L(CSSymbolOwnerGetName)
    L(CSSymbolGetName) L(CSSymbolForeachSourceInfo) L(CSSourceInfoGetPath) L(CSSourceInfoGetLineNumber) L(CSIsNull)
    L(CSSymbolicatorGetSourceInfoWithAddressAtTime) L(CSSourceInfoGetColumn) L(CSRelease)
#undef L
    P("cs dlopen ok ms=%.0f", now_ms() - t);
    return true;
}

static void cs_lookup(const char *tag, CSTypeRef sym, const char *what, void *addr) {
    double t = now_ms();
    CSTypeRef owner = CSSymbolicatorGetSymbolOwnerWithAddressAtTime(sym, (unsigned long long)addr, kCSNow);
    P("%s %s owner=%s ms=%.0f", tag, what, CSIsNull(owner) ? "(null)" : CSSymbolOwnerGetName(owner), now_ms() - t);
    if (CSIsNull(owner)) return;
    t = now_ms();
    CSTypeRef s = CSSymbolOwnerGetSymbolWithAddress(owner, (unsigned long long)addr);
    P("%s %s symbol=%s ms=%.0f", tag, what, CSIsNull(s) ? "(null)" : CSSymbolGetName(s), now_ms() - t);
    if (CSIsNull(s)) return;
    t = now_ms();
    __block int n = 0;
    char firstbuf[512] = "";
    char *first = firstbuf;
    CSSymbolForeachSourceInfo(s, ^int(CSTypeRef si) {
        if (!n++) snprintf(first, 512, "%s:%u", CSSourceInfoGetPath(si) ?: "(null)", CSSourceInfoGetLineNumber(si));
        return 0;
    });
    P("%s %s sourceinfos=%d first=%s ms=%.0f", tag, what, n, first, now_ms() - t);
    if (CSSymbolicatorGetSourceInfoWithAddressAtTime) {
        CSTypeRef si = CSSymbolicatorGetSourceInfoWithAddressAtTime(sym, (unsigned long long)addr, kCSNow);
        if (CSIsNull(si)) P("%s %s sourceinfo=(null)", tag, what);
        else P("%s %s sourceinfo=%s:%u:%u", tag, what, CSSourceInfoGetPath(si) ?: "(null)", CSSourceInfoGetLineNumber(si),
               CSSourceInfoGetColumn ? CSSourceInfoGetColumn(si) : 0);
    }
}
static void cs_lookups(const char *tag, CSTypeRef sym) {
    cs_lookup(tag, sym, "self", (void *)&cs_lookups);
    cs_lookup(tag, sym, "uikit", dlsym(RTLD_DEFAULT, "UIApplicationMain"));
    cs_lookup(tag, sym, "libsystem", dlsym(RTLD_DEFAULT, "malloc"));
}

__attribute__((noinline)) static void probe_cslist(void) {
    if (!cs_load() || !CSSymbolicatorCreateWithBinaryImageList) return;
    Dl_info d;
    dladdr((void *)&probe_cslist, &d);
    const struct mach_header_64 *mh = d.dli_fbase;
    unsigned long size = 0;
    uint8_t *text = getsegmentdata(mh, "__TEXT", &size);
    const struct load_command *lc = (const void *)(mh + 1);
    CFUUIDBytes uuid = {0};
    for (uint32_t i = 0; i < mh->ncmds; i++, lc = (const void *)((const char *)lc + lc->cmdsize))
        if (lc->cmd == LC_UUID) memcpy(&uuid, ((const struct uuid_command *)lc)->uuid, 16);
    static CSBinaryImageInformation info;
    static CSBinaryRelocationInformation rel;
    info.base = (vm_address_t)mh;
    info.extent = (vm_address_t)(text + size);
    info.uuid = uuid;
    info.arch = (CSArchitecture){CPU_TYPE_ARM64, CPU_SUBTYPE_ARM64_ALL};
    info.path = d.dli_fname;
    info.relocations = &rel;
    info.relocationCount = 1;
    strncpy(rel.name, "__TEXT", 16);
    rel.base = info.base;
    rel.extent = info.extent;
    double t = now_ms();
    CSTypeRef sym = CSSymbolicatorCreateWithBinaryImageList(&info, 1, 0, NULL);
    P("cslist create null=%d ms=%.0f", CSIsNull(sym), now_ms() - t);
    if (!CSIsNull(sym)) cs_lookups("cslist", sym);
}
__attribute__((noinline)) static void probe_cspid(void) {
    if (!cs_load() || !CSSymbolicatorCreateWithPid) return;
    double t = now_ms();
    CSTypeRef sym = CSSymbolicatorCreateWithPid(getpid());
    P("cspid create null=%d ms=%.0f", CSIsNull(sym), now_ms() - t);
    if (!CSIsNull(sym)) cs_lookups("cspid", sym);
}
// cap: CSSymbolicatorCreateWithPid with libatlascap armed: Dyld.framework's process snapshot (its scavenger's Apple
// Archive when no atlas is published) is dumped when it is freed.
__attribute__((noinline)) static void probe_cap(void) {
    if (!cs_load() || !CSSymbolicatorCreateWithPid) return;
    void (*arm)(int) = (void (*)(int))dlsym(RTLD_DEFAULT, "atlascap_arm");
    int (*dumps)(void) = (int (*)(void))dlsym(RTLD_DEFAULT, "atlascap_dumps");
    if (!arm) { P("cap: libatlascap missing"); return; }
    arm(1);
    CSTypeRef sym = CSSymbolicatorCreateWithPid(getpid());
    P("cap create null=%d dumps=%d", CSIsNull(sym), dumps ? dumps() : -1);
    if (!CSIsNull(sym) && CSRelease) CSRelease(sym);
    arm(0);
    P("cap released dumps=%d", dumps ? dumps() : -1);
}
// atlas: the compact image info ("atlas") the process's dyld_all_image_infos names, as Dyld.framework reads it.
__attribute__((noinline)) static void probe_atlas(void) {
    struct task_dyld_info di;
    mach_msg_type_number_t n = TASK_DYLD_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_DYLD_INFO, (task_info_t)&di, &n)) { P("atlas task_info failed"); return; }
    const uint8_t *b = (const uint8_t *)di.all_image_info_addr;
    const uint64_t ts = *(const uint64_t *)(b + 184), caddr = *(const uint64_t *)(b + 304), csize = *(const uint64_t *)(b + 312);
    P("atlas timestamp=%llu compact=%#llx+%llu", ts, caddr, csize);
    if (!caddr || !csize) return;
    const uint8_t *a = (const uint8_t *)caddr;
    char line[200];
    for (uint64_t off = 0; off < csize && off < 512; off += 32) {
        int k = 0;
        for (uint64_t i = off; i < off + 32 && i < csize; i++) k += snprintf(line + k, sizeof line - k, " %02x", a[i]);
        P("atlas %04llx:%s", off, line);
    }
}

// cstrace: CSSymbolicatorCreateWithPid and the lookups of this executable's function, with libatlascap's file trace
__attribute__((noinline)) static void probe_cstrace(void) {
    if (!cs_load() || !CSSymbolicatorCreateWithPid) return;
    void (*arm)(int) = (void (*)(int))dlsym(RTLD_DEFAULT, "atlascap_arm");
    if (!arm) { P("cstrace: libatlascap missing"); return; }
    arm(2);
    CSTypeRef sym = CSSymbolicatorCreateWithPid(getpid());
    P("cstrace create null=%d", CSIsNull(sym));
    if (!CSIsNull(sym)) cs_lookup("cstrace", sym, "self", (void *)&cs_lookups);
    arm(0);
}
// oso: can this process open the object file its debug map (N_OSO) names, at that path and under /Volumes/SystemRoot?
#include <sys/stat.h>
__attribute__((noinline)) static void probe_oso(void) {
    const char *paths[] = {"/root/work/translator/atlasprobe/obj/main.o", "/Volumes/SystemRoot/root/work/translator/atlasprobe/obj/main.o",
                           "/root", "/root/work"};
    for (unsigned i = 0; i < sizeof paths / sizeof *paths; i++) {
        struct stat st;
        int r = stat(paths[i], &st);
        P("oso stat %s = %d errno=%d size=%lld mtime=%ld", paths[i], r, r ? errno : 0, r ? 0LL : (long long)st.st_size,
          r ? 0L : (long)st.st_mtime);
    }
}

__attribute__((noinline)) static void probe_cstask(void) {
    if (!cs_load() || !CSSymbolicatorCreateWithTask) return;
    double t = now_ms();
    CSTypeRef sym = CSSymbolicatorCreateWithTask(mach_task_self());
    P("cstask create null=%d ms=%.0f", CSIsNull(sym), now_ms() - t);
    if (!CSIsNull(sym)) cs_lookups("cstask", sym);
}

// task_for_pid of the process itself: on XNU the answer is the name the caller already holds for its task port,
// mach_task_self(); code compares the two to know a task is its own (and must not be suspended, for one).
__attribute__((noinline)) static void probe_tfp(void) {
    mach_port_t t = MACH_PORT_NULL;
    kern_return_t kr = task_for_pid(mach_task_self(), getpid(), &t);
    P("tfp kr=%d task=%#x mach_task_self=%#x same=%d", kr, t, mach_task_self(), t == mach_task_self());
    pid_t p = -1;
    kern_return_t kr2 = pid_for_task(t, &p);
    P("tfp pid_for_task kr=%d pid=%d getpid=%d", kr2, p, getpid());
    mach_port_type_t ty = 0;
    mach_port_type(mach_task_self(), t, &ty);
    P("tfp port type=%#x", ty);
    struct task_basic_info_64 bi;
    mach_msg_type_number_t n = TASK_BASIC_INFO_64_COUNT;
    kern_return_t kr3 = task_info(t, TASK_BASIC_INFO_64, (task_info_t)&bi, &n);
    P("tfp task_info(basic) kr=%d suspend_count=%d", kr3, bi.suspend_count);
    if (t != mach_task_self() && t != MACH_PORT_NULL) mach_port_deallocate(mach_task_self(), t);
    // task_read_for_pid: a task read port (another port than the control port on XNU, so another name), and
    // mach_task_is_self, which tells whether a task port of any flavor is the caller's own task.
    extern kern_return_t task_read_for_pid(mach_port_t, int, mach_port_t *) __attribute__((weak_import));
    extern boolean_t mach_task_is_self(task_name_t) __attribute__((weak_import));
    mach_port_t r = MACH_PORT_NULL;
    kern_return_t kr4 = task_read_for_pid ? task_read_for_pid(mach_task_self(), getpid(), &r) : -1;
    P("trfp kr=%d task_read=%#x same_name=%d", kr4, r, r == mach_task_self());
    if (mach_task_is_self) {
        P("mach_task_is_self(mach_task_self())=%d", mach_task_is_self(mach_task_self()));
        if (r) P("mach_task_is_self(task_read)=%d", mach_task_is_self(r));
    } else P("mach_task_is_self missing");
    if (r) {
        pid_t p2 = -1;
        kern_return_t kr5 = pid_for_task(r, &p2);
        mach_port_type(mach_task_self(), r, &ty);
        P("trfp pid_for_task kr=%d pid=%d type=%#x", kr5, p2, ty);
        n = TASK_BASIC_INFO_64_COUNT;
        kern_return_t kr6 = task_info(r, TASK_BASIC_INFO_64, (task_info_t)&bi, &n);
        P("trfp task_info(basic) kr=%d", kr6);
        struct task_dyld_info di;
        n = TASK_DYLD_INFO_COUNT;
        kern_return_t kr7 = task_info(r, TASK_DYLD_INFO, (task_info_t)&di, &n);
        P("trfp task_info(dyld) kr=%d addr=%#llx size=%llu", kr7, di.all_image_info_addr, di.all_image_info_size);
        n = TASK_DYLD_INFO_COUNT;
        kr7 = task_info(mach_task_self(), TASK_DYLD_INFO, (task_info_t)&di, &n);
        P("self task_info(dyld) kr=%d addr=%#llx size=%llu", kr7, di.all_image_info_addr, di.all_image_info_size);
        if (r != mach_task_self()) mach_port_deallocate(mach_task_self(), r);
    }
}

// The dyld_all_image_infos task_info(TASK_DYLD_INFO) points at, for the control port and for a read port of itself.
#include <mach-o/dyld.h>
static void dump_infos(const char *tag, mach_port_t task) {
    struct task_dyld_info di;
    mach_msg_type_number_t n = TASK_DYLD_INFO_COUNT;
    kern_return_t kr = task_info(task, TASK_DYLD_INFO, (task_info_t)&di, &n);
    if (kr) { P("%s task_info kr=%d", tag, kr); return; }
    const uint8_t *b = (const uint8_t *)di.all_image_info_addr;
    const uint32_t ver = *(const uint32_t *)b, cnt = *(const uint32_t *)(b + 4);
    const uint64_t arr = *(const uint64_t *)(b + 8), ts = *(const uint64_t *)(b + 184);
    const uint64_t caddr = *(const uint64_t *)(b + 304), csize = *(const uint64_t *)(b + 312);
    const uint32_t plat = *(const uint32_t *)(b + 320);
    P("%s addr=%#llx size=%llu format=%d version=%u count=%u infoArray=%#llx dyld=%#llx timestamp=%llu compact=%#llx+%llu platform=%u",
      tag, di.all_image_info_addr, di.all_image_info_size, di.all_image_info_format, ver, cnt, arr,
      *(const uint64_t *)(b + 32), ts, caddr, csize, plat);
    for (uint32_t i = 0; arr && i < cnt && i < 3; i++) {
        const uint64_t *e = (const uint64_t *)(arr + 24 * i);
        P("%s image[%u] %#llx %s", tag, i, e[0], e[1] ? (const char *)e[1] : "(null)");
    }
}
__attribute__((noinline)) static void probe_dyldinfo(void) {
    P("dyldinfo _dyld_image_count=%u", _dyld_image_count());
    dump_infos("dyldinfo self", mach_task_self());
    extern kern_return_t task_read_for_pid(mach_port_t, int, mach_port_t *) __attribute__((weak_import));
    mach_port_t r = MACH_PORT_NULL;
    if (task_read_for_pid && !task_read_for_pid(mach_task_self(), getpid(), &r)) {
        dump_infos("dyldinfo read", r);
        mach_port_deallocate(mach_task_self(), r);
    }
}

static void run_steps(NSArray<NSString *> *steps) {
    NSDictionary<NSString *, void (^)(void)> *all = @{
        @"bt" : ^{ probe_bt(); }, @"nsthread" : ^{ probe_nsthread(); }, @"dladdr" : ^{ probe_dladdr(); },
        @"cslist" : ^{ probe_cslist(); }, @"cspid" : ^{ probe_cspid(); }, @"cstask" : ^{ probe_cstask(); },
        @"tfp" : ^{ probe_tfp(); }, @"dyldinfo" : ^{ probe_dyldinfo(); },
        @"cap" : ^{ probe_cap(); }, @"atlas" : ^{ probe_atlas(); }, @"oso" : ^{ probe_oso(); }, @"cstrace" : ^{ probe_cstrace(); },
    };
    for (NSString *name in steps) {
        void (^b)(void) = all[name];
        if (!b) { P("unknown step %s", name.UTF8String); continue; }
        dispatch_semaphore_t done = dispatch_semaphore_create(0);
        __block double ms = 0;
        P("step=%s begin", name.UTF8String);
        [NSThread detachNewThreadWithBlock:^{
            double t = now_ms();
            b();
            ms = now_ms() - t;
            dispatch_semaphore_signal(done);
        }];
        if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 120 * NSEC_PER_SEC))) {
            P("HANG step=%s (no return in 120 s)", name.UTF8String);
            dispatch_semaphore_wait(done, DISPATCH_TIME_FOREVER);
            P("step=%s returned late", name.UTF8String);
        }
        P("step=%s end ms=%.0f", name.UTF8String, ms);
    }
    P("done");
}

// iOS 27 requires the scene life cycle (UIApplicationSceneManifest in Info.plist names this class)
@interface SceneDelegate : UIResponder <UIWindowSceneDelegate>
@property(nonatomic, strong) UIWindow *window;
@end
@implementation SceneDelegate
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    UIViewController *vc = [UIViewController new];
    vc.view.backgroundColor = UIColor.systemTealColor;
    self.window.rootViewController = vc;
    [self.window makeKeyAndVisible];
}
@end

@interface AppDelegate : UIResponder <UIApplicationDelegate>
@end
@implementation AppDelegate
- (BOOL)application:(UIApplication *)app didFinishLaunchingWithOptions:(NSDictionary *)opts {
    NSMutableArray<NSString *> *steps = [NSMutableArray array];
    for (NSString *a in [NSProcessInfo.processInfo.arguments subarrayWithRange:NSMakeRange(1, NSProcessInfo.processInfo.arguments.count - 1)])
        if (![a hasPrefix:@"-"]) [steps addObject:a];
    if (!steps.count) [steps addObjectsFromArray:@[ @"bt", @"nsthread", @"dladdr", @"cslist", @"cspid", @"cstask" ]];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{ run_steps(steps); });
    return YES;
}
@end

int main(int argc, char *argv[]) {
    @autoreleasepool {
        P("start pid=%d", getpid());
        return UIApplicationMain(argc, argv, nil, NSStringFromClass(AppDelegate.class));
    }
}
