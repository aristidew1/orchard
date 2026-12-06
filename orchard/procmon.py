"""Run a process while time-stamping every output line and sampling the resources of its process tree.

Used for app launches: the time at which markers such as `ORCHARD-EVENT appear` are printed gives the
launch time, and the sampler gives peak RSS and CPU time of every descendant process (Linux /proc) or of
processes matching a name (macOS `ps`, for apps started by the simulator rather than by us).
"""

from __future__ import annotations

import os
import platform
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

_CLK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
_PAGE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096


@dataclass
class Monitored:
    argv: list[str]
    returncode: int
    seconds: float
    lines: list[tuple[float, str]] = field(default_factory=list)
    timed_out: bool = False
    peak_rss_mb: float | None = None
    cpu_seconds: float | None = None

    @property
    def stdout(self) -> str:
        return "\n".join(l for _, l in self.lines)

    def first(self, prefix: str) -> float | None:
        for t, line in self.lines:
            if prefix in line:
                return t
        return None


def _children_linux(root: int) -> list[int]:
    parents: dict[int, int] = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open(f"/proc/{d}/stat") as f:
                    parts = f.read().rsplit(")", 1)[1].split()
                parents[int(d)] = int(parts[1])
            except (OSError, IndexError, ValueError):
                pass
    out, frontier = [], [root]
    while frontier:
        p = frontier.pop()
        out.append(p)
        frontier.extend(c for c, pp in parents.items() if pp == p)
    return out


def _sample_linux(pids: list[int]) -> tuple[float, dict[int, float]]:
    rss, cpu = 0.0, {}
    for p in pids:
        try:
            with open(f"/proc/{p}/statm") as f:
                rss += int(f.read().split()[1]) * _PAGE
            with open(f"/proc/{p}/stat") as f:
                parts = f.read().rsplit(")", 1)[1].split()
            cpu[p] = (int(parts[11]) + int(parts[12])) / _CLK
        except (OSError, IndexError, ValueError):
            pass
    return rss / 1e6, cpu


def _sample_ps(match) -> tuple[float, dict[int, float]]:
    """Processes whose command line contains `match` (a string) or matches it (a compiled regex)."""
    try:
        out = subprocess.run(["ps", "-axo", "pid=,rss=,time=,command="], capture_output=True, text=True).stdout
    except OSError:
        return 0.0, {}
    rss, cpu = 0.0, {}
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) == 4 and (match.search(parts[3]) if hasattr(match, "search") else match in parts[3]):
            rss += int(parts[1]) * 1024
            t = parts[2].replace("-", ":").split(":")
            secs = 0.0
            for x in t:
                secs = secs * 60 + float(x)
            cpu[int(parts[0])] = secs
    return rss / 1e6, cpu


def monitor(argv: Sequence[str], *, env: Mapping[str, str] | None = None, cwd: str | os.PathLike | None = None,
            timeout: float = 120, ps_match: str | None = None, stop_when: str | None = None,
            interval: float = 0.1, on_line=None, stop_event: threading.Event | None = None) -> Monitored:
    """Run `argv`; returns its time-stamped output lines (seconds since start) and resource samples.

    `ps_match`: sample processes whose command line contains this string (macOS simulator apps) instead
    of the child tree. `stop_when`: terminate the process once a line containing this text is seen.
    `stop_event`: another thread sets it to end the run the same way (not counted as a timeout).
    """
    full_env = dict(os.environ)
    if env:
        for k, v in env.items():
            if v is None:
                full_env.pop(k, None)
            else:
                full_env[k] = v
    start = time.monotonic()
    proc = subprocess.Popen(list(map(str, argv)), cwd=cwd, env=full_env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1,
                            start_new_session=True)
    result = Monitored(list(map(str, argv)), -1, 0.0)
    stop = stop_event or threading.Event()
    peak, cpu_by_pid = 0.0, {}

    def reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            result.lines.append((time.monotonic() - start, line.rstrip("\n")))
            if on_line is not None:   # another thread can wait for a marker as it arrives
                on_line(line)
            if stop_when and stop_when in line:
                stop.set()

    def sampler() -> None:
        nonlocal peak
        linux = platform.system() == "Linux" and Path("/proc").is_dir()
        while proc.poll() is None:
            if ps_match:
                rss, cpu = _sample_ps(ps_match)
            elif linux:
                rss, cpu = _sample_linux(_children_linux(proc.pid))
            else:
                rss, cpu = 0.0, {}
            peak = max(peak, rss)
            for p, c in cpu.items():
                cpu_by_pid[p] = max(cpu_by_pid.get(p, 0.0), c)
            time.sleep(interval)

    rt = threading.Thread(target=reader, daemon=True)
    st = threading.Thread(target=sampler, daemon=True)
    rt.start()
    st.start()
    deadline = start + timeout
    while proc.poll() is None:
        if stop.is_set() or time.monotonic() > deadline:
            result.timed_out = not stop.is_set()
            try:
                os.killpg(proc.pid, 15)
            except OSError:
                proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, 9)
                except OSError:
                    proc.kill()
            break
        time.sleep(0.05)
    proc.wait()
    rt.join(2)
    st.join(2)
    result.returncode = proc.returncode
    result.seconds = time.monotonic() - start
    result.peak_rss_mb = round(peak, 1) if peak else None
    result.cpu_seconds = round(sum(cpu_by_pid.values()), 2) if cpu_by_pid else None
    return result
