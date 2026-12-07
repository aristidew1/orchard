"""Small shared helpers: running commands with timings, JSON I/O, host description."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


@dataclass
class CmdResult:
    argv: list[str]
    returncode: int
    stdout: str
    stderr: str
    seconds: float
    timed_out: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def tail(self, n: int = 40) -> str:
        lines = (self.stdout + ("\n" if self.stdout and self.stderr else "") + self.stderr).splitlines()
        return "\n".join(lines[-n:])


def run(argv: Sequence[str], *, cwd: str | os.PathLike | None = None, env: Mapping[str, str] | None = None,
        timeout: float | None = None, merge_env: bool = True, input_text: str | None = None) -> CmdResult:
    """Run a command, capture its output and wall time. Never raises on non-zero exit or timeout."""
    full_env = dict(os.environ) if merge_env else {}
    if env:
        full_env.update({k: v for k, v in env.items() if v is not None})
        for k, v in env.items():
            if v is None:
                full_env.pop(k, None)
    start = time.monotonic()
    args = list(map(str, argv))
    try:
        # A session of its own, so a timeout kills the whole process group: a child that spawns long-lived
        # grandchildren holding the pipes (x86sim's Darling helpers) must not keep this call waiting after the deadline.
        p = subprocess.Popen(args, cwd=cwd, env=full_env, stdin=subprocess.PIPE if input_text is not None else None,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                             start_new_session=os.name == "posix")
    except FileNotFoundError as e:
        return CmdResult(args, 127, "", str(e), time.monotonic() - start)
    try:
        out, err = p.communicate(input=input_text, timeout=timeout)
        return CmdResult(args, p.returncode, out, err, time.monotonic() - start)
    except subprocess.TimeoutExpired:
        _kill_group(p)
        try:
            out, err = p.communicate(timeout=10)
        except subprocess.TimeoutExpired:   # a grandchild outside the group still holds a pipe: give up on its output
            out, err = "", ""
        return CmdResult(args, -1, out or "", err or "", time.monotonic() - start, timed_out=True)


def _kill_group(p: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            import signal
            os.killpg(p.pid, signal.SIGKILL)
        else:
            p.kill()
    except (ProcessLookupError, PermissionError, OSError):
        try:
            p.kill()
        except OSError:
            pass


def which(name: str, extra_dirs: Iterable[str] = ()) -> str | None:
    for d in extra_dirs:
        cand = Path(d) / name
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return shutil.which(name)


def read_json(path: str | os.PathLike, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def retry_io(fn, *args, tries: int = 6, **kwargs):
    """Call fn, retrying on ENOMEM / EAGAIN / EIO. Under WSL a Windows drive (/mnt/c) is a 9p mount whose requests fail
    with ENOMEM when the kernel cannot find a contiguous buffer ("page allocation failure: order:7" in p9_tag_alloc,
    seen with five iOS phones running): a benchmark lost a whole app's results to one such write."""
    import errno
    for i in range(tries):
        try:
            return fn(*args, **kwargs)
        except OSError as e:
            if e.errno not in (errno.ENOMEM, errno.EAGAIN, errno.EIO) or i == tries - 1:
                raise
            time.sleep(0.5 * (i + 1))


def write_json(path: str | os.PathLike, data: Any) -> None:
    p = Path(path)
    text = json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"

    def write() -> None:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(p)

    retry_io(write)


def host_info() -> dict[str, Any]:
    info: dict[str, Any] = {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "cpus": os.cpu_count(),
    }
    if info["system"] == "Linux":
        info["wsl"] = "microsoft" in platform.release().lower()
        try:
            for line in Path("/etc/os-release").read_text().splitlines():
                if line.startswith("PRETTY_NAME="):
                    info["distro"] = line.split("=", 1)[1].strip('"')
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    info["cpu"] = line.split(":", 1)[1].strip()
                    break
            mem = Path("/proc/meminfo").read_text().splitlines()[0]
            info["mem_gb"] = round(int(mem.split()[1]) / 1024 / 1024, 1)
        except OSError:
            pass
    elif info["system"] == "Darwin":
        r = run(["sysctl", "-n", "machdep.cpu.brand_string"])
        info["cpu"] = r.stdout.strip()
        r = run(["sw_vers", "-productVersion"])
        info["macos"] = r.stdout.strip()
    return info


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def copy_tree(src: str | os.PathLike, dst: str | os.PathLike) -> None:
    """Fresh copy of a corpus app into a scratch directory (builds never touch the repository)."""
    dst = Path(dst)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns("build", "DerivedData", ".build", "*.xcuserdatad"))
