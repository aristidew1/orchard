"""patch_simfb.py IN OUT: tonight's simfb changes on x86sim 0.11.0's host/simfb/simfb.c.

1. <device dir>/simfb.env: SIMFB_* settings for the phone (launchd jobs only see Bootstrap.Child, which passes SIMFB_HZ
   alone), read once; a variable already set wins.
2. SIMFB_TRACE=1: per present, a 64-byte record in <ring>.trace (shared memory beside the frame ring): SwapBegin entry,
   after the backpressure wait, SwapSubmit, GPU done (present fired), publish start and end (CLOCK_REALTIME ns), flags
   (1 superseded before publish, 2 a repeated frame not copied).
"""
import sys

src = open(sys.argv[1], encoding="utf-8").read()


def rep(old, new, count=1):
    global src
    n = src.count(old)
    if n != count:
        raise SystemExit(f"expected {count} of {old[:60]!r}, found {n}")
    src = src.replace(old, new)


rep("struct waiting { SFBSwapchainRef sc; IOSurfaceRef s; uint64_t target, id, t0ns; };",
    "// orchard: the present's times (CLOCK_REALTIME ns) for SIMFB_TRACE: SwapBegin entry, after its backpressure wait,\n"
    "// SwapSubmit, GPU work done (the present fired)\n"
    "struct ptimes { uint64_t tb, tbd, ts, tr; };\n"
    "struct waiting { SFBSwapchainRef sc; IOSurfaceRef s; uint64_t target, id, t0ns; struct ptimes pt; };")
rep("\tuint64_t seq;\n\tstruct disp* d;\n} *SFBSwapchainRef;",
    "\tuint64_t seq;\n\tstruct disp* d;\n\tuint64_t tb, tbd;   // orchard: SIMFB_TRACE, this swap's SwapBegin times\n} *SFBSwapchainRef;")
rep("\tuint64_t lazy_t0ns, st_lazy;\n", "\tuint64_t lazy_t0ns, st_lazy;\n\tstruct ptimes lazy_pt;\n")
rep("\tuint64_t vs_t0ns, vs_last_ns;\n", "\tuint64_t vs_t0ns, vs_last_ns;\n\tstruct ptimes vs_pt;\n\tstruct trace_hdr* trace;   // orchard: SIMFB_TRACE\n")
rep("struct ring_hdr;\n", "struct ring_hdr;\nstruct trace_hdr;\n")

# 1. simfb.env
rep("static void init_types(void) {\n\tstatic dispatch_once_t once;",
    """// orchard: SIMFB_* settings from <device dir>/simfb.env (KEY=VALUE lines; the directory of
// $SIMULATOR_CAPABILITIES). launchd jobs only see the device's Bootstrap.Child environment, which passes SIMFB_HZ
// alone, so SIMFB_MAX_INFLIGHT and the others could not reach the render server. A variable already set wins.
static void simfb_conf(void) {
	static dispatch_once_t once;
	dispatch_once(&once, ^{
		const char* caps = getenv("SIMULATOR_CAPABILITIES");
		const char* slash = caps ? strrchr(caps, '/') : NULL;
		if (!slash) return;
		char path[1100];
		snprintf(path, sizeof(path), "%.*s/simfb.env", (int)(slash - caps), caps);
		FILE* f = fopen(path, "r");
		if (!f) return;
		char line[256];
		while (fgets(line, sizeof(line), f)) {
			char* nl = strchr(line, '\\n');
			if (nl) *nl = 0;
			char* eq = strchr(line, '=');
			if (!eq || strncmp(line, "SIMFB_", 6)) continue;
			*eq = 0;
			if (!getenv(line)) setenv(line, eq + 1, 0);
			fprintf(stderr, "simfb: %s=%s (%s)\\n", line, getenv(line), path);
		}
		fclose(f);
	});
}

static void init_types(void) {
	simfb_conf();
	static dispatch_once_t once;""")

