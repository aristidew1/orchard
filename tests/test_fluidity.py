"""The fluidity benchmark's harness logic (no simulator needed): parsing the app's lines, frame and input metrics,
x86sim's display counter, the runner's tap loop, the comparison, and that the six scores leave the fluidity app out."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from orchard.backends import DeviceSpec, LaunchOutcome
from orchard.bench import fluidity
from orchard.bench.compare import scores


def _frames(n_ok: int, slow: list[int], nominal_us: int = 16667) -> dict:
    return {"scenario": "animation", "frame_us": [nominal_us] * n_ok + slow, "nominal_frame_us": nominal_us,
            "main_busy_s": 1.0, "main_wall_s": 5.0, "max_fps": 60}


def test_parse_lines_reads_tags_after_a_console_prefix():
    lines = ["2026-12-06 23:00:00.1 Fluidity[12:34] ORCHARD-EVENT appear input",
             'ORCHARD-FLUIDITY-READY {"pad_pt":[0,0,402,874],"taps":10,"scenario":"input"}',
             'x ORCHARD-FLUIDITY-TAP {"i":1,"touch_wall":100.5}',
             "ORCHARD-FLUIDITY-TAP {broken",
             'ORCHARD-FLUIDITY {"scenario":"input","taps":[]}',
             "ORCHARD-FLUIDITY-DONE"]
    p = fluidity.parse_lines(lines)
    assert p["ready"]["pad_pt"] == [0, 0, 402, 874]
    assert p["taps"] == [{"i": 1, "touch_wall": 100.5}]
    assert p["result"]["scenario"] == "input" and p["done"] and p["bad_lines"] == 1


def test_percentile_interpolates_like_numpy():
    xs = [1.0, 2.0, 3.0, 4.0]
    assert fluidity.percentile(xs, 50) == 2.5
    assert fluidity.percentile(xs, 0) == 1.0 and fluidity.percentile(xs, 100) == 4.0
    assert fluidity.percentile([], 50) is None


def test_frame_metrics_counts_hitches_against_twice_the_display_frame():
    m = fluidity.frame_metrics(_frames(297, [50000, 33000, 34000]))
    assert m["frames"] == 300
    assert m["hitches"] == 2            # 50 ms and 34 ms are over 2 x 16.667 ms; 33 ms is not
    assert m["longest_ms"] == 50.0
    assert m["dropped_frames"] == 2 + 1 + 1
    assert m["frame_ms_p50"] == pytest.approx(16.67, abs=0.01)
    total_s = (297 * 16667 + 50000 + 33000 + 34000) / 1e6
    assert m["fps"] == pytest.approx(300 / total_s, abs=0.01)
    assert m["hitch_ms_per_s"] == pytest.approx((33.333 + 16.333 + 17.333) / total_s, abs=0.05)
    assert m["main_busy_ms_per_frame"] == pytest.approx(1000 / 301, abs=0.01)
    assert m["main_busy_fraction"] == 0.2


def test_frame_metrics_without_frames():
    assert fluidity.frame_metrics({}) == {"frames": 0}


def test_match_taps_pairs_each_touch_with_the_tap_before_it():
    harness = [{"start": 100.0, "seconds": 0.3}, {"start": 101.0, "seconds": 0.25}]
    app = [{"i": 1, "touch_wall": 100.05, "frame_wall": 100.09, "touch_to_frame_ms": 40.0},
           {"i": 2, "touch_wall": 101.2, "frame_wall": 101.25, "touch_to_frame_ms": 50.0}]
    rows = fluidity.match_taps(app, harness)
    assert rows[0]["tap_to_touch_ms"] == pytest.approx(50) and rows[0]["tap_to_frame_ms"] == pytest.approx(90)
    assert rows[1]["tap_to_touch_ms"] == pytest.approx(200) and rows[1]["tap_command_ms"] == pytest.approx(250)
    # a touch before any tap (a stray touch) has no harness time
    assert "tap_to_touch_ms" not in fluidity.match_taps([{"i": 1, "touch_wall": 99.0}], harness)[0]


def test_input_metrics_sets_the_first_touch_apart():
    taps = [{"i": 1, "touch_to_frame_ms": 400.0}] + [{"i": i, "touch_to_frame_ms": float(30 + i)} for i in range(2, 7)]
    m = fluidity.input_metrics(taps, sent=6)
    assert m["touch_to_frame_ms_p50"] == 34.0 and m["touch_to_frame_ms_max"] == 36.0
    assert m["touch_to_frame_ms_first"] == 400.0 and m["touches"] == 6 and m["sent"] == 6


X86SIM_FPS = """ [ring]: 287 frames seen (287 published) in 5.0 s; peak 1 s window 60 fps; gaps ms p50 16.7 p90 18.2 max 48.5
    simfb: 290 submits (58.0/s), 0 superseded, 0 watchdog, 290 copied; GPU wait avg 3.1 ms (max ever 1475.2); copy avg 0.4 ms
