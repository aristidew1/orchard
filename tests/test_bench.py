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


def _perf_res(cal_ref, cal_cand):
    run = lambda cal: {"calibration": {"ok": True, "seconds": cal}} if cal else {}
    return {"reference": "ref", "reference_run": run(cal_ref), "candidate_run": run(cal_cand),
            "apps": {"x": {"build": {"reference_ok": True, "candidate_ok": True, "reference_seconds": 10.0,
                                     "candidate_seconds": 10.0},
                           "screens": None, "tests": None, "perf": {}}}}


def test_performance_needs_both_calibrations():
    assert scores(_perf_res(None, 2.0))["performance"]["status"] == "untested"


def test_performance_normalised_by_host_speed():
    # Same build time on a host that is twice as fast: half the speed of the reference once normalised.
    s = scores(_perf_res(4.0, 2.0))["performance"]
    assert s["status"] == "measured" and s["host_factor"] == 2.0 and s["value"] == 50.0
    # Same time on equally fast hosts: parity.
    assert scores(_perf_res(3.0, 3.0))["performance"]["value"] == 100.0


def test_corpus_git_apps_need_full_commit(tmp_path: Path):
    from orchard.bench.corpus import load
    (tmp_path / "corpus.d").mkdir()
    (tmp_path / "corpus.toml").write_text('[defaults]\n[[app]]\nid = "a"\ngit = "https://example.invalid/a"\n'
                                          'commit = "abc"\nproject = "A.xcodeproj"\nscheme = "A"\nkind = "build"\n')
    with pytest.raises(SystemExit):
        load(tmp_path / "corpus.toml")
    full = "0123456789abcdef0123456789abcdef01234567"
    (tmp_path / "corpus.toml").write_text(f'[defaults]\n[[app]]\nid = "a"\ngit = "https://example.invalid/a"\n'
                                          f'commit = "{full}"\nproject = "A.xcodeproj"\nscheme = "A"\nkind = "launch"\n')
    app = load(tmp_path / "corpus.toml").apps[0]
    assert app.commit == full and app.kind == "launch" and str(app.path) in ("", ".")


def test_realworld_manifest_is_pinned_and_licensed():
    from orchard.bench.corpus import load
    rw = [a for a in load().apps if a.git]
    assert rw, "the real-world manifest should load"
    for a in rw:
        assert len(a.commit) == 40 and a.license, a.id


def test_swift_version_parses_apple_and_swift_org_lines():
    from orchard.bench.compare import _swift_version
    assert _swift_version("Apple Swift version 6.3.3 (swiftlang-6.3.3.1.3 clang-2100.1.1.101)") == "6.3.3"
    assert _swift_version("Swift version 6.3.3 (swift-6.3.3-RELEASE)") == "6.3.3"
    assert _swift_version(None) is None


def test_stability_ignores_info_keys(tmp_path):
    import json
    from orchard.bench.compare import compare_runs
    cand = tmp_path / "cand"
    (cand / "probekit").mkdir(parents=True)
    (cand / "probekit" / "probes.json").write_text(json.dumps(
        {"probes": {"a": 1, "info.metal.mtkview.drawCount": 9}, "stable": False,
         "unstable_keys": ["info.metal.mtkview.drawCount"], "runs": 2}))
    (cand / "run.json").write_text("{}")
    res = compare_runs(cand, None, out=tmp_path / "cmp.json")
    assert res["apps"]["probekit"]["stability"]["probes_stable"] is True
    (cand / "probekit" / "probes.json").write_text(json.dumps(
        {"probes": {"a": 1}, "stable": False, "unstable_keys": ["a"], "runs": 2}))
    res = compare_runs(cand, None, out=tmp_path / "cmp.json")
    assert res["apps"]["probekit"]["stability"]["probes_stable"] is False


def test_monitor_stop_event_ends_the_run_without_a_timeout():
    import threading, time
    from orchard.procmon import monitor
    ev = threading.Event()
    t = time.monotonic()
    # stopped from another thread as soon as the first line arrives (a fixed delay is too short on a loaded host)
    m = monitor(["sh", "-c", "echo hi; sleep 30"], timeout=60, stop_event=ev, on_line=lambda line: ev.set())
    assert time.monotonic() - t < 10
    assert not m.timed_out and m.lines and m.lines[0][1] == "hi"


def test_retry_io_retries_enomem_only():
    import errno
    from orchard.util import retry_io
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise OSError(errno.ENOMEM, "Cannot allocate memory")
        return "ok"
    assert retry_io(flaky) == "ok" and len(calls) == 3

    def missing():
        raise FileNotFoundError(errno.ENOENT, "nope")
    import pytest
    with pytest.raises(FileNotFoundError):
        retry_io(missing)