# 2. trace
rep("static void gpu_hook(void);\n// x86Sim: backpressure.",
    """static void gpu_hook(void);
static uint64_t wall_ns(void);
// orchard: SIMFB_TRACE=1: a record per present in <ring path>.trace (TRACE_N records, a ring; header: magic 'TBFS',
// version 1, record count, record size, records written so far)
#define TRACE_N 8192
struct trace_rec { uint64_t seq, tb, tbd, ts, tr, tp0, tp1; uint32_t flags, copy_us; };
struct trace_hdr { uint32_t magic, version, nrec, recsize; _Atomic uint64_t n; uint64_t pad[5]; struct trace_rec rec[TRACE_N]; };
static int trace_on = -1;
static pthread_mutex_t trace_lock = PTHREAD_MUTEX_INITIALIZER;
static void trace_put(struct disp* D, uint64_t seq, struct ptimes pt, uint64_t tp0, uint64_t tp1, uint32_t flags);
// x86Sim: backpressure.""")

rep("""EXPORT bool SFBSwapchainSwapBegin(SFBSwapchainRef sc, uint64_t t, CFErrorRef* e) {
	gpu_hook();
	if (sc->pending) { CFRelease(sc->pending); sc->pending = NULL; }
	begin_backpressure(sc->d ?: &disps[0]);
	return true;
}""", """EXPORT bool SFBSwapchainSwapBegin(SFBSwapchainRef sc, uint64_t t, CFErrorRef* e) {
	gpu_hook();
	if (sc->pending) { CFRelease(sc->pending); sc->pending = NULL; }
	sc->tb = wall_ns();
	begin_backpressure(sc->d ?: &disps[0]);
	sc->tbd = wall_ns();
	return true;
}""")

rep("static void dump(SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns);\n",
    "static void dump(SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns, struct ptimes pt);\n")
rep("""		IOSurfaceRef s = D->lazy_s; SFBSwapchainRef sc = D->lazy_sc;
		D->lazy_s = NULL; D->lazy_sc = NULL;
		atomic_store(&D->ring->held, 0);
		D->ring_pub_ns = 0;   // publish now (dump's own lazy check passes)
		dump(sc, s, D->lazy_t0ns);""", """		IOSurfaceRef s = D->lazy_s; SFBSwapchainRef sc = D->lazy_sc;
		D->lazy_s = NULL; D->lazy_sc = NULL;
		atomic_store(&D->ring->held, 0);
		D->ring_pub_ns = 0;   // publish now (dump's own lazy check passes)
		dump(sc, s, D->lazy_t0ns, D->lazy_pt);""")
rep("static bool lazy_hold(struct disp* D, SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns) {",
    "static bool lazy_hold(struct disp* D, SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns, struct ptimes pt) {")
rep("D->lazy_s = (IOSurfaceRef)CFRetain(s); D->lazy_sc = (SFBSwapchainRef)CFRetain(sc); D->lazy_t0ns = submit_ns;",
    "D->lazy_s = (IOSurfaceRef)CFRetain(s); D->lazy_sc = (SFBSwapchainRef)CFRetain(sc); D->lazy_t0ns = submit_ns; D->lazy_pt = pt;")
rep("""static void dump(SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns) {   // on dump_q
	struct disp* D = sc->d ?: &disps[0];
	if (lazy_hold(D, sc, s, submit_ns)) return;
	uint64_t t0 = now_ns();""", """static void dump(SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns, struct ptimes pt) {   // on dump_q
	struct disp* D = sc->d ?: &disps[0];
	if (lazy_hold(D, sc, s, submit_ns, pt)) return;
	uint64_t t0 = now_ns(), tp0 = wall_ns();""")
rep("""			atomic_store_explicit(&ring->seq, D->ring_frames, memory_order_release);
			ring_woke(ring_wake((void*)&ring->seq));
		}
		return;
	}""", """			atomic_store_explicit(&ring->seq, D->ring_frames, memory_order_release);
			ring_woke(ring_wake((void*)&ring->seq));
		}
		trace_put(D, D->ring_frames, pt, tp0, wall_ns(), 2);
		return;
	}""")
rep("""	uint64_t dt = now_ns() - t0;
	if (ring) {""", """	uint64_t dt = now_ns() - t0;
	trace_put(D, D->ring_frames, pt, tp0, wall_ns(), 0);
	if (ring) {""")