"""


def test_parse_x86sim_fps():
    d = fluidity.parse_x86sim_fps(X86SIM_FPS)
    assert d["frames"] == 287 and d["fps"] == 57.4 and d["peak_fps"] == 60
    assert d["gap_ms_max"] == 48.5 and d["gpu_submits_per_s"] == 58.0 and d["gpu_wait_ms_avg"] == 3.1
    assert d["gpu_superseded"] == 0 and d["gpu_copied"] == 290
    assert fluidity.parse_x86sim_fps("x86sim: no such phone") is None


def _run(scenario: str, fps_frames: list[int], display: float | None = None) -> dict:
    r = {"scenario": scenario, "done": True, "launch_to_appear_s": 1.5,
         "metrics": fluidity.frame_metrics(_frames(len(fps_frames), [], 0) | {"frame_us": fps_frames,
                                                                              "nominal_frame_us": 16667})}
    if display is not None:
        r["display"] = {"fps": display, "gap_ms_max": 50.0}
    return r


def test_summarize_takes_medians_and_compare_gives_ratios():
    cand = {"summary": fluidity.summarize([_run("animation", [33333] * 150, 20.0), _run("animation", [25000] * 200, 24.0),
                                           _run("animation", [33333] * 150, 22.0),
                                           {"scenario": "input", "done": True, "driver": {"method": "x86sim tap"},
                                            "taps": [{"i": 1, "touch_to_frame_ms": 500.0}, {"i": 2, "touch_to_frame_ms": 80.0}],
                                            "harness_taps": [{}, {}]}])}
    ref = {"summary": fluidity.summarize([_run("animation", [16667] * 300)] * 3 + [
        {"scenario": "input", "done": True, "driver": None, "taps": [], "harness_taps": [], "skipped": "no tap"}])}
    assert cand["summary"]["animation"]["fps"] == 30.0 and cand["summary"]["animation"]["display_fps"] == 22.0
    assert cand["summary"]["input"]["touch_to_frame_ms_p50"] == 80.0
    c = fluidity.compare(ref, cand)
    assert c["status"] == "measured"
    row = {(r["scenario"], r["metric"]): r for r in c["rows"]}
    assert row[("animation", "fps")]["ratio"] == pytest.approx(30.0 / 60.0, abs=0.01)
    assert row[("animation", "frame_ms_p50")]["ratio"] == pytest.approx(16.67 / 33.33, abs=0.01)
    assert row[("animation", "hitches")]["ratio"] == 1.0          # none on either side
    assert row[("input", "touch_to_frame_ms_p50")]["reference"] is None
    assert c["summary"]["animation"]["fps_ratio"] == pytest.approx(0.5, abs=0.01)
    assert c["summary"]["animation"]["display_fps_ratio"] == pytest.approx(22.0 / 60.0, abs=0.01)
    assert c["summary"]["input"]["touches"] == 2 and c["summary"]["input"]["reference_touches"] == 0
    assert c["summary"]["launch_to_appear_s"] == {"candidate": 1.5, "reference": 1.5}


def test_compare_without_reference_is_untested():
    cand = {"summary": fluidity.summarize([_run("scroll", [16667] * 300)])}
    c = fluidity.compare(None, cand)
    assert c["status"] == "untested" and all(r["ratio"] is None for r in c["rows"])


def test_six_scores_leave_the_fluidity_app_out():
    res = {"reference": "ref", "reference_run": {}, "candidate_run": {},
           "apps": {"fluidity": {"kind": "fluidity", "build": {"reference_ok": True, "candidate_ok": False},
                                 "screens": None, "tests": None, "perf": {}}}}
    assert scores(res)["compilation"]["value"] is None   # the failed fluidity build is not a compilation-parity point


class _FakeBackend:
    """Prints the app's lines as a launch would, taps by recording them."""
    name = "fake"

    def __init__(self, lines_for):
        self.lines_for = lines_for
        self.taps: list[tuple[float, float]] = []
        self.launch_args: list[list[str]] = []

    def launch(self, app, *, args=None, device=None, timeout=120, stop_when=None, on_line=None, **kw):
        self.launch_args.append(list(args))
        lines = self.lines_for(args[-1], self)
        for line in lines:
            if on_line:
                on_line(line)
        return LaunchOutcome(True, 0, 9.0, False, False, lines, {"EVENT appear x": 1.25}, 100.0, 2.0)


