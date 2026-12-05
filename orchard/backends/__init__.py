"""Backends drive a concrete toolchain + simulator behind one interface.

- `isim`  — Linux: isim's clean-room SDK, `isim build`, `isim run`, `isim test` (default backend).
- `xcode` — macOS on Apple hardware: `xcodebuild` + `xcrun simctl`. Used only to produce the
  reference measurements the Linux backend is compared against.
- `x86sim` — Linux, opt-in and for personal use only: Apple's real iOS 27 simulator runtime through x86sim. Apple's
  files stay on the user's machine; orchard never publishes them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class DeviceSpec:
    """A device to run on, named the way each backend understands it."""
    key: str = "iphone16pro"          # orchard / isim identifier
    apple_name: str = "iPhone 16 Pro"  # simctl device type name
    os: str = "18"                     # major iOS version
    scale: int = 3
    appearance: str = "light"


DEVICES = {
    "iphone16pro": DeviceSpec("iphone16pro", "iPhone 16 Pro", "18", 3),
    "iphone16promax": DeviceSpec("iphone16promax", "iPhone 16 Pro Max", "18", 3),
    "iphone16e": DeviceSpec("iphone16e", "iPhone 16e", "18", 3),
    "iphone17": DeviceSpec("iphone17", "iPhone 17", "26", 3),
    "iphone17pro": DeviceSpec("iphone17pro", "iPhone 17 Pro", "26", 3),
    "iphonese": DeviceSpec("iphonese", "iPhone SE (3rd generation)", "18", 2),
    "ipadpro11": DeviceSpec("ipadpro11", "iPad Pro 11-inch (M4)", "18", 2),
}


@dataclass
class BuildOutcome:
    ok: bool
    seconds: float
    returncode: int
    app: str | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    log_tail: str = ""
    command: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class LaunchOutcome:
    ok: bool
    exit_code: int
    seconds: float
    timed_out: bool
    crashed: bool
    lines: list[str] = field(default_factory=list)
    events: dict[str, float] = field(default_factory=dict)
    peak_rss_mb: float | None = None
    cpu_seconds: float | None = None
    screenshots: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = self.__dict__.copy()
        d["lines_tail"] = d.pop("lines")[-60:]
        return d


@dataclass
class TestOutcome:
    ok: bool
    seconds: float
    returncode: int
    cases: dict[str, str] = field(default_factory=dict)  # "Target.Class/testName" -> passed|failed|skipped|expected-failure
    log_tail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def get_backend(name: str, **kw: Any):
    if name == "isim":
        from .isim import IsimBackend
        return IsimBackend(**kw)
    if name == "xcode":
        from .xcode import XcodeBackend
        return XcodeBackend(**kw)
    if name == "x86sim":   # opt-in, personal use: Apple's own runtime on Linux (see backends/x86sim.py)
        from .x86sim import X86simBackend
        return X86simBackend(**kw)
    raise ValueError(f"unknown backend {name!r} (isim, xcode, x86sim)")
