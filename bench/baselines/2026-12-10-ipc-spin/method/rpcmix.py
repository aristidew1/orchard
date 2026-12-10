#!/usr/bin/env python3
"""rpcmix.py PERF_SCRIPT_TXT TID... : which Mach trap each darlingserver call came from (perf record -e
syscalls:sys_enter_sendmsg --call-graph=fp; perf script -F tid,ip), symbolized against Darling's native
libsystem_kernel.dylib (llvm-nm into /tmp/sk.syms), per thread."""
import bisect
import collections
import sys

syms = []
for ln in open("/tmp/sk.syms"):
    p = ln.split()
    if len(p) >= 3:
        try:
            syms.append((int(p[0], 16), p[2]))
        except ValueError:
            pass
syms.sort()
addrs = [a for a, _ in syms]


def base_of(tid):
    tgid = next(ln.split()[1] for ln in open(f"/proc/{tid}/status") if ln.startswith("Tgid"))
    for ln in open(f"/proc/{tgid}/maps"):
        if "r-xp" in ln and ln.rstrip().endswith("/usr/lib/system/libsystem_kernel.dylib") and "memfd" not in ln:
            return int(ln.split("-")[0], 16)
    return None


tids = sys.argv[2:]
bases = {t: base_of(t) for t in tids}
cnt = collections.defaultdict(collections.Counter)
cur, frames = None, []


def flush():
    if cur is None or cur not in bases or bases[cur] is None:
        return
    names = []
    for ip in frames:
        off = ip - bases[cur]
        if 0 <= off < 0x200000:
            i = bisect.bisect_right(addrs, off) - 1
            names.append(syms[i][1])
    skip = ("_linux_syscall", "__darling_mach_syscall")
    pick = next((n for n in names if n not in skip and not n.startswith("_dserver_rpc_")), "?")
    rpc = next((n for n in names if n.startswith("_dserver_rpc_")), "?")
    cnt[cur][f"{pick} [{rpc}]"] += 1


for line in open(sys.argv[1]):
    p = line.split()
    if not p:
        flush(); cur, frames = None, []
        continue
    if len(p) == 1 and p[0].isdigit() and len(p[0]) > 3 and not line.startswith("\t"):
        flush(); cur, frames = p[0], []
        continue
    try:
        frames.append(int(p[0], 16))
    except ValueError:
        pass
flush()
for t in tids:
    c = cnt[t]
    tot = sum(c.values())
    print(f"== tid {t}: {tot} calls")
    for k, v in c.most_common(12):
        print(f"  {100 * v / tot:5.1f}%  {k}")