def _runner(tmp_path, backend, scenarios):
    from orchard.bench.corpus import CorpusApp
    from orchard.bench.runner import Runner
    r = Runner.__new__(Runner)
    r.backend = backend
    r.device = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    r.repeats = 2
    r.locale_args = ["-AppleLanguages", "(en)"]
    r.log = lambda *a: None
    app = CorpusApp(id="fluidity", path=tmp_path, project="Fluidity.xcodeproj", scheme="Fluidity", kind="fluidity",
                    scenarios=scenarios, repeats=3)
    return r, app


def test_runner_fluidity_frames_and_display(tmp_path):
    frame = json.dumps(_frames(299, [40000]))

    def lines(scenario, b):
        return ["ORCHARD-EVENT appear " + scenario, 'ORCHARD-FLUIDITY-MEASURE {"seconds":0.1}',
                f"ORCHARD-FLUIDITY {frame}", "ORCHARD-FLUIDITY-DONE"]

    b = _FakeBackend(lines)
    b.display_fps = lambda secs, device: {"fps": 41.0, "gap_ms_max": 90.0}
    r, app = _runner(tmp_path, b, ["animation"])
    r.run_fluidity(app, tmp_path / "Fluidity.app", tmp_path)
    data = json.loads((tmp_path / "fluidity.json").read_text())
    assert len(data["runs"]) == 3                       # the app's own repeats (3), not the run's (2)
    assert b.launch_args[0][-2:] == ["-OrchardFluidity", "animation"]
    assert "-OrchardNoAnimations" not in b.launch_args[0]
    s = data["summary"]["animation"]
    assert s["hitches"] == 1 and s["display_fps"] == 41.0 and s["launch_to_appear_s"] == 1.25


def test_runner_repeats_given_on_the_command_line_win(tmp_path):
    frame = json.dumps(_frames(300, []))
    b = _FakeBackend(lambda s, b: [f"ORCHARD-FLUIDITY {frame}", "ORCHARD-FLUIDITY-DONE"])
    r, app = _runner(tmp_path, b, ["scroll"])
    r.repeats_given = True                              # ios bench run --repeats 2
    r.run_fluidity(app, tmp_path / "Fluidity.app", tmp_path)
    assert len(b.launch_args) == 2


def test_runner_skips_input_without_a_tap_driver(tmp_path):
    b = _FakeBackend(lambda s, b: [])
    r, app = _runner(tmp_path, b, ["input"])
    r.run_fluidity(app, tmp_path / "Fluidity.app", tmp_path)
    data = json.loads((tmp_path / "fluidity.json").read_text())
    assert b.launch_args == [] and data["runs"][0]["skipped"]
    assert data["summary"]["input"]["touches"] == 0


def test_runner_taps_the_pad_until_the_app_is_done(tmp_path):
    import time

    def lines(scenario, b):
        # the harness taps on its own thread once READY is seen; the app "receives" two of them
        out = ['ORCHARD-FLUIDITY-READY {"pad_pt":[0,0,402,874],"taps":2}']
        while len(b.taps) < 2:
            time.sleep(0.01)
        now = time.time()
        for i in (1, 2):
            out.append(f'ORCHARD-FLUIDITY-TAP {{"i":{i},"touch_wall":{now},"frame_wall":{now + 0.05},'
                       f'"touch_to_frame_ms":50.0,"event_to_touch_ms":1.0,"touch_to_commit_ms":2.0}}')
        out.append(f'ORCHARD-FLUIDITY {{"scenario":"input","taps":[],"expected":2,"touches":2}}')
        out.append("ORCHARD-FLUIDITY-DONE")
        return out

    b = _FakeBackend(lines)
    b.tap = lambda x, y, device: (b.taps.append((x, y)), {"ok": True})[1]
    b.prepare_input = lambda device: {"method": "fake"}
    r, app = _runner(tmp_path, b, ["input"])

    def launch(app_path, *, args=None, device=None, timeout=120, stop_when=None, on_line=None, **kw):
        out = []
        for line in ['ORCHARD-FLUIDITY-READY {"pad_pt":[0,0,402,874],"taps":2}']:
            on_line(line)
        rest = lines("input", b)[1:]
        return LaunchOutcome(True, 0, 3.0, False, False, rest, {}, None, None)

    b.launch = launch
    r.run_fluidity(app, tmp_path / "Fluidity.app", tmp_path)
    data = json.loads((tmp_path / "fluidity.json").read_text())
    run = data["runs"][0]
    assert b.taps[0] == (201.0, 437.0)                  # the pad's centre, in points
    assert 2 <= len(run["harness_taps"]) <= 5           # at most the app's count plus three
    assert run["driver"] == {"method": "fake"} and len(run["taps"]) == 2
    assert all(t["tap_to_touch_ms"] >= 0 for t in run["taps"])


# -- the display's side: x86sim's frame ring read by the harness (orchard/backends/x86sim_ring.py) -------------------

