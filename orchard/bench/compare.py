"""Compares a candidate run (Linux backend) with a reference run (Xcode + Apple's simulator) and scores it.

Without a reference run, only facts measurable on the candidate alone are reported and every parity
score is `null` with status "untested": no compatibility is claimed without a reference.

Status vocabulary (COMPATIBILITY.md): validated (matches the reference), partial, unsupported (fails),
untested (no reference or not run).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from ..util import now_iso, read_json, write_json
from .imaging import compare_images

STATUS_BAR_PT = 54
HOME_INDICATOR_PT = 34


# ---------------------------------------------------------------------------------------------- probes
def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def classify(ref: Any, cand: Any) -> str:
    """equal | close (float noise) | near (within half a point / 1%) | different"""
    if ref == cand:
        return "equal"
    if _num(ref) and _num(cand):
        d = abs(ref - cand)
        if d <= 1e-6 or d <= 1e-9 * max(abs(ref), abs(cand)):
            return "close"
        if d <= 0.5 or d <= 0.01 * max(abs(ref), abs(cand)):
            return "near"
        return "different"
    if isinstance(ref, list) and isinstance(cand, list) and len(ref) == len(cand):
        return _worst(classify(a, b) for a, b in zip(ref, cand))
    if isinstance(ref, dict) and isinstance(cand, dict) and ref.keys() == cand.keys():
        return _worst(classify(ref[k], cand[k]) for k in ref)
    return "different"


_ORDER = ["equal", "close", "near", "different"]


def _worst(it) -> str:
    worst = 0
    for c in it:
        worst = max(worst, _ORDER.index(c))
    return _ORDER[worst]


WEIGHT = {"equal": 1.0, "close": 1.0, "near": 0.5, "different": 0.0, "missing": 0.0}


def compare_probes(ref: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    rows, by_group = {}, {}
    for k in sorted(set(ref) | set(cand)):
        if k.startswith("info."):
            rows[k] = {"status": "info", "reference": ref.get(k), "candidate": cand.get(k)}
            continue
        if k not in cand:
            status = "missing"
        elif k not in ref:
            status = "extra"
        else:
            status = classify(ref[k], cand[k])
        rows[k] = {"status": status, "reference": ref.get(k), "candidate": cand.get(k)}
        if status == "extra":
            continue
        g = k.split(".")[0]
        bg = by_group.setdefault(g, {"total": 0, "score": 0.0, "counts": {}})
        bg["total"] += 1
        bg["score"] += WEIGHT[status]
        bg["counts"][status] = bg["counts"].get(status, 0) + 1
    for g in by_group.values():
        g["percent"] = round(100 * g["score"] / g["total"], 1) if g["total"] else None
    total = sum(g["total"] for g in by_group.values())
    score = sum(g["score"] for g in by_group.values())
    return {"rows": rows, "groups": by_group, "total": total,
            "percent": round(100 * score / total, 1) if total else None}


# ---------------------------------------------------------------------------------------------- builds
def _jaccard(a: list[str], b: list[str]) -> float | None:
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return None
    return round(len(sa & sb) / len(sa | sb), 4)


def _bundle_norm(files: list[str]) -> list[str]:
    skip = ("_CodeSignature/", "embedded.mobileprovision", "__preview.dylib", ".debug.dylib")
    return [f for f in files if not any(s in f for s in skip)]


def compare_build(rd: Path | None, cd: Path) -> dict[str, Any]:
    cb = read_json(cd / "build.json", {})
    out: dict[str, Any] = {"candidate_ok": cb.get("clean", {}).get("ok", False),
                           "candidate_errors": cb.get("clean", {}).get("errors", []),
                           "candidate_warnings": len(cb.get("clean", {}).get("warnings", [])),
                           "candidate_seconds": cb.get("clean", {}).get("seconds"),
                           "candidate_incremental_seconds": cb.get("incremental", {}).get("seconds"),
                           # the candidate ran apps built elsewhere (--prebuilt): no compilation to compare
                           "prebuilt": bool(cb.get("prebuilt"))}
    cbin = read_json(cd / "binary.json", {})
    cbun = read_json(cd / "bundle.json", {})
    out["candidate_binary"] = {k: cbin.get(k) for k in ("platform", "minos", "sdk", "archs", "dylibs", "exported_count", "undefined_count")}
    if rd is None:
        out["status"] = "untested" if out["candidate_ok"] else "unsupported"
        return out
    rb = read_json(rd / "build.json", {})
    out["reference_ok"] = rb.get("clean", {}).get("ok", False)
    out["reference_seconds"] = rb.get("clean", {}).get("seconds")
    out["reference_incremental_seconds"] = rb.get("incremental", {}).get("seconds")
    out["reference_warnings"] = len(rb.get("clean", {}).get("warnings", []))
    rbin = read_json(rd / "binary.json", {})
    rbun = read_json(rd / "bundle.json", {})
    if rbin and cbin:
        out["binary"] = {
            "platform_match": rbin.get("platform") == cbin.get("platform"),
            "minos_match": rbin.get("minos") == cbin.get("minos"),
            "dylibs_jaccard": _jaccard(rbin.get("dylibs", []), cbin.get("dylibs", [])),
            "dylibs_only_reference": sorted(set(rbin.get("dylibs", [])) - set(cbin.get("dylibs", []))),
            "dylibs_only_candidate": sorted(set(cbin.get("dylibs", [])) - set(rbin.get("dylibs", []))),
            "exported_jaccard": _jaccard(rbin.get("exported", []), cbin.get("exported", [])),
            "undefined_jaccard": _jaccard(rbin.get("undefined", []), cbin.get("undefined", [])),
            "undefined_only_reference": sorted(set(rbin.get("undefined", [])) - set(cbin.get("undefined", [])))[:200],
            "undefined_only_candidate": sorted(set(cbin.get("undefined", [])) - set(rbin.get("undefined", [])))[:200],
        }
    if rbun and cbun:
        rf, cf = _bundle_norm(rbun.get("files", [])), _bundle_norm(cbun.get("files", []))
        rk = rbun.get("info_plist", {}).get("keys", [])
        ck = cbun.get("info_plist", {}).get("keys", [])
        rv = rbun.get("info_plist", {}).get("values", {})
        cv = cbun.get("info_plist", {}).get("values", {})
        out["bundle"] = {"files_jaccard": _jaccard(rf, cf), "only_reference": sorted(set(rf) - set(cf)),
                         "only_candidate": sorted(set(cf) - set(rf)), "info_keys_jaccard": _jaccard(rk, ck),
                         "info_keys_only_reference": sorted(set(rk) - set(ck)),
                         "info_keys_only_candidate": sorted(set(ck) - set(rk)),
                         "info_values_differ": {k: [rv.get(k), cv.get(k)] for k in sorted(set(rv) | set(cv)) if rv.get(k) != cv.get(k)}}
    if out["reference_ok"] and out["candidate_ok"]:
        out["status"] = "validated"
    elif out["reference_ok"]:
        out["status"] = "unsupported"
    else:
        out["status"] = "reference-failed"
    return out


# ---------------------------------------------------------------------------------------------- tests
def compare_tests(rd: Path | None, cd: Path, expected: dict[str, str] | None) -> dict[str, Any] | None:
    ct = read_json(cd / "tests.json")
    if ct is None:
        return None
    cases = ct.get("cases", {})
    if rd is not None and (rd / "tests.json").exists():
        ref_cases = read_json(rd / "tests.json", {}).get("cases", {})
        basis = "reference"
    elif expected:
        ref_cases, basis = expected, "by-design expectation (not Apple-validated)"
    else:
        return {"basis": "none", "candidate": cases, "candidate_exit": ct.get("returncode")}
    rows = {k: {"reference": ref_cases.get(k), "candidate": cases.get(k),
                "match": ref_cases.get(k) == cases.get(k)} for k in sorted(set(ref_cases) | set(cases))}
    agree = sum(1 for r in rows.values() if r["match"])
    return {"basis": basis, "rows": rows, "agree": agree, "total": len(rows),
            "percent": round(100 * agree / len(rows), 1) if rows else None, "candidate_exit": ct.get("returncode")}


# ---------------------------------------------------------------------------------------------- screens
def compare_screens(rd: Path | None, cd: Path, out_dir: Path) -> dict[str, Any] | None:
    cs = read_json(cd / "screens.json")
    if cs is None:
        return None
    rows = {}
    rs = read_json(rd / "screens.json", {}) if rd else {}
    for name, info in cs.items():
        row: dict[str, Any] = {"candidate_ok": info.get("ok"), "candidate_still": info.get("still"),
                               "candidate_crashed": info.get("crashed")}
        cimg = cd / "screens" / f"{name}.png"
        rimg = rd / "screens" / f"{name}.png" if rd else None
        if rimg is not None and rimg.exists() and cimg.exists():
            out_dir.mkdir(parents=True, exist_ok=True)
            row["full"] = compare_images(rimg, cimg, out_dir / f"{name}.diff.png")
            row["content"] = compare_images(rimg, cimg, None, mask_top_pt=STATUS_BAR_PT, mask_bottom_pt=HOME_INDICATOR_PT)
            row["reference_still"] = rs.get(name, {}).get("still")
            s = row["content"]["ssim"]
            row["status"] = "validated" if s >= 0.98 else "partial" if s >= 0.80 else "unsupported"
        else:
            row["status"] = "untested" if info.get("ok") else "unsupported"
        rows[name] = row
    ssims = [r["content"]["ssim"] for r in rows.values() if "content" in r]
    return {"rows": rows, "mean_ssim": round(sum(ssims) / len(ssims), 4) if ssims else None, "compared": len(ssims),
            "total": len(rows)}


# ---------------------------------------------------------------------------------------------- perf
def _launch_metrics(d: Path) -> dict[str, Any]:
    launch = read_json(d / "launch.json", {}).get("runs", [])
    screens = read_json(d / "screens.json", {})
    appear, rss, cpu = [], [], []
    for r in launch:
        ev = r.get("events", {})
        t = ev.get("PROBE-BEGIN")
        if t is not None:
            appear.append(t - 0.5)  # ProbeKit sleeps 0.5 s after its first appearance before printing BEGIN
        if r.get("peak_rss_mb"):
            rss.append(r["peak_rss_mb"])
        if r.get("cpu_seconds"):
            cpu.append(r["cpu_seconds"])
    for s in screens.values():
        for k, t in s.get("events", {}).items():
            if k.startswith("EVENT appear"):
                appear.append(t)
        if s.get("peak_rss_mb"):
            rss.append(s["peak_rss_mb"])
    med = lambda xs: round(sorted(xs)[len(xs) // 2], 3) if xs else None
    return {"launch_to_appear_s": med(appear), "peak_rss_mb": med(rss), "probe_cpu_s": med(cpu)}


def _ratio(ref: float | None, cand: float | None) -> float | None:
    if not ref or not cand:
        return None
    return round(min(1.0, ref / cand), 4)


def _swift_version(line: str | None) -> str | None:
    """"Apple Swift version 6.3.3 (swiftlang-...)" / "Swift version 6.3.3 (swift-6.3.3-RELEASE)" -> "6.3.3"."""
    import re
    m = re.search(r"Swift version (\d+(?:\.\d+)+)", line or "")
    return m.group(1) if m else None


# ---------------------------------------------------------------------------------------------- driver
def compare_runs(candidate: Path, reference: Path | None = None, out: Path | None = None,
                 expected_tests: dict[str, dict[str, str]] | None = None) -> dict[str, Any]:
    from .corpus import load
    corpus = load()
    expected_tests = expected_tests or {a.id: getattr(a, "expected_tests", {}) for a in corpus.apps}
    out = out or candidate / ("comparison" + (f"-vs-{reference.name}" if reference else "") + ".json")
    diff_dir = out.parent / (out.stem + "-diffs")
    res: dict[str, Any] = {"generated": now_iso(), "candidate": str(candidate), "reference": str(reference) if reference else None,
                           "candidate_run": read_json(candidate / "run.json", {}),
                           "reference_run": read_json(reference / "run.json", {}) if reference else None, "apps": {}}
    for app in corpus.apps:
        cd = candidate / app.id
        if not cd.exists():
            continue
        rd = reference / app.id if reference and (reference / app.id).exists() else None
        a: dict[str, Any] = {"kind": app.kind, "categories": app.categories, "build": compare_build(rd, cd)}
        if app.kind == "probe":
            cp = read_json(cd / "probes.json", {})
            # info.* values legitimately vary and are not scored (e.g. an MTKView's draw count follows the host's
            # speed): only scored keys that changed between runs make an app unstable.
            unstable = cp.get("unstable_keys", [])
            scored = [k for k in unstable if not str(k).startswith("info.")]
            stable = cp.get("stable") if cp.get("stable") is None or not unstable else not scored
            a["stability"] = {"probes_stable": stable, "unstable_keys": unstable}
            cand_probes = cp.get("probes", {})
            a["probe_count"] = len(cand_probes)
            if rd is not None and (rd / "probes.json").exists():
                a["probes"] = compare_probes(read_json(rd / "probes.json", {}).get("probes", {}), cand_probes)
        a["screens"] = compare_screens(rd, cd, diff_dir / app.id)
        a["tests"] = compare_tests(rd, cd, expected_tests.get(app.id))
        a["perf"] = {"candidate": _launch_metrics(cd), "reference": _launch_metrics(rd) if rd else None}
        if app.kind == "fluidity" and (cd / "fluidity.json").exists():
            from . import fluidity
            ref_f = read_json(rd / "fluidity.json") if rd is not None and (rd / "fluidity.json").exists() else None
            a["fluidity"] = fluidity.compare(ref_f, read_json(cd / "fluidity.json", {}))
            res.setdefault("fluidity", {"app": app.id, **a["fluidity"]})
        res["apps"][app.id] = a
    cpath = candidate / "compile_probes.json"
    if cpath.exists():
        cc = read_json(cpath, {})
        rc = read_json(reference / "compile_probes.json", {}) if reference else {}
        res["compile_probes"] = {k: {"candidate_ok": v["ok"], "reference_ok": rc.get(k, {}).get("ok"),
                                     "candidate_errors": v["errors"][:5], "expect": v.get("expect")} for k, v in cc.items()}
    res["scores"] = scores(res)
    write_json(out, res)
    return res


def scores(res: dict[str, Any]) -> dict[str, Any]:
    """Six headline scores (0-100). `None` = untested: no reference data to compare with. The fluidity app is reported
    in its own section (res["fluidity"]), next to these scores and not folded into them."""
    apps = {k: a for k, a in res["apps"].items() if a.get("kind") != "fluidity"}
    have_ref = res.get("reference") is not None

    def score(value, status, detail):
        return {"value": value, "status": status, "detail": detail}

    # Compilation parity (apps run from another run's builds, --prebuilt, are not compilations)
    built = [a["build"] for a in apps.values() if not a["build"].get("prebuilt")]
    if have_ref:
        ref_ok = [b for b in built if b.get("reference_ok")]
        both = [b for b in ref_ok if b.get("candidate_ok")]
        cp = res.get("compile_probes", {})
        cp_ref = [v for v in cp.values() if v.get("reference_ok")]
        cp_both = [v for v in cp_ref if v.get("candidate_ok")]
        parts = []
        if ref_ok:
            parts.append(len(both) / len(ref_ok))
        if cp_ref:
            parts.append(len(cp_both) / len(cp_ref))
        comp = score(round(100 * sum(parts) / len(parts), 1) if parts else None, "measured" if parts else "untested",
                     f"{len(both)}/{len(ref_ok)} corpus apps and {len(cp_both)}/{len(cp_ref)} compile probes build where Xcode builds them")
    else:
        ok = sum(1 for b in built if b.get("candidate_ok"))
        comp = score(None, "untested", f"no reference; {ok}/{len(built)} corpus apps build on the candidate")

    # Runtime parity: launches without crash + test outcome agreement
    tests = [a["tests"] for a in apps.values() if a.get("tests") and a["tests"].get("total")]
    ref_tests = [t for t in tests if t.get("basis") == "reference"]
    if have_ref and ref_tests:
        tests = ref_tests
        agree = sum(t["agree"] for t in tests)
        total = sum(t["total"] for t in tests)
        rt = score(round(100 * agree / total, 1), "measured", f"{agree}/{total} test outcomes match Xcode")
    else:
        detail = "no reference test results"
        if tests:
            agree = sum(t["agree"] for t in tests)
            total = sum(t["total"] for t in tests)
            detail += f"; {agree}/{total} test outcomes match the by-design expectation"
        rt = score(None, "untested", detail)

    # Framework compatibility: probe agreement
    probes = [a["probes"] for a in apps.values() if a.get("probes")]
    if probes:
        tot = sum(p["total"] for p in probes)
        val = sum(p["percent"] * p["total"] for p in probes) / tot if tot else None
        fw = score(round(val, 1) if val is not None else None, "measured", f"{tot} API behaviour probes compared")
    else:
        n = sum(a.get("probe_count", 0) for a in apps.values())
        fw = score(None, "untested", f"no reference; {n} probes recorded on the candidate")

    # Rendering parity
    scr = [a["screens"] for a in apps.values() if a.get("screens") and a["screens"].get("compared")]
    if scr:
        n = sum(s["compared"] for s in scr)
        m = sum(s["mean_ssim"] * s["compared"] for s in scr) / n
        rp = score(round(100 * m, 1), "measured", f"mean content SSIM over {n} screenshots")
    else:
        n = sum((a.get("screens") or {}).get("total", 0) for a in apps.values())
        rp = score(None, "untested", f"no reference; {n} screenshots taken on the candidate")

    # Performance: geometric mean of min(1, reference/candidate) ratios. Times are normalised by each host's
    # calibration (the same Swift compiler type-checking the same file), memory is not.
    cal_c = ((res.get("candidate_run") or {}).get("calibration") or {})
    cal_r = ((res.get("reference_run") or {}).get("calibration") or {})
    host = (cal_r["seconds"] / cal_c["seconds"]) if cal_c.get("ok") and cal_r.get("ok") and cal_c.get("seconds") else None
    ratios, raw = [], []
    for a in apps.values():
        b = a["build"]
        p = a.get("perf", {})
        timed = [(b.get("reference_seconds"), b.get("candidate_seconds")),
                 (b.get("reference_incremental_seconds"), b.get("candidate_incremental_seconds"))]
        if p.get("reference"):
            timed.append((p["reference"].get("launch_to_appear_s"), p["candidate"].get("launch_to_appear_s")))
            mem = _ratio(p["reference"].get("peak_rss_mb"), p["candidate"].get("peak_rss_mb"))
            if mem:
                ratios.append(mem)
        for ref_t, cand_t in timed:
            if ref_t and cand_t:
                r = (ref_t / cand_t) / host if host else ref_t / cand_t
                raw.append(r)
                ratios.append(min(1.0, r))
    if ratios and host:
        g = math.exp(sum(math.log(r) for r in ratios) / len(ratios))
        vc, vr = _swift_version(cal_c.get("swiftc")), _swift_version(cal_r.get("swiftc"))
        same = "" if vc and vc == vr else (f"; calibrated with different compilers (Swift {vc or '?'} here, {vr or '?'} on "
                                           "the reference): the host factor is approximate")
        perf = score(round(100 * g, 1), "measured",
                     f"geometric mean of {len(ratios)} reference/candidate ratios (capped at 1); times normalised by "
                     f"host calibration (reference host {cal_r['seconds']:.2f} s, candidate {cal_c['seconds']:.2f} s){same}")
    elif ratios:
        perf = score(None, "untested", f"{len(ratios)} timings, but no calibration of both hosts: raw times of "
                                       "different hardware are not comparable")
    else:
        perf = score(None, "untested", "no reference timings")
    perf["host_factor"] = round(host, 3) if host else None
    perf["normalised_time_ratios"] = [round(r, 3) for r in raw] if host else None

    # Stability: repeated runs identical, screens still, no crashes (measurable on the candidate alone)
    checks, passed = 0, 0
    for a in apps.values():
        st = a.get("stability")
        if st and st.get("probes_stable") is not None:
            checks += 1
            passed += 1 if st["probes_stable"] else 0
        for r in (a.get("screens") or {}).get("rows", {}).values():
            checks += 1
            passed += 1 if (r.get("candidate_ok") and not r.get("candidate_crashed") and r.get("candidate_still") is not False) else 0
    stab = score(round(100 * passed / checks, 1) if checks else None, "measured" if checks else "untested",
                 f"{passed}/{checks} runs reproducible without crash")

    return {"compilation": comp, "runtime": rt, "framework": fw, "rendering": rp, "performance": perf, "stability": stab}
