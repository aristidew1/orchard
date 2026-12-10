#!/usr/bin/env python3
"""rpclat.py CLIENT_KPID SERVER_KPID [SECONDS]: where a darlingserver call's round trip goes. Records (tracefs, kernel
pids) the client thread's and darlingserver's system calls and context switches, then per call of the client
(sendmsg on its server socket, then the recvmsg that gets the answer):
  to_server   client sendmsg -> darlingserver on a CPU (already running: 0)
  server      -> darlingserver's sendmsg of the answer (the first one after the call's arrival)
  to_client   -> client back from recvmsg
and darlingserver's own CPU use, calls per second and context switches."""
import collections
import re
import statistics
import sys
import time

T = "/sys/kernel/tracing"
secs = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5


def w(p, s):
    open(f"{T}/{p}", "w").write(s)


def kpid(arg):
    """a kernel pid, or the busiest kernel pid of the thread name `arg` over 0.4 s (tracefs sees the VM's pids)"""
    if arg.isdigit():
        return int(arg)
    w("tracing_on", "0"); w("trace", "")
    w("events/sched/sched_switch/filter", f'prev_comm=="{arg}"')
    w("events/sched/sched_switch/enable", "1"); w("tracing_on", "1"); time.sleep(0.4); w("tracing_on", "0")
    w("events/sched/sched_switch/enable", "0"); w("events/sched/sched_switch/filter", "0")
    c = collections.Counter(re.findall(r"prev_pid=(\d+)", open(f"{T}/trace").read()))
    return int(c.most_common(1)[0][0])


cli, srv = kpid(sys.argv[1]), kpid(sys.argv[2])
print(f"client {sys.argv[1]} = {cli}, server {sys.argv[2]} = {srv}")


flt = f"common_pid=={cli}||common_pid=={srv}"
w("tracing_on", "0"); w("trace_clock", "mono"); w("buffer_size_kb", "32768"); w("trace", "")
for e in ("raw_syscalls/sys_enter", "raw_syscalls/sys_exit"):
    w(f"events/{e}/filter", flt); w(f"events/{e}/enable", "1")
w("events/sched/sched_switch/filter", f"prev_pid=={cli}||next_pid=={cli}||prev_pid=={srv}||next_pid=={srv}")
w("events/sched/sched_switch/enable", "1")
w("tracing_on", "1"); time.sleep(secs); w("tracing_on", "0")
for e in ("raw_syscalls/sys_enter", "raw_syscalls/sys_exit", "sched/sched_switch"):
    w(f"events/{e}/enable", "0"); w(f"events/{e}/filter", "0")
raw = open(f"{T}/trace").read()

LINE = re.compile(r"^\s*(.+?)-(\d+)\s+\[(\d+)\].*?\s(\d+\.\d+): (\w+): (.*)$")
ev = []
for ln in raw.splitlines():
    m = LINE.match(ln)
    if m:
        ev.append((float(m.group(4)), int(m.group(2)), m.group(5), m.group(6), int(m.group(3))))
ev.sort()
on = {cli: None, srv: None}
srv_busy = 0.0
srv_cpu = collections.Counter()
calls, cur = [], None
srv_sends = []          # darlingserver sendmsg/sendto exits
srv_in = []             # darlingserver switched in
cli_nr = collections.Counter()
fds = collections.Counter()
srv_nr = collections.Counter()
for ts, pid, kind, rest, cpu in ev:
    if kind == "sched_switch":
        kv = dict(re.findall(r"(\w+)=(\S+)", rest))
        pp, np_ = int(kv["prev_pid"]), int(kv["next_pid"])
        if pp == srv and on[srv] is not None:
            srv_busy += ts - on[srv]; on[srv] = None
        if np_ == srv:
            on[srv] = ts; srv_in.append(ts); srv_cpu[cpu] += 1
        if pp == cli:
            on[cli] = None
        if np_ == cli:
            on[cli] = ts
    elif kind == "sys_enter":
        nr = int(rest.split()[1])
        (cli_nr if pid == cli else srv_nr)[nr] += 1
        if pid == cli and nr == 46:
            fd = rest.split("(")[1].split(",")[0]
            fds[fd] += 1
            cur = {"send": ts, "fd": fd}
    elif kind == "sys_exit":
        nr = int(rest.split()[1])
        if pid == srv and nr in (44, 46, 307):
            srv_sends.append(ts)
        if pid == cli and nr == 47 and cur and "recv" not in cur:
            cur["recv"] = ts
            calls.append(cur); cur = None
dur = ev[-1][0] - ev[0][0] if ev else secs
import bisect  # noqa: E402
res = collections.defaultdict(list)
rpcfd = fds.most_common(1)[0][0] if fds else None
calls = [c for c in calls if c["fd"] == rpcfd]
long_ = [c for c in calls if c["recv"] - c["send"] > 0.0005]
print(f"server socket fd {rpcfd}; {len(long_)} calls over 0.5 ms (blocking receives: waiting for a message, not overhead) left out")
calls = [c for c in calls if c["recv"] - c["send"] <= 0.0005]
for c in calls:
    s, r = c["send"], c["recv"]
    i = bisect.bisect_left(srv_in, s)
    wake = srv_in[i] if i < len(srv_in) and srv_in[i] < r else s   # server already on a CPU: no wake
    j = bisect.bisect_left(srv_sends, s)
    rep = srv_sends[j] if j < len(srv_sends) and srv_sends[j] < r else None
    res["total"].append((r - s) * 1e6)
    res["to_server"].append((wake - s) * 1e6)
    if rep:
        res["server"].append((rep - wake) * 1e6)
        res["to_client"].append((r - rep) * 1e6)
q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))] if xs else 0  # noqa: E731
print(f"{len(calls)} calls in {dur:.2f} s ({len(calls) / dur:.0f}/s); darlingserver busy {100 * srv_busy / dur:.1f}%, "
      f"{len(srv_in) / dur:.0f} switch-ins/s on {len(srv_cpu)} CPUs")
for k in ("total", "to_server", "server", "to_client"):
    xs = res[k]
    if xs:
        print(f"  {k:10s} p50 {statistics.median(xs):6.1f} us  p90 {q(xs, .9):6.1f}  avg {sum(xs) / len(xs):6.1f}")
print("client syscalls/s:", {k: round(v / dur) for k, v in cli_nr.most_common(8)})
print("server syscalls/s:", {k: round(v / dur) for k, v in srv_nr.most_common(8)})