rep("""	IOSurfaceRef s = D->vs_s; SFBSwapchainRef sc = D->vs_sc; uint64_t t0ns = D->vs_t0ns;""",
    """	IOSurfaceRef s = D->vs_s; SFBSwapchainRef sc = D->vs_sc; uint64_t t0ns = D->vs_t0ns; struct ptimes pt = D->vs_pt;""")
rep("""	if (s) { dump(sc, s, t0ns); CFRelease(s); CFRelease(sc); }""", """	if (s) { dump(sc, s, t0ns, pt); CFRelease(s); CFRelease(sc); }""")
rep("""	uint64_t t0ns = present[i].t0ns;
	uint64_t w = now_ns() - present[i].t0ns;""", """	uint64_t t0ns = present[i].t0ns;
	struct ptimes pt = present[i].pt;
	pt.tr = wall_ns();
	uint64_t w = now_ns() - present[i].t0ns;""")
rep("""	if (vs_period_ns <= 1) { dispatch_async(dump_q, ^{ dump(sc, s, t0ns); CFRelease(s); CFRelease(sc); }); return; }
	if (D->vs_s) { CFRelease(D->vs_s); CFRelease(D->vs_sc); D->st_superseded++; }
	D->vs_s = s; D->vs_sc = sc; D->vs_t0ns = t0ns;""", """	if (vs_period_ns <= 1) { dispatch_async(dump_q, ^{ dump(sc, s, t0ns, pt); CFRelease(s); CFRelease(sc); }); return; }
	if (D->vs_s) { CFRelease(D->vs_s); CFRelease(D->vs_sc); D->st_superseded++; trace_put(D, 0, D->vs_pt, 0, 0, 1); }
	D->vs_s = s; D->vs_sc = sc; D->vs_t0ns = t0ns; D->vs_pt = pt;""")
rep("""		if (D->npresent == PRESENT_QUEUE) {   // full: the oldest is dropped
			CFRelease(present[0].s); CFRelease(present[0].sc); D->st_superseded++;""", """		if (D->npresent == PRESENT_QUEUE) {   // full: the oldest is dropped
			CFRelease(present[0].s); CFRelease(present[0].sc); D->st_superseded++; trace_put(D, 0, present[0].pt, 0, 0, 1);""")
rep("""		present[D->npresent++] = (struct waiting){ sc, s, gpu_commits, id, now_ns() };""",
    """		present[D->npresent++] = (struct waiting){ sc, s, gpu_commits, id, now_ns(), { sc->tb, sc->tbd, wall_ns(), 0 } };""")

# the trace writer, after now_ns / wall_ns
rep("""static uint64_t wall_ns(void) { struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts); return (uint64_t)ts.tv_sec * 1000000000ull + ts.tv_nsec; }
""", """static uint64_t wall_ns(void) { struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts); return (uint64_t)ts.tv_sec * 1000000000ull + ts.tv_nsec; }

// orchard: SIMFB_TRACE (see trace_hdr). seq: the ring's frame number (0 for a present dropped before its publish).
static void trace_put(struct disp* D, uint64_t seq, struct ptimes pt, uint64_t tp0, uint64_t tp1, uint32_t flags) {
	if (trace_on < 0) { const char* v = getenv("SIMFB_TRACE"); trace_on = v && *v && *v != '0'; }
	if (!trace_on) return;
	pthread_mutex_lock(&trace_lock);
	if (!D->trace) {
		char path[1100];
		snprintf(path, sizeof(path), "%s.trace", D->ring_path);
		int fd = open(path, O_RDWR | O_CREAT | O_TRUNC, 0644);
		void* m = MAP_FAILED;
		if (fd >= 0 && ftruncate(fd, sizeof(struct trace_hdr)) == 0)
			m = mmap(NULL, sizeof(struct trace_hdr), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
		if (fd >= 0) close(fd);
		if (m == MAP_FAILED) { trace_on = 0; pthread_mutex_unlock(&trace_lock); fprintf(stderr, "simfb: no trace at %s\\n", path); return; }
		D->trace = m;
		D->trace->magic = 'TBFS'; D->trace->version = 1; D->trace->nrec = TRACE_N; D->trace->recsize = sizeof(struct trace_rec);
		fprintf(stderr, "simfb: present trace %s\\n", path);
	}
	uint64_t n = atomic_load_explicit(&D->trace->n, memory_order_relaxed);
	uint64_t cu = tp1 > tp0 ? (tp1 - tp0) / 1000 : 0;
	D->trace->rec[n % TRACE_N] = (struct trace_rec){ seq, pt.tb, pt.tbd, pt.ts, pt.tr, tp0, tp1, flags, (uint32_t)cu };
	atomic_store_explicit(&D->trace->n, n + 1, memory_order_release);
	pthread_mutex_unlock(&trace_lock);
}
""")
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(src)
print("patched", sys.argv[2])

