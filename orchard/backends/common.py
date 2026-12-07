"""Parsing shared by backends: compiler diagnostics and XCTest / Swift Testing result lines."""

from __future__ import annotations

import re

_DIAG = re.compile(r"^(?P<file>[^:\s][^:]*):(?P<line>\d+):(?P<col>\d+): (?P<kind>error|warning): (?P<msg>.*)$")


def diagnostics(log: str) -> tuple[list[str], list[str]]:
    """Unique `file:line: kind: message` diagnostics, with directories stripped so that two hosts compare."""
    errors, warnings = [], []
    seen = set()
    for line in log.splitlines():
        m = _DIAG.match(line.strip())
        if not m:
            continue
        name = m.group("file").replace("\\", "/").rsplit("/", 1)[-1]
        msg = re.sub(r"\s*\[#\w+\]$", "", m.group("msg").strip())
        key = f"{name}:{m.group('line')}: {m.group('kind')}: {msg}"
        if key in seen:
            continue
        seen.add(key)
        (errors if m.group("kind") == "error" else warnings).append(key)
    return errors, warnings


# Test Case '-[ProbeKitTests.ProbeKitTests testJSONRoundTrip]' passed (0.001 seconds).
_XCT = re.compile(r"Test Case '-\[(?P<cls>[\w.]+) (?P<name>\w+)\]' (?P<res>passed|failed|skipped)")
# Test case 'ProbeKitTests.testJSONRoundTrip()' passed on 'iPhone ...' (0.001 seconds)   (xcodebuild 16+ style)
_XCT2 = re.compile(r"Test case '(?P<cls>[\w.]+)\.(?P<name>\w+)\(\)' (?P<res>passed|failed|skipped)")
# ✔ Test addition() passed after 0.001 seconds.   /  ✘ Test x() failed  /  ➜ Test y() skipped
_ST = re.compile(r"[✔✘➜◇↳􁁛􀢄􀙟]?\s*Test (?:\"[^\"]*\" |)(?P<name>[\w]+)\((?P<args>[^)]*)\)(?: with \d+ test cases?)? (?P<res>passed|failed|skipped|recorded an issue)")
_EXPECTED = re.compile(r"Test Case '-\[(?P<cls>[\w.]+) (?P<name>\w+)\]' .*expected failure", re.I)


def parse_test_cases(log: str) -> dict[str, str]:
    cases: dict[str, str] = {}
    for line in log.splitlines():
        for rx in (_XCT, _XCT2):
            m = rx.search(line)
            if m:
                cls = m.group("cls").split(".")[-1]
                cases[f"{cls}/{m.group('name')}"] = m.group("res")
                break
        else:
            m = _ST.search(line)
            if m and m.group("res") != "recorded an issue":
                key = f"swift-testing/{m.group('name')}"
                prev = cases.get(key)
                # parameterised tests report once per argument and once overall; a failure wins
                if prev != "failed":
                    cases[key] = m.group("res")
    return cases


def wait_drawn_frame(capture, cap: float = 90.0, *, interval: float = 0.7, scale: float = 3,
                     status_bar_pt: float = 54, home_indicator_pt: float = 34) -> str:
    """Until a screen capture shows a drawn frame that holds still, or `cap` seconds. `capture(path)` writes a PNG.

    Drawn: the app's content (status bar and home indicator cropped, as the comparison masks them) is not one flat
    colour, such as a launch frame or a view that has not drawn yet. Still: under 0.2 % of pixels change at quarter
    size between three captures in a row (a text cursor's blink is far less). Both backends use it after the app's
    appear marker: the marker says the view appeared, not that it is drawn (x86sim: frames of 1.5-6 s on lavapipe;
    Apple's Simulator on GitHub's VM: list-dark captured blank in ref8-ios26). Returns "stable", "cap" or
    "no-screenshot" (Pillow missing)."""
    import shutil
    import tempfile
    import time
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return "no-screenshot"
    d = tempfile.mkdtemp(prefix="orchard-frame-")
    deadline = time.monotonic() + cap
    prev, still, i = None, 0, 0
    try:
        while time.monotonic() < deadline:
            i += 1
            path = f"{d}/f{i}.png"
            capture(path)
            try:
                with Image.open(path) as im:
                    g = im.convert("L")
                    top, bottom = int(status_bar_pt * scale), g.height - int(home_indicator_pt * scale)
                    if bottom - top > 16:
                        g = g.crop((0, top, g.width, bottom))
                    g = g.resize((max(1, g.width // 4), max(1, g.height // 4)))
            except OSError:
                time.sleep(interval)
                continue
            lo, hi = g.getextrema()
            if hi - lo < 8:                     # a flat frame: nothing drawn yet
                prev, still = None, 0
            elif prev is not None and prev.size == g.size:
                diff = ImageChops.difference(prev, g).point(lambda v: 255 if v > 8 else 0)
                changed = diff.histogram()[255] / (g.width * g.height)
                still = still + 1 if changed < 0.002 else 0
                if still >= 2:
                    return "stable"
            prev = g
            time.sleep(interval)
        return "cap"
    finally:
        shutil.rmtree(d, ignore_errors=True)
