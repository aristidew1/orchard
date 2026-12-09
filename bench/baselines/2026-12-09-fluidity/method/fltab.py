"""fltab.py RUN...: fluidity summaries side by side (bench/results/<run>/fluidity/fluidity.json), the display side read
from the frame ring included, with each run's load averages and per-launch numbers."""
import json
import sys
from pathlib import Path

O = Path("/mnt/c/Users/arist/Dev/dev_ios/orchard/bench/results")
runs = sys.argv[1:]
data = {}
for r in runs:
    d = json.loads((O / r / "fluidity" / "fluidity.json").read_text())
    rj = json.loads((O / r / "run.json").read_text()) if (O / r / "run.json").exists() else {}
    data[r] = (d, rj)
rows = []
for sc in ("animation", "core-animation", "scroll"):
    rows += [(sc, k) for k in ("fps", "frame_ms_p95", "hitches", "main_busy_ms_per_frame", "display_fps",
                                "display_ring_fps", "display_interval_ms_p50", "display_interval_ms_p95",
                                "display_interval_ms_p99", "display_interval_ms_max", "display_hitches",
                                "display_age_ms_p50", "display_age_ms_p95", "display_gpu_wait_ms",
                                "display_submits_per_s")]
rows += [("input", k) for k in ("touch_to_frame_ms_p50", "touch_to_frame_ms_p95", "touch_to_pixel_ms_p50",
                                "touch_to_pixel_ms_p95", "frame_to_pixel_ms_p50", "frame_to_pixel_ms_p95",
                                "tap_to_pixel_ms_p50", "tap_to_touch_ms_p50", "event_to_touch_ms_p50",
                                "touch_to_commit_ms_p50", "touches")]
rows += [("animation", "launch_to_appear_s")]
print("| metric | " + " | ".join(runs) + " |")
print("|---|" + "---|" * len(runs))
for sc, k in rows:
    vals = []
    for r in runs:
        v = (data[r][0].get("summary", {}).get(sc) or {}).get(k)
        vals.append("-" if v is None else f"{v:.1f}" if isinstance(v, float) else str(v))
    if all(v == "-" for v in vals):
        continue
    print(f"| {sc} {k} | " + " | ".join(vals) + " |")
for r in runs:
    d, rj = data[r]
    per, loads = {}, []
    for run in d.get("runs", []):
        sc = run.get("scenario")
        disp = run.get("display") or {}
        ring = disp.get("ring") or {}
        if sc == "input":
            per.setdefault(sc, []).append(len(run.get("taps") or []))
        else:
            per.setdefault(sc, []).append((disp.get("fps"), ring.get("interval_ms_p99"), ring.get("hitches"),
                                           (run.get("metrics") or {}).get("fps")))
        if run.get("load"):
            loads.append(run["load"][0])
    lr = f"{min(loads):.1f}-{max(loads):.1f}" if loads else "?"
    print(r, "load per launch", lr, "| start", rj.get("load_start"), "end", rj.get("load_end"))
    for sc, v in per.items():
        print("   ", sc, v)
