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
