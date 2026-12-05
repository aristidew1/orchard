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
    try:
        p = subprocess.run(list(map(str, argv)), cwd=cwd, env=full_env, capture_output=True, text=True,
                           timeout=timeout, input=input_text, errors="replace")
        return CmdResult(list(map(str, argv)), p.returncode, p.stdout, p.stderr, time.monotonic() - start)
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = e.stderr.decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        return CmdResult(list(map(str, argv)), -1, out, err, time.monotonic() - start, timed_out=True)
    except FileNotFoundError as e:
        return CmdResult(list(map(str, argv)), 127, "", str(e), time.monotonic() - start)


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


def write_json(path: str | os.PathLike, data: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)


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
