"""inputab.py X PHONE DEVNAME ROUNDS TAPS OUT.json [ARM ...]: touch -> pixel A/B on one booted phone, arms alternating
round by round under the same host load. Each round launches the installed Fluidity app's input scenario (no
reinstall), taps its pad TAPS times with `x86sim tap` (0.8 s apart, as the benchmark), reads the frame ring meanwhile
(orchard/backends/x86sim_ring.py) and matches each touch to the first published frame showing it
(orchard/bench/fluidity.py). An arm is "name:nice": before each of its rounds, prio.sh renices the phone's display-path
processes (and, once launched, the app) to that nice value; "name:" leaves them as they are."""
import json
import subprocess
import sys
import threading
import time

sys.path.insert(0, "/mnt/c/Users/arist/Dev/dev_ios/orchard")
from orchard.backends.x86sim_ring import RingSampler, ring_path  # noqa: E402
from orchard.bench import fluidity  # noqa: E402

X, PHONE, DEV, ROUNDS, TAPS, OUT = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
ARMS = [a.split(":") for a in (sys.argv[7:] or ["base:"])]
BID = "dev.orchard.bench.Fluidity"
PRIO = "/root/work/flnight/prio.sh"


def prio(n, app=False):
    if n == "":
        return
    args = [PRIO, DEV, n, "metalhostd"] + (["Fluidity.app/Fluidity"] if app else [])
    subprocess.run(args, capture_output=True)


def one_round(nice):
    prio(nice)
    lines, ready = [], threading.Event()
    p = subprocess.Popen([X, "--phone", PHONE, "launch", "--console", "--terminate-running-process", BID,
                          "-OrchardFluidity", "input", "-OrchardFluidityTaps", str(TAPS)],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")

    def reader():
        for line in p.stdout:
            lines.append(line.rstrip("\n"))
            if "ORCHARD-FLUIDITY-READY" in line:
                ready.set()
    th = threading.Thread(target=reader, daemon=True)
    th.start()
    if not ready.wait(120):
        p.kill()
        return {"error": "no READY", "tail": lines[-5:]}
    prio(nice, app=True)
    rd = fluidity.parse_lines(lines)["ready"] or {}
    x0, y0, w, h = rd.get("pad_pt") or [0, 0, 402, 874]
    sampler = RingSampler(ring_path(f"/root/.local/share/x86sim/var/device-a64-{DEV}", PHONE),
                          pixel=(round((x0 + w / 2) * 3), round((y0 + h * 0.8) * 3))).start()
    taps = []
    t_end = time.time() + 60
    while time.time() < t_end and not any("ORCHARD-FLUIDITY-DONE" in l for l in lines):
        t0 = time.time()
        r = subprocess.run([X, "--phone", PHONE, "tap", str(round((x0 + w / 2) * 3)), str(round((y0 + h / 2) * 3))],
                           capture_output=True, text=True)
        taps.append({"start": t0, "seconds": time.time() - t0, "ok": r.returncode == 0})
        time.sleep(max(0, 0.8 - (time.time() - t0)))
        if len(taps) > TAPS + 3:
            break
    time.sleep(0.5)
    frames = sampler.stop()
    try:
        p.wait(20)
    except subprocess.TimeoutExpired:
        p.kill()
    parsed = fluidity.parse_lines(lines)
    rows = fluidity.match_taps(parsed["taps"], taps, frames)
    return {"rows": rows, "frames": len(frames), "load": open("/proc/loadavg").read().split()[:3]}


out = {"arms": {a[0]: {"nice": a[1], "rounds": []} for a in ARMS}}
for r in range(ROUNDS):
    for name, nice in ARMS:
        res = one_round(nice)
        out["arms"][name]["rounds"].append(res)
        m = fluidity.input_metrics(res.get("rows") or [])
        print(f"round {r + 1} {name}: touches {m.get('touches')} touch->pixel p50 {m.get('touch_to_pixel_ms_p50')} "
              f"p95 {m.get('touch_to_pixel_ms_p95')} frame->pixel p50 {m.get('frame_to_pixel_ms_p50')} "
              f"event->touch p50 {m.get('event_to_touch_ms_p50')} load {res.get('load')} {res.get('error', '')}", flush=True)
for name, a in out["arms"].items():
    rows = [x for rd in a["rounds"] for x in (rd.get("rows") or [])]
    a["summary"] = fluidity.input_metrics(rows)
    s = a["summary"]
    print(f"== {name} (nice {a['nice'] or 'as is'}): {s.get('touches')} touches; touch->pixel p50 {s.get('touch_to_pixel_ms_p50')} "
          f"p95 {s.get('touch_to_pixel_ms_p95')} max {s.get('touch_to_pixel_ms_max')}; frame->pixel p50 "
          f"{s.get('frame_to_pixel_ms_p50')} p95 {s.get('frame_to_pixel_ms_p95')}; touch->frame p50 "
          f"{s.get('touch_to_frame_ms_p50')} p95 {s.get('touch_to_frame_ms_p95')}; event->touch p50 {s.get('event_to_touch_ms_p50')}")
prio("0", app=True)
json.dump(out, open(OUT, "w"), indent=1)
