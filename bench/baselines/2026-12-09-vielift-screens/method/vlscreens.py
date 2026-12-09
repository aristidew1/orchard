#!/usr/bin/env python3
"""vlscreens.py OUT.json [ROUNDS]: VieLift's main screens on an x86sim phone (orchard-fl-27, OSV=26: orchard-fl-26),
each scenario's frames as the display published them (the phone's frame ring, read with orchard's RingSampler and
display_metrics), ROUNDS times (default 3).

The phone is booted, VieLift installed, past its onboarding (offline, a program accepted) and a workout started
(the script resumes it from Home). Elements are found in x86sim's snapshot by their labels and tapped by @ref; a
scenario whose element is missing is recorded as skipped. Two kinds of measurement:

- a scroll: a constant-speed drag (500 pt in 1.5 s up, 450 pt back down), every new frame while the finger moves
  (orchard's RingSampler: simfb publishes a frame only when the screen changes), against the same drag in Apple's
  Settings app (vlref.py);
- a transition (tab switch, push, sheet): the frames that change over BIG pixel rows (framelog.py), from the first
  one after the action until a gap of over 300 ms; the tap -> first frame latency, its frames, the longest freeze;
- a continuous screen (rest timer, a looping video): every new frame in a fixed window from 0.5 s after the action.
"""
# Published copy: the private app's accessibility labels are replaced with <...> placeholders (the tabs and
# the Stats views keep their generic names); the measurement code is the code that ran.
import importlib.util
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "x86sim_ring", "/mnt/c/Users/arist/Dev/dev_ios/orchard/orchard/backends/x86sim_ring.py")
ring = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ring)

OSV = os.environ.get("OSV", "27")
X = {"27": "/root/x86sim/x27", "26": "/root/x86sim/ios26/x26"}[OSV]
P = f"orchard-fl-{OSV}"
RING = Path(f"/dev/shm/x86sim-a64-{P}-simfb.ring")
W, H = 1206, 2622   # device pixels


