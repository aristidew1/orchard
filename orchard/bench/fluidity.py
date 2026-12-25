"""Fluidity: frame pacing and input latency of the `fluidity` corpus app (bench/corpus/Fluidity), on any backend.

The app measures itself with CADisplayLink and prints `ORCHARD-FLUIDITY {json}` lines: every frame's interval for the
frame scenarios (animation, core-animation, scroll), and per-touch timings for `input`. Everything is computed here
from those raw numbers, so both backends go through the same code:

- fps: frames per second over the measured window (intervals / their sum);
- frame time p50 / p95 / p99 (ms);
- hitches: frames longer than twice the display's frame duration (the link's target - timestamp), the longest one,
  frames dropped, and the hitch time ratio (ms of lateness per second, as Apple's hitch metric counts it);
- main-thread busy time per frame (the run loop awake, not waiting): the app's own work;
- input: event -> touch delivery, touch -> Core Animation commit, touch -> frame (the first display-link callback after
  the commit, read from the clock), and the harness's tap command -> touch delivery (wall clock: the host's on both
  backends). `touch_to_display_est_ms` (the link's target timestamp) is kept for information only: Apple's Simulator
  calls display links back about one frame after their timestamp and x86sim right after it, so that estimate does not
  compare across backends.

The x86sim backend also reports the frames the phone's display actually delivered during the window (`x86sim fps`),
which the in-app display link cannot see when the render server falls behind, and reads the phone's frame ring itself
(orchard/backends/x86sim_ring.py): the intervals between published frames (p95 / p99, hitches) and, for input, the
first published frame that shows each touch (the pad's colour flips at every touch): touch -> pixels on the display.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Iterable

TAG = "ORCHARD-FLUIDITY"
FRAME_SCENARIOS = ("animation", "core-animation", "scroll")


def parse_lines(lines: Iterable[str]) -> dict[str, Any]:
    """The app's fluidity output: the final result, per-tap records, and the READY / MEASURE markers."""
    out: dict[str, Any] = {"result": None, "taps": [], "ready": None, "measure": None, "done": False, "bad_lines": 0}
    for line in lines:
        if TAG not in line:
            continue
        tag, _, rest = line[line.index(TAG):].partition(" ")
        if tag == f"{TAG}-DONE":
            out["done"] = True
            continue
        try:
            obj = json.loads(rest)
        except ValueError:
            out["bad_lines"] += 1
            continue
        if tag == TAG:
            out["result"] = obj
        elif tag == f"{TAG}-TAP":
            out["taps"].append(obj)
        elif tag == f"{TAG}-READY":
            out["ready"] = obj
        elif tag == f"{TAG}-MEASURE":
            out["measure"] = obj
    return out


def percentile(xs: list[float], p: float) -> float | None:
    """Linear interpolation between closest ranks (numpy's default)."""
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def _r(x: float | None, nd: int = 2) -> float | None:
    return None if x is None else round(x, nd)


def frame_metrics(result: dict[str, Any]) -> dict[str, Any]:
    frames_ms = [us / 1000 for us in result.get("frame_us") or []]
    if not frames_ms:
        return {"frames": 0}
    nominal = (result.get("nominal_frame_us") or 0) / 1000 or percentile(frames_ms, 50)
    total = sum(frames_ms)
    hitches = [f for f in frames_ms if f > 2 * nominal]
    late = sum(max(0.0, f - nominal) for f in frames_ms)
    dropped = sum(max(0, round(f / nominal) - 1) for f in frames_ms)
    m: dict[str, Any] = {
        "frames": len(frames_ms),
        "window_s": _r(total / 1000, 3),
        "fps": _r(1000 * len(frames_ms) / total),
        "nominal_ms": _r(nominal, 3),
        "frame_ms_p50": _r(percentile(frames_ms, 50)),
        "frame_ms_p95": _r(percentile(frames_ms, 95)),
        "frame_ms_p99": _r(percentile(frames_ms, 99)),
        "hitches": len(hitches),
        "longest_ms": _r(max(frames_ms)),
        "dropped_frames": dropped,
        "hitch_ms_per_s": _r(late / (total / 1000)),
    }
    busy, wall = result.get("main_busy_s"), result.get("main_wall_s")
    if busy is not None and wall:
        m["main_busy_ms_per_frame"] = _r(1000 * busy / (len(frames_ms) + 1))
        m["main_busy_fraction"] = _r(busy / wall, 3)
    for k in ("max_fps", "callback_lag_p50_us", "cells_configured"):
        if k in result:
            m[k] = result[k]
    return m