# 3. SIMFB_MIN_MS: publish a ready present at once when the last publish is at least that old, else at that age (a newer
# ready present replaces one held): no fixed 60 Hz grid, whose slot a ready frame could just miss (33 ms on screen)
src = open(sys.argv[2], encoding="utf-8").read()
rep("""static uint64_t vs_period_ns;
static void vsync_fire(struct disp* D) {   // on dump_q""", """static uint64_t vs_period_ns;
static uint64_t vs_min_ns = 1;   // orchard: SIMFB_MIN_MS (0: the refresh grid), read with SIMFB_HZ
static void vsync_fire(struct disp* D) {   // on dump_q""")
rep("""	D->vs_last_ns = (now - D->vs_last_ns < 2 * vs_period_ns) ? D->vs_last_ns + vs_period_ns : now;
	if (D->vs_last_ns > now) D->vs_last_ns = now;""", """	D->vs_last_ns = (now - D->vs_last_ns < 2 * vs_period_ns) ? D->vs_last_ns + vs_period_ns : now;
	if (D->vs_last_ns > now || vs_min_ns) D->vs_last_ns = now;   // orchard: SIMFB_MIN_MS counts from the publish""")
rep("""		vs_period_ns = f > 0 ? (uint64_t)(1e9 / f) : 1;
	}""", """		vs_period_ns = f > 0 ? (uint64_t)(1e9 / f) : 1;
		const char* mn = getenv("SIMFB_MIN_MS");
		vs_min_ns = mn && atof(mn) > 0 ? (uint64_t)(atof(mn) * 1e6) : 0;
		if (vs_min_ns) fprintf(stderr, "simfb: a ready present is published once the last publish is %.1f ms old (SIMFB_MIN_MS)\\n", vs_min_ns / 1e6);
	}""")
rep("""		uint64_t now = now_ns(), next = D->vs_last_ns + vs_period_ns;""",
    """		uint64_t now = now_ns(), next = D->vs_last_ns + (vs_min_ns ? vs_min_ns : vs_period_ns);""")

# 4. SIMFB_COPY_THREADS (default 4): the frame's copy into the ring in that many slices at once (dispatch_apply). One
# memcpy of a 1206x2622 frame (12.6 MB) took 2.5-4.7 ms on average (p99 15 ms) on this host, each frame's publish
# waiting for it.
rep("""static void dump(SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns, struct ptimes pt) {   // on dump_q""",
    """static long copy_threads = -1;
static void copy_frame(char* dst, const char* src, size_t n) {
	if (copy_threads < 0) {
		const char* v = getenv("SIMFB_COPY_THREADS");
		copy_threads = v ? atol(v) : 4;
		if (copy_threads < 1) copy_threads = 1;
		if (copy_threads > 16) copy_threads = 16;
	}
	if (copy_threads == 1 || n < (4u << 20)) { memcpy(dst, src, n); return; }
	size_t part = ((n / (size_t)copy_threads) + 4095) & ~(size_t)4095;
	dispatch_apply((size_t)copy_threads, dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), ^(size_t i) {
		size_t at = i * part;
		if (at < n) memcpy(dst + at, src + at, at + part <= n ? part : n - at);
	});
}
static void dump(SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns, struct ptimes pt) {   // on dump_q""")
rep("""		memcpy((char*)ring + RING_HDR + slot * ring_slot_bytes, IOSurfaceGetBaseAddress(s), (size_t)stride * h);""",
    """		{ uint64_t m0 = now_ns();
		  copy_frame((char*)ring + RING_HDR + slot * ring_slot_bytes, IOSurfaceGetBaseAddress(s), (size_t)stride * h);
		  dump_memcpy_us = (uint32_t)((now_ns() - m0) / 1000); }""")