def x(*a, timeout=120):
    r = subprocess.run([X, "--phone", P, *a], capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout + r.stderr


def snap():
    return x("snapshot")[1]


def ref(pattern):
    """The @ref of the first snapshot line matching the regex, or None."""
    for line in snap().splitlines():
        if re.search(pattern, line):
            m = re.match(r"\s*(@e\d+)", line)
            if m:
                return m.group(1)
    return None


def tap_ref(r):
    rc, out = x("tap", r, "--after", "none")
    if rc != 0:
        raise RuntimeError(out[-200:])


def need(pattern):
    r = ref(pattern)
    if r is None:
        raise LookupError(pattern)
    return r


def swipe(y1, y2, ms=150, xx=W // 2):
    x("swipe", str(xx), str(y1), str(xx), str(y2), str(ms))


FL = "/root/work/vlscreens/framelog.py"
TMP = "/root/work/vlscreens/_frames.json"
BIG = int(os.environ.get("BIG", "1000"))   # rows changed (of 2622): a push, sheet or tab switch changes most; a tapped cell ~150, a breathing dot a few dozen


def pacing(fr):
    """Frames per second over the first..last frame, intervals (p95, max) and hitches (> 2 refresh periods)."""
    out = {"frames": len(fr)}
    if len(fr) >= 2:
        iv = sorted((b["t"] - a["t"]) * 1000 for a, b in zip(fr, fr[1:]))
        span = fr[-1]["t"] - fr[0]["t"]
        out.update({"seconds": round(span, 3), "fps": round((len(fr) - 1) / span, 1) if span > 0 else None,
                    "interval_ms_p95": round(iv[min(len(iv) - 1, int(len(iv) * 0.95))], 1),
                    "interval_ms_max": round(iv[-1], 1), "hitches": sum(1 for v in iv if v > 2000 / 60)})
    return out


def record(act, window):
    p = subprocess.Popen(["python3", FL, str(RING), str(window + 0.3), TMP])
    time.sleep(0.3)
    t0 = time.time()
    act()
    t1 = time.time()
    p.wait()
    d = json.load(open(TMP))
    return t0, t1, d


ANIM = 0.35   # s: the first part of a transition's animation (UIKit's push and pop last about this long)


def measure(name, act, settle=1.8):
    """A transition: the tap -> first frame that changes over BIG rows (latency), then the BIG frames in the next
    ANIM s (the animation's frames on screen: 21 at 60 Hz) and the longest interval between them."""
    t0, t1, d = record(act, settle)
    fr = [f for f in d["frames"] if f["t"] >= t0]
    big = [f for f in fr if f["rows"] >= BIG]
    m = {"name": name, "kind": "transition", "cmd_s": round(t1 - t0, 3), "missed": d["missed"], "frames": len(big)}
    if big:
        f0 = big[0]["t"]
        anim = [f for f in big if f["t"] <= f0 + ANIM]
        iv = [(b_["t"] - a_["t"]) * 1000 for a_, b_ in zip(anim, anim[1:])]
        m.update({"latency_ms": round((f0 - t0) * 1000), "anim_frames": len(anim),
                  "anim_fps": round(len(anim) / ANIM, 1), "anim_max_ms": round(max(iv), 1) if iv else None,
                  "big_frames_total": len(big)})
    return m


def measure_cont(name, act, hold=4.0):
    """A continuous screen: every new frame over a fixed window from 0.5 s after the action."""
    smp = ring.RingSampler(RING).start()
    time.sleep(0.25)
    act()
    t1 = time.time()
    time.sleep(hold + 0.6)
    frames = smp.stop()
    m = {"name": name, "kind": "continuous", "window_s": hold}
    m.update(ring.display_metrics(frames, t1 + 0.5, t1 + 0.5 + hold))
    return m


def measure_drag(name, y1, y2, ms=1500):
    """A constant-speed drag: every new frame while the finger moves (from 0.25 s after it starts to 0.1 s before
    the command returns, i.e. before the finger lifts)."""
    smp = ring.RingSampler(RING).start()
    time.sleep(0.3)
    t0 = time.time()
    x("swipe", str(W // 2), str(y1), str(W // 2), str(y2), str(ms))
    t1 = time.time()
    time.sleep(0.4)
    frames = smp.stop()
    m = {"name": name, "kind": "scroll", "cmd_s": round(t1 - t0, 3)}
    m.update(ring.display_metrics(frames, t0 + 0.25, t1 - 0.1))
    return m


def scroll_pair(prefix, results, rnd):
    run(f"{prefix} drag up", results, rnd, lambda: measure_drag(f"{prefix} drag up", 2200, 700))
    time.sleep(2.5)   # the release's fling and the scroll indicator's fade: a tap on a moving list only stops it
    run(f"{prefix} drag down", results, rnd, lambda: measure_drag(f"{prefix} drag down", 800, 2150))
    time.sleep(2.5)


KEYS = {"transition": ("latency_ms", "anim_frames", "anim_fps", "anim_max_ms", "big_frames_total"),
        "scroll": ("frames", "fps", "interval_ms_p95", "interval_ms_max", "hitches"),
        "continuous": ("frames", "fps", "interval_ms_p95", "interval_ms_max", "hitches")}


def run(name, results, rnd, fn):
    try:
        m = fn()
        m["round"] = rnd
        results.append(m)
        print(f"  {name:28s} " + " ".join(f"{k}={m.get(k)}" for k in KEYS[m["kind"]]), flush=True)
    except Exception as e:  # noqa: BLE001
        results.append({"name": name, "round": rnd, "skipped": str(e)[:200]})
        print(f"  {name:28s} skipped: {str(e)[:120]}", flush=True)


def to_top():
    """A tap on the status bar: the list scrolls to the top (no overscroll, so Home's pull-down gesture does not
    trigger), and the floating tab bar, minimized on scroll down, comes back."""
    x("tap", str(W // 2), "30")
    time.sleep(1.5)


def go_tab(label):
    r = ref(rf'button "{label}"')
    if r is None:
        to_top()
        r = need(rf'button "{label}"')
    tap_ref(r)
    time.sleep(1.2)


def reset():
    """Back to the tab bar: skip a rest, close an open workout."""
    for _ in range(4):
        s_ = snap()
        if "front com.apple.springboard" in s_:
            # an app sheet is up (x86sim's snapshot then sees only SpringBoard): swipe it down
            swipe(900, 2400, 250)
            time.sleep(1.5)
            continue
        m = re.search(r'(@e\d+) button "<skip the rest>"', s_) or re.search(r'(@e\d+) button "Back" id=chevron\.down', s_)
        if not m:
            return
        tap_ref(m.group(1))
        time.sleep(1.5)


def round_(rnd, results):
    reset()
    # Home and its tabs
    go_tab("Home")   # no swipe back to the top: pulling Home down from the top opens the app's assistant
    time.sleep(0.5)
    for t in ("Stats", "Programs", "Nutrition", "Home"):
        r = need(rf'button "{t}"')
        run(f"tab {t}", results, rnd, lambda r=r: measure(f"tab {t}", lambda: tap_ref(r)))
        time.sleep(0.8)
    scroll_pair("home", results, rnd)
    to_top()
    time.sleep(0.5)
    # (no settings scenario: with a workout in progress, the floating banner covers Home's header and its gear;
    # x86sim's snapshot still lists the gear and a tap on its centre opens the workout)
    to_top()
    # Stats views
    go_tab("Stats")
    for v in ("Calendar", "Records", "Overview"):
        r = ref(rf'button "{v}"')
        if r:
            run(f"stats {v}", results, rnd, lambda r=r, v=v: measure(f"stats {v}", lambda: tap_ref(r)))
            time.sleep(0.6)
    # Programs: open a workout of the program, scroll, back
    go_tab("Programs")
    r = ref(r'button "<the active program's card>"')
    if r:
        # the program's editor: a full-screen cover, closed with its X (no accessibility label: tapped by position)
        run("program editor open", results, rnd, lambda: measure("program editor open", lambda: tap_ref(r)))
        scroll_pair("program editor", results, rnd)
        time.sleep(0.5)
        run("program editor close", results, rnd, lambda: measure("program editor close", lambda: x("tap", "112", "300")))
        time.sleep(1.0)
    # the workout: resume it from Home (its button can sit under the floating tab bar: scroll first)
    go_tab("Home")
    swipe(1700, 1000, 300)
    time.sleep(1.5)
    s_ = snap()
    cands = [ln for ln in s_.splitlines()
             if re.search(r'button "(<the start / resume buttons>)"', ln)]
    if cands:
        # by its position: the banner's label carries the elapsed time, so its @ref changes every second
        px, py = (int(v) * 3 for v in re.search(r"\((\d+),(\d+)\)\s*$", cands[0]).groups())
        run("workout open", results, rnd, lambda: measure("workout open", lambda: x("tap", str(px), str(py)), settle=2.0))
    else:
        results.append({"name": "workout open", "round": rnd, "skipped": "no start/resume button: "
                        + " | ".join(ln.strip()[:60] for ln in s_.splitlines() if "button" in ln)[:400]})
        return
    time.sleep(1.0)
    sk = ref(r'button "<skip the rest>"')
    if sk:
        tap_ref(sk)
        time.sleep(1.2)
    scroll_pair("workout", results, rnd)
    time.sleep(0.5)
    # log a set: the rest sheet opens and counts down
    lg = ref(r'button "<log set N>')
    if lg:
        run("log set (rest opens)", results, rnd, lambda: measure("log set (rest opens)", lambda: tap_ref(lg)))
        run("rest timer", results, rnd, lambda: measure_cont("rest timer", lambda: None, hold=4.0))
        # the rest is a sheet, which x86sim's snapshot does not see: "<skip the rest>" by its position (108,711 pt)
        run("rest skip", results, rnd, lambda: measure("rest skip", lambda: x("tap", "324", "2133")))
        time.sleep(1.0)
    # the technique sheet (a looping 360x360 30 fps exercise video)
    te = ref(r'button "<the exercise's technique button>')
    if te:
        run("technique open", results, rnd, lambda: measure("technique open", lambda: tap_ref(te)))
        run("technique video", results, rnd, lambda: measure_cont("technique video", lambda: None, hold=4.0))
        run("technique close (swipe down)", results, rnd,
            lambda: measure("technique close (swipe down)", lambda: swipe(700, 2300, 250)))
        time.sleep(1.0)
    # close the workout (chevron down) back to Home
    c = ref(r'button "Back" id=chevron\.down')
    if c:
        run("workout close", results, rnd, lambda: measure("workout close", lambda: tap_ref(c)))
    time.sleep(1.0)


def summary(results):
    """Per scenario: medians over rounds; the longest interval over all rounds."""
    rows = {}
    for m in results:
        if "skipped" not in m:
            rows.setdefault(m["name"], []).append(m)
    out = []
    for name, ms in rows.items():
        kind = ms[0]["kind"]

        def med(k):
            vals = [m[k] for m in ms if m.get(k) is not None]
            return round(statistics.median(vals), 1) if vals else None

        def mx(k):
            vals = [m[k] for m in ms if m.get(k) is not None]
            return round(max(vals), 1) if vals else None
        row = {"name": name, "kind": kind, "n": len(ms)}
        if kind == "transition":
            row.update({"latency_ms": med("latency_ms"), "anim_frames": med("anim_frames"),
                        "anim_fps": med("anim_fps"), "anim_max_ms": mx("anim_max_ms")})
        else:
            row.update({"fps": med("fps"), "p95_ms": med("interval_ms_p95"), "max_ms": mx("interval_ms_max"),
                        "hitches_per_round": med("hitches")})
        out.append(row)
    return out


def main():
    out = sys.argv[1]
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    results = []
    if os.environ.get("VIELIFT_BID"):   # bring VieLift to the front (its state is kept: no terminate)
        x("launch", os.environ["VIELIFT_BID"])
        time.sleep(4)
    for rnd in range(1, rounds + 1):
        print(f"== round {rnd} {time.strftime('%H:%M:%S')} load {open('/proc/loadavg').read().split()[0]}", flush=True)
        round_(rnd, results)
    summ = summary(results)
    print("== summary (medians over rounds; max and hitches over all rounds)")
    for s in summ:
        print("  " + " ".join(f"{k}={v}" for k, v in s.items()))
    json.dump({"phone": P, "results": results, "summary": summ}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