def pad_colour(px: tuple[int, ...] | None) -> int | None:
    """The input pad's colour in a BGRA pixel: 0 blue (the app's palette[0]: 0.12, 0.35, 0.85), 1 orange (palette[1]:
    0.90, 0.45, 0.10), None for anything else (another view over the pad, a frame not read)."""
    if not px or len(px) < 3:
        return None
    b, _, r = px[0], px[1], px[2]
    if b > 150 and r < 90:
        return 0
    if r > 150 and b < 90:
        return 1
    return None


def pixel_time(app_tap: dict[str, Any], frames: list[dict[str, Any]]) -> float | None:
    """When the display first published touch i's colour (s since the epoch): the pad shows palette[i % 2] after the
    i-th touch, so the first published frame at or after the touch with that colour carries it."""
    tw, i = app_tap.get("touch_wall"), app_tap.get("i")
    if tw is None or i is None:
        return None
    want = int(i) % 2
    for f in frames:
        if f["t"] >= tw and pad_colour(f.get("px")) == want:
            return f["t"]
    return None


def match_taps(app_taps: list[dict[str, Any]], harness_taps: list[dict[str, Any]],
               frames: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Each app touch with the harness tap that caused it: the latest tap command started before the touch. With the
    display's published frames (`frames`, x86sim_ring.RingSampler), also when the touch reached the screen."""
    rows = []
    starts = sorted((t for t in harness_taps if t.get("start") is not None), key=lambda t: t["start"])
    for a in app_taps:
        row = {k: a.get(k) for k in ("i", "event_to_touch_ms", "touch_to_commit_ms", "touch_to_frame_ms",
                                     "touch_to_display_est_ms", "link_lag_ms") if k in a}
        tw = a.get("touch_wall")
        cause = None
        for h in starts:
            if tw is not None and h["start"] <= tw:
                cause = h
        pt = pixel_time(a, frames) if frames else None
        if pt is not None:
            row["touch_to_pixel_ms"] = (pt - tw) * 1000
            if a.get("frame_wall") is not None:
                # from the app's next display-link callback to the screen: the render server, the GPU and the display
                row["frame_to_pixel_ms"] = (pt - a["frame_wall"]) * 1000
        if cause is not None:
            row["tap_to_touch_ms"] = (tw - cause["start"]) * 1000
            row["tap_command_ms"] = cause.get("seconds", 0) * 1000
            if a.get("frame_wall") is not None:
                row["tap_to_frame_ms"] = (a["frame_wall"] - cause["start"]) * 1000
            if pt is not None:
                row["tap_to_pixel_ms"] = (pt - cause["start"]) * 1000
        rows.append(row)
    return rows


INPUT_KEYS = ("tap_to_touch_ms", "event_to_touch_ms", "touch_to_commit_ms", "touch_to_frame_ms", "tap_to_frame_ms",
              "touch_to_display_est_ms", "touch_to_pixel_ms", "frame_to_pixel_ms", "tap_to_pixel_ms")


def input_metrics(taps: list[dict[str, Any]], sent: int | None = None) -> dict[str, Any]:
    """Medians, p95 and max over the touches of all runs, the first touch of each run aside (it pays for the code's
    first use, which is much slower under a translator); that first touch is reported on its own."""
    firsts = [t for t in taps if t.get("i") == 1]
    rest = [t for t in taps if t.get("i") != 1] or firsts
    m: dict[str, Any] = {"touches": len(taps), "sent": sent}
    for k in INPUT_KEYS:
        xs = [t[k] for t in rest if t.get(k) is not None]
        if not xs:
            continue
        m[f"{k}_p50"] = _r(percentile(xs, 50))
        m[f"{k}_p95"] = _r(percentile(xs, 95))
        m[f"{k}_max"] = _r(max(xs))
        f = [t[k] for t in firsts if t.get(k) is not None]
        if f:
            m[f"{k}_first"] = _r(percentile(f, 50))
    return m


_RING = re.compile(r"(\d+) frames seen \((\d+) published\) in ([\d.]+) s; peak 1 s window (\d+) fps;"
                   r" gaps ms p50 ([\d.]+) p90 ([\d.]+) max ([\d.]+)")
_SIMFB = re.compile(r"simfb: (\d+) submits \(([\d.]+)/s\), (\d+) superseded, (\d+) watchdog, (\d+) copied; "
                    r"GPU wait avg ([\d.]+) ms")


def parse_x86sim_fps(text: str) -> dict[str, Any] | None:
    """`x86sim fps N`: the frames the phone's display delivered (its frame ring) and the GPU path's submissions."""
    m = _RING.search(text or "")
    if not m:
        return None
    seen, secs = int(m.group(1)), float(m.group(3))
    out: dict[str, Any] = {"frames": seen, "seconds": secs, "fps": _r(seen / secs) if secs else None,
                           "peak_fps": int(m.group(4)), "gap_ms_p50": float(m.group(5)), "gap_ms_p90": float(m.group(6)),
                           "gap_ms_max": float(m.group(7))}
    s = _SIMFB.search(text)
    if s:
        # the render server's frames handed to the GPU path, those replaced by a newer one before they were shown,
        # and the average wait for the GPU (lavapipe or a real GPU) per frame
        out["gpu_submits_per_s"] = float(s.group(2))
        out["gpu_superseded"] = int(s.group(3))
        out["gpu_copied"] = int(s.group(5))
        out["gpu_wait_ms_avg"] = float(s.group(6))
    return out


def _median(xs: list[float]) -> float | None:
    return _r(percentile(xs, 50)) if xs else None


def summarize(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Per scenario: the median of each metric over its runs (frame scenarios), or the pooled touches (input)."""
    by: dict[str, list[dict[str, Any]]] = {}
    for r in runs:
        by.setdefault(r["scenario"], []).append(r)
    out: dict[str, Any] = {}
    for scenario, rs in by.items():
        if scenario == "input":
            taps = [t for r in rs for t in r.get("taps") or []]
            m = input_metrics(taps, sum(len(r.get("harness_taps") or []) for r in rs))
            m["driver"] = next((r.get("driver") for r in rs if r.get("driver")), None)
        else:
            ms = [r["metrics"] for r in rs if (r.get("metrics") or {}).get("frames")]
            keys = sorted({k for x in ms for k, v in x.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
            m = {k: _median([x[k] for x in ms if k in x]) for k in keys}
            disp = [r["display"] for r in rs if r.get("display")]
            if disp:
                m["display_fps"] = _median([d["fps"] for d in disp if d.get("fps") is not None])
                m["display_gap_ms_max"] = _median([d["gap_ms_max"] for d in disp if d.get("gap_ms_max") is not None])
                m["display_submits_per_s"] = _median([d["gpu_submits_per_s"] for d in disp if "gpu_submits_per_s" in d])
                m["display_gpu_wait_ms"] = _median([d["gpu_wait_ms_avg"] for d in disp if "gpu_wait_ms_avg" in d])
                # the frame ring read by the harness (x86sim_ring.display_metrics): pacing as published
                rings = [d["ring"] for d in disp if (d.get("ring") or {}).get("frames", 0) >= 2]
                for k in ("fps", "interval_ms_p50", "interval_ms_p95", "interval_ms_p99", "interval_ms_max", "hitches",
                          "dropped_frames", "age_ms_p50", "age_ms_p95"):
                    vals = [x[k] for x in rings if x.get(k) is not None]
                    if vals:
                        m[f"display_{k}" if k != "fps" else "display_ring_fps"] = _median(vals)
        m["runs"] = len(rs)
        m["completed"] = sum(1 for r in rs if r.get("done"))
        appear = [r["launch_to_appear_s"] for r in rs if r.get("launch_to_appear_s") is not None]
        m["launch_to_appear_s"] = _median(appear)
        out[scenario] = m
    return out


# Metrics the comparison shows, per scenario kind, and whether higher is better.
FRAME_ROWS = [("fps", True), ("frame_ms_p50", False), ("frame_ms_p95", False), ("frame_ms_p99", False),
              ("hitches", False), ("longest_ms", False), ("dropped_frames", False), ("hitch_ms_per_s", False),
              ("main_busy_ms_per_frame", False), ("display_fps", True), ("display_interval_ms_p95", False),
              ("display_interval_ms_p99", False), ("display_hitches", False)]
INPUT_ROWS = [(f"{k}_p50", False) for k in INPUT_KEYS] + [("touch_to_frame_ms_p95", False),
                                                            ("touch_to_frame_ms_first", False),
                                                            ("touch_to_pixel_ms_p95", False)]


def compare(reference: dict[str, Any] | None, candidate: dict[str, Any]) -> dict[str, Any]:
    """Candidate against reference, metric by metric. `ratio` is candidate / reference for "higher is better"
    metrics and reference / candidate otherwise, so 1.0 means as smooth as Apple's Simulator and lower is worse."""
    ref_s = (reference or {}).get("summary") or {}
    cand_s = candidate.get("summary") or {}
    rows = []
    for scenario in sorted(set(cand_s) | set(ref_s), key=lambda s: (s == "input", s)):
        c, r = cand_s.get(scenario, {}), ref_s.get(scenario, {})
        spec = INPUT_ROWS if scenario == "input" else FRAME_ROWS
        for key, higher in spec + [("launch_to_appear_s", False)]:
            cv, rv = c.get(key), r.get(key)
            if cv is None and rv is None:
                continue
            ratio = None
            if cv is not None and rv is not None:
                if higher and rv:
                    ratio = round(cv / rv, 3)
                elif not higher and cv:
                    ratio = round(rv / cv, 3)
                elif not higher and not cv and not rv:
                    ratio = 1.0
            rows.append({"scenario": scenario, "metric": key, "candidate": cv, "reference": rv, "ratio": ratio})
    summary: dict[str, Any] = {}
    for scenario in FRAME_SCENARIOS:
        c, r = cand_s.get(scenario), ref_s.get(scenario)
        if not c:
            continue
        rf = (r or {}).get("fps")
        summary[scenario] = {"fps": c.get("fps"), "reference_fps": rf,
                             "fps_ratio": round(c["fps"] / rf, 3) if rf and c.get("fps") else None,
                             "hitches": c.get("hitches"), "reference_hitches": (r or {}).get("hitches"),
                             # what the candidate's display showed, against the frames the reference app drew (Apple's
                             # Simulator has no delivered-frame counter; its render server is not the bottleneck)
                             "display_fps": c.get("display_fps"),
                             "display_fps_ratio": round(c["display_fps"] / rf, 3) if rf and c.get("display_fps") else None}
    if "input" in cand_s:
        c, r = cand_s["input"], ref_s.get("input") or {}
        summary["input"] = {"touch_to_frame_ms": c.get("touch_to_frame_ms_p50"),
                            "reference_touch_to_frame_ms": r.get("touch_to_frame_ms_p50"),
                            "tap_to_touch_ms": c.get("tap_to_touch_ms_p50"),
                            "touch_to_pixel_ms": c.get("touch_to_pixel_ms_p50"),
                            "touch_to_pixel_ms_p95": c.get("touch_to_pixel_ms_p95"),
                            "reference_tap_to_touch_ms": r.get("tap_to_touch_ms_p50"),
                            "driver": c.get("driver"), "reference_driver": r.get("driver"),
                            "touches": c.get("touches"), "reference_touches": r.get("touches")}
    launch_c = [v.get("launch_to_appear_s") for v in cand_s.values() if v.get("launch_to_appear_s") is not None]
    launch_r = [v.get("launch_to_appear_s") for v in ref_s.values() if v.get("launch_to_appear_s") is not None]
    summary["launch_to_appear_s"] = {"candidate": _median(launch_c), "reference": _median(launch_r)}
    status = "measured" if ref_s else "untested"
    return {"status": status, "rows": rows, "summary": summary,
            "candidate_host": candidate.get("host"), "reference_host": (reference or {}).get("host")}