# the trace's copy_us of a copied frame: the memcpy alone (tp1 - tp0 also holds the surface lock and the compare)
rep("""static void trace_put(struct disp* D, uint64_t seq, struct ptimes pt, uint64_t tp0, uint64_t tp1, uint32_t flags);
""", """static void trace_put(struct disp* D, uint64_t seq, struct ptimes pt, uint64_t tp0, uint64_t tp1, uint32_t flags);
static uint32_t dump_memcpy_us;   // on dump_q: the last frame's memcpy into the ring
""")
rep("""	uint64_t cu = tp1 > tp0 ? (tp1 - tp0) / 1000 : 0;""",
    """	uint64_t cu = flags == 0 ? dump_memcpy_us : (tp1 > tp0 ? (tp1 - tp0) / 1000 : 0);""")

# 5. SIMFB_SURFACE_LOCK=0: the frame is read without IOSurfaceLock / IOSurfaceUnlock (an IOKit call to the surface
# server in the simulator). The present already waited for its GPU work's completion, after which the surface's pages
# hold the result (mtlvk merges them back before it reports the completion).
rep("""static void dump(SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns, struct ptimes pt) {   // on dump_q""",
    """static int surface_lock = -1;
static void slock(IOSurfaceRef s, bool lock) {
	if (surface_lock < 0) { const char* v = getenv("SIMFB_SURFACE_LOCK"); surface_lock = !v || atol(v) != 0; }
	if (!surface_lock) return;
	if (lock) IOSurfaceLock(s, kIOSurfaceLockReadOnly, NULL); else IOSurfaceUnlock(s, kIOSurfaceLockReadOnly, NULL);
}
static void dump(SFBSwapchainRef sc, IOSurfaceRef s, uint64_t submit_ns, struct ptimes pt) {   // on dump_q""")
rep("""	IOSurfaceLock(s, kIOSurfaceLockReadOnly, NULL);
	uint32_t w = (uint32_t)IOSurfaceGetWidth(s)""", """	slock(s, true);
	uint32_t w = (uint32_t)IOSurfaceGetWidth(s)""")
rep("""		IOSurfaceUnlock(s, kIOSurfaceLockReadOnly, NULL);""", """		slock(s, false);""", count=3)
open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(src)
print("patched (pacing, copy, lock)", sys.argv[2])

# 6. with a third argument "defaults": the measured settings become the defaults (SIMFB_MAX_INFLIGHT 2, SIMFB_MIN_MS 13,
# SIMFB_SURFACE_LOCK 0); each variable still overrides (SIMFB_MAX_INFLIGHT=1 SIMFB_MIN_MS=0 SIMFB_SURFACE_LOCK=1
# SIMFB_COPY_THREADS=1: the old behaviour)
if len(sys.argv) > 3 and sys.argv[3] == "defaults":
    rep("""		max_inflight = v ? atol(v) : 1;""", """		max_inflight = v ? atol(v) : 2;   // orchard: 2 (was 1), measured in fluidity runs""")
    rep("""		vs_min_ns = mn && atof(mn) > 0 ? (uint64_t)(atof(mn) * 1e6) : 0;""",
        """		{ double m = mn ? atof(mn) : 13.0; vs_min_ns = m > 0 ? (uint64_t)(m * 1e6) : 0; }   // orchard: 13 ms by default; 0: the refresh grid""")
    rep("""// x86Sim: backpressure. A swap begins only once fewer than SIMFB_MAX_INFLIGHT (default 1) of this display's presents""",
        """// x86Sim: backpressure. A swap begins only once fewer than SIMFB_MAX_INFLIGHT (default 2; was 1) of this display's presents""")
    rep("""surface_lock = !v || atol(v) != 0; }""", """surface_lock = v && atol(v) != 0; }   // orchard: off by default""")
    open(sys.argv[2], "w", encoding="utf-8", newline="\n").write(src)
    print("patched (defaults)", sys.argv[2])