BLUE, ORANGE = (217, 89, 31, 255), (26, 115, 230, 255)


def test_pixel_times_follow_each_touch_to_its_colour():
    # the pad is blue, turns orange at touch 1, blue at touch 2; frames before a touch never count for it
    frames = [{"t": 10.00, "px": BLUE}, {"t": 10.10, "px": BLUE}, {"t": 10.13, "px": ORANGE},
              {"t": 10.50, "px": ORANGE}, {"t": 10.62, "px": (0, 0, 0, 255)}, {"t": 10.64, "px": BLUE}]
    app = [{"i": 1, "touch_wall": 10.05, "frame_wall": 10.07}, {"i": 2, "touch_wall": 10.55, "frame_wall": 10.58}]
    harness = [{"start": 10.0, "seconds": 0.05}, {"start": 10.5, "seconds": 0.05}]
    rows = fluidity.match_taps(app, harness, frames)
    assert rows[0]["touch_to_pixel_ms"] == pytest.approx(80) and rows[0]["frame_to_pixel_ms"] == pytest.approx(60)
    assert rows[0]["tap_to_pixel_ms"] == pytest.approx(130)
    assert rows[1]["touch_to_pixel_ms"] == pytest.approx(90) and rows[1]["tap_to_pixel_ms"] == pytest.approx(140)
    # without frames (another backend) nothing of the display is claimed
    assert "touch_to_pixel_ms" not in fluidity.match_taps(app, harness)[0]
    assert fluidity.pad_colour(None) is None and fluidity.pad_colour((120, 120, 120, 255)) is None


def test_display_metrics_counts_new_frames_only():
    from orchard.backends.x86sim_ring import display_metrics
    t, frames = 100.0, []
    for i in range(60):
        t += 0.050 if i == 30 else 1 / 60
        frames.append({"t": t, "age_ms": 8.0, "repeat": False})
    frames.insert(10, {"t": frames[9]["t"] + 0.001, "age_ms": 0.0, "repeat": True})   # a repeated present
    m = display_metrics(frames)
    assert m["frames"] == 60 and m["repeats"] == 1
    assert m["hitches"] == 1 and m["interval_ms_max"] == pytest.approx(50, abs=0.01)
    assert m["interval_ms_p50"] == pytest.approx(16.67, abs=0.01) and m["age_ms_p50"] == 8.0
    assert m["dropped_frames"] == 2
    assert display_metrics(frames[:1]) == {"frames": 1}


@pytest.mark.skipif(not hasattr(__import__("mmap"), "MAP_SHARED"), reason="POSIX mmap")
def test_ring_sampler_reads_a_simfb_ring(tmp_path):
    import struct
    import time

    from orchard.backends.x86sim_ring import HDR, RING_MAGIC, RingSampler, display_metrics
    w, h, stride, nslots = 8, 4, 32, 3
    slot_bytes = 4096
    path = tmp_path / "x86sim-a64-test-simfb.ring"
    with open(path, "wb") as f:
        f.write(b"\0" * (HDR + nslots * slot_bytes))
    with open(path, "r+b") as f:
        f.write(struct.pack("<IIIIIIII", RING_MAGIC, 3, nslots, slot_bytes, w, h, stride, 0))

    def publish(f, seq, slot, colour, same=False):
        if not same:
            f.seek(HDR + slot * slot_bytes + 2 * stride + 4 * 5)
            f.write(bytes(colour))
        f.seek(64 + 32 * slot)
        f.write(struct.pack("<QQIIII", seq, time.time_ns(), w, h, stride, 7000))
        f.seek(40)
        f.write(struct.pack("<I", slot))
        f.seek(32)
        f.write(struct.pack("<Q", seq))
        f.flush()

    s = RingSampler(path, pixel=(5, 2), poll_s=0.0002).start()
    time.sleep(0.05)
    with open(path, "r+b") as f:
        for seq in range(1, 7):
            publish(f, seq, seq % nslots, BLUE if seq % 2 else ORANGE)
            time.sleep(0.02)
        publish(f, 7, 6 % nslots, ORANGE, same=True)    # the latest frame again: a repeat
        time.sleep(0.05)
        want = struct.unpack("<Q", (f.seek(48), f.read(8))[1])[0]
    frames = s.stop()
    assert s.error is None
    assert [fr["seq"] for fr in frames] == list(range(1, 8))
    assert [fr["px"] for fr in frames[:2]] == [BLUE, ORANGE] and frames[0]["age_ms"] == 7.0
    assert frames[-1]["repeat"] and not any(fr["repeat"] for fr in frames[:-1])
    assert want > time.time_ns()                        # the reader keeps simfb publishing every frame
    assert display_metrics(frames)["frames"] == 6
