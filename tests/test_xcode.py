"""xcode backend helpers that need no Mac: what the fluidity benchmark's taps report."""

from __future__ import annotations

import json

from orchard.backends.xcode import XcodeBackend


def _backend(tmp_path, printed: dict) -> XcodeBackend:
    b = XcodeBackend.__new__(XcodeBackend)   # __init__ refuses to run off macOS
    b.derived = tmp_path
    b._udid = {}
    tool = tmp_path / "orchard-click"         # stands for the compiled click tool
    tool.write_text("#!/bin/sh\ncat <<'EOF'\n" + json.dumps(printed) + "\nEOF\n")
    tool.chmod(0o755)
    return b


def test_tap_reports_a_click_that_could_not_be_posted(tmp_path):
    b = _backend(tmp_path, {"ok": False, "post_event_access": False, "ax_trusted": False,
                            "error": "no Simulator window on screen"})
    r = b.tap(201, 437)
    assert r["ok"] is False and r["post_event_access"] is False and "Simulator window" in r["error"]


def test_tap_returns_the_posting_time(tmp_path):
    b = _backend(tmp_path, {"ok": True, "post_event_access": True, "posted": 1765058400.25, "point": [640, 400]})
    assert b.tap(201, 437)["posted"] == 1765058400.25


def test_click_tool_output_that_is_not_json(tmp_path):
    b = _backend(tmp_path, {})
    (tmp_path / "orchard-click").write_text("#!/bin/sh\necho 'dyld: missing symbol' >&2; exit 1\n")
    r = b.tap(0, 0)
    assert r["ok"] is False and "dyld" in r["error"]
