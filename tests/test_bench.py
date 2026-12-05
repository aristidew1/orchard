"""Unit tests of the harness logic that decides scores: probe parsing, classification, diagnostics and
test-result parsing, image metrics, and the rule that no parity score exists without a reference."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from orchard.backends.common import diagnostics, parse_test_cases
from orchard.bench.compare import classify, compare_probes, scores
from orchard.bench.imaging import compare_images
from orchard.bench.runner import parse_probes


def test_parse_probes():
    lines = ["noise", 'ORCHARD-PROBE-BEGIN {"app":"x"}', 'ORCHARD-PROBE {"k":"a.b","v":[1,"x"]}',
             'ORCHARD-PROBE {"k":"c","v":{"w":1.5}}', "ORCHARD-PROBE {broken", 'ORCHARD-PROBE-DONE {"count":2}']
    probes, meta = parse_probes(lines)
    assert probes == {"a.b": [1, "x"], "c": {"w": 1.5}}
    assert meta == {"begin": True, "done": 2, "bad_lines": 1}


@pytest.mark.parametrize("ref,cand,expected", [
    (1, 1, "equal"), ("a", "a", "equal"), (0.1, 0.1 + 1e-12, "close"), (17.0, 17.3, "near"),
    (17.0, 19.0, "different"), ([1, 2], [1, 2.2], "near"), ({"w": 1}, {"w": 1, "h": 2}, "different"),
    ("a", "b", "different"), (True, 1, "equal"),
])
def test_classify(ref, cand, expected):
    # True == 1 in Python; JSON booleans and ints never collide in probe output because each probe key has one type.
    assert classify(ref, cand) == expected


def test_compare_probes_groups_and_info_excluded():
    ref = {"uikit.a": 1, "uikit.b": 2.0, "foundation.c": "x", "info.os": "18.5", "swift.d": [1]}
    cand = {"uikit.a": 1, "uikit.b": 2.3, "foundation.c": "y", "info.os": "18.0"}
    r = compare_probes(ref, cand)
    assert r["rows"]["info.os"]["status"] == "info"
    assert r["rows"]["swift.d"]["status"] == "missing"
    assert r["groups"]["uikit"]["percent"] == 75.0
    assert r["total"] == 4


def test_diagnostics_strip_dirs_and_dedupe():
    log = ("/a/b/File.swift:3:5: error: bad thing [#Foo]\n/c/File.swift:3:5: error: bad thing\n"
           "x/Other.m:10:1: warning: careful\nnot a diagnostic: error\n")
    errors, warnings = diagnostics(log)
    assert errors == ["File.swift:3: error: bad thing"]
    assert warnings == ["Other.m:10: warning: careful"]


def test_test_cases_xctest_and_swift_testing():
    log = "\n".join([
        "Test Case '-[ProbeKitTests.ProbeKitTests testA]' passed (0.001 seconds).",
        "Test Case '-[ProbeKitTests.ProbeKitTests testB]' failed (0.002 seconds).",
        "Test Case '-[ProbeKitTests.ProbeKitTests testC]' skipped (0.000 seconds).",
        "✔ Test addition() passed after 0.001 seconds.",
        "✘ Test positive(_:) failed after 0.002 seconds with 1 issue.",
        "✔ Test counted(_:) with 3 test cases passed after 0.001 seconds.",
    ])
    cases = parse_test_cases(log)
    assert cases["ProbeKitTests/testA"] == "passed"
    assert cases["ProbeKitTests/testB"] == "failed"
    assert cases["ProbeKitTests/testC"] == "skipped"
    assert cases["swift-testing/addition"] == "passed"
    assert cases["swift-testing/positive"] == "failed"
    assert cases["swift-testing/counted"] == "passed"


def test_compare_images_identical_and_different(tmp_path: Path):
    a = np.zeros((90, 60, 3), dtype=np.uint8)
    a[20:40, 10:50] = (255, 0, 0)
    Image.fromarray(a).save(tmp_path / "a.png")
    Image.fromarray(a).save(tmp_path / "b.png")
    same = compare_images(tmp_path / "a.png", tmp_path / "b.png", scale=1)
    assert same["ssim"] == pytest.approx(1.0) and same["pixel_diff_ratio"] == 0
    b = a.copy()
    b[50:80, 10:50] = (0, 0, 255)
    Image.fromarray(b).save(tmp_path / "c.png")
    diff = compare_images(tmp_path / "a.png", tmp_path / "c.png", tmp_path / "d.png", scale=1)
    assert diff["ssim"] < 0.95 and diff["pixel_diff_ratio"] > 0.1 and (tmp_path / "d.png").exists()
    # a 2x candidate against a 3x-sized reference is resampled and flagged
    Image.fromarray(a).resize((40, 60)).save(tmp_path / "small.png")
    assert compare_images(tmp_path / "a.png", tmp_path / "small.png", scale=1)["size_match"] is False


def test_no_parity_score_without_reference():
    res = {"reference": None, "apps": {"x": {"build": {"candidate_ok": True}, "probe_count": 10,
                                              "screens": {"rows": {}, "total": 3, "compared": 0}, "tests": None, "perf": {}}}}
    s = scores(res)
    for k in ("compilation", "runtime", "framework", "rendering", "performance"):
        assert s[k]["value"] is None and s[k]["status"] == "untested"
