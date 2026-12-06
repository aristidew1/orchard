"""Renders a comparison (compare.py output) as a self-contained static HTML dashboard.

Every number shown comes from the comparison JSON; scores without reference data are displayed as
"untested", never as a percentage.
"""

from __future__ import annotations

import html
import os
from pathlib import Path
from typing import Any

from ..util import read_json

TITLES = {"compilation": "Compilation parity", "runtime": "Runtime parity", "framework": "Framework compatibility",
          "rendering": "Rendering parity", "performance": "Performance", "stability": "Stability"}

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#16181d;--muted:#5b6170;--line:#e3e6ec;--ok:#1a7f37;--warn:#9a6700;--bad:#cf222e;--na:#6e7781}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--card:#171a21;--ink:#e6e8ee;--muted:#9aa1b2;--line:#2a2f3a;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--na:#8b949e}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink)}
main{max-width:1240px;margin:0 auto;padding:28px 20px 60px}h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:32px 0 10px}
.sub{color:var(--muted);margin:0 0 20px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(185px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}
.score{font-size:30px;font-weight:650;font-variant-numeric:tabular-nums}.label{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.detail{color:var(--muted);font-size:12px;margin-top:6px}.untested{color:var(--na);font-size:20px}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top;font-variant-numeric:tabular-nums}
th{font-size:12px;color:var(--muted);font-weight:600;background:color-mix(in srgb,var(--card) 92%,var(--ink))}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid currentColor}
.validated,.passed,.ok{color:var(--ok)}.partial,.near{color:var(--warn)}.unsupported,.failed,.different,.missing,.bad{color:var(--bad)}.untested,.info,.skipped{color:var(--na)}
.shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}.shot{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px}
.shot img{width:100%;display:block;border-radius:6px}.shot .row{display:flex;gap:4px}.shot .row img{width:33%}
.shot p{margin:6px 0 0;font-size:12px;color:var(--muted)}code{font-size:12px}details{margin:8px 0}
"""


def _pill(status: str | None) -> str:
    s = status or "untested"
    return f'<span class="pill {html.escape(s)}">{html.escape(s)}</span>'


def _rel(path: Path, base: Path) -> str:
    return os.path.relpath(path, base).replace("\\", "/")


def _thumb(path: Path, width: int = 300) -> str:
    """A JPEG thumbnail as a data: URI, so an --embed dashboard is one self-contained file."""
    import base64
    import io
    from PIL import Image
    im = Image.open(path).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _fmt(v: Any) -> str:
    return "—" if v is None else html.escape(str(v))


def _fluidity(f: dict[str, Any] | None) -> list[str]:
    """The fluidity section: measured beside the six scores, not part of them."""
    if not f:
        return []
    h = ["<h2>Fluidity <span class=detail>(frame pacing and input latency, measured in the app; not part of the scores)"
         "</span></h2><table><tr><th>Scenario</th><th>Metric</th><th>Candidate</th><th>Xcode</th>"
         "<th>Ratio (1 = as smooth as Apple's)</th></tr>"]
    for r in f.get("rows", []):
        ratio = r.get("ratio")
        cls = "" if ratio is None else ("ok" if ratio >= 0.9 else "partial" if ratio >= 0.5 else "bad")
        h.append(f"<tr><td>{html.escape(r['scenario'])}</td><td><code>{html.escape(r['metric'])}</code></td>"
                 f"<td>{_fmt(r.get('candidate'))}</td><td>{_fmt(r.get('reference'))}</td>"
                 f"<td class='{cls}'>{_fmt(ratio)}</td></tr>")
    h.append("</table>")
    return h


def render(comparison: Path, out: Path | None = None, embed: bool = False) -> Path:
    c = read_json(comparison)
    out = out or comparison.parent / "dashboard.html"
    base = out.parent
    src = (lambda p: _thumb(p)) if embed else (lambda p: _rel(p, base))
    cand = Path(c["candidate"])
    ref = Path(c["reference"]) if c.get("reference") else None
    cr, rr = c.get("candidate_run", {}), c.get("reference_run") or {}
    h: list[str] = [f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
                    f"<title>orchard parity dashboard</title><style>{CSS}</style><main>"]
    h.append("<h1>Parity with Xcode + iOS Simulator</h1>")
    cb = cr.get("backend", {})
    h.append(f"<p class=sub>Candidate: <b>{html.escape(str(cb.get('backend')))}</b> {html.escape(str(cb.get('version')))} "
             f"on {html.escape(str(cr.get('host', {}).get('distro', cr.get('host', {}).get('system'))))} · "
             f"device {html.escape(str(cr.get('device', {}).get('apple_name')))} iOS {html.escape(str(cr.get('device', {}).get('os')))} · "
             f"{'reference: ' + html.escape(str(rr.get('backend', {}).get('version'))) if ref else '<b>no Apple reference run yet: parity scores are untested</b>'}"
             f" · generated {html.escape(c['generated'])}</p>")
    h.append("<div class=grid>")
    for key, title in TITLES.items():
        s = c["scores"][key]
        val = f"<div class=score>{s['value']:.1f}</div>" if s["value"] is not None else "<div class='score untested'>untested</div>"
        h.append(f"<div class=card><div class=label>{title}</div>{val}<div class=detail>{html.escape(s['detail'])}</div></div>")
    h.append("</div>")
    h.extend(_fluidity(c.get("fluidity")))

    h.append("<h2>Corpus apps</h2><table><tr><th>App</th><th>Build</th><th>Clean / incremental</th><th>Errors (candidate)</th>"
             "<th>Binary</th><th>Probes</th><th>Tests</th><th>Launch → appear / peak RSS</th></tr>")
    for app_id, a in c["apps"].items():
        b = a["build"]
        errs = "<br>".join(html.escape(e) for e in b.get("candidate_errors", [])[:4]) or "—"
        times = f"{b.get('candidate_seconds')} s / {b.get('candidate_incremental_seconds')} s"
        if b.get("reference_seconds") is not None:
            times += f"<br><span class=detail>Xcode: {b.get('reference_seconds')} s / {b.get('reference_incremental_seconds')} s</span>"
        binfo = b.get("candidate_binary", {})
        bin_txt = f"{binfo.get('platform')} {binfo.get('minos')} {','.join(binfo.get('archs') or [])}<br><span class=detail>{len(binfo.get('dylibs') or [])} dylibs</span>" if binfo.get("platform") else "—"
        if b.get("binary"):
            bin_txt += f"<br><span class=detail>undefined-symbol overlap {b['binary'].get('undefined_jaccard')}</span>"
        p = a.get("probes")
        probes = f"{p['percent']} % of {p['total']}" if p else (f"{a.get('probe_count')} recorded (untested)" if a.get("probe_count") else "—")
        t = a.get("tests")
        tests = "—"
        if t and t.get("total"):
            tests = f"{t['agree']}/{t['total']}<br><span class=detail>{html.escape(t['basis'])}</span>"
        perf = a.get("perf", {}).get("candidate", {})
        perf_txt = f"{perf.get('launch_to_appear_s')} s / {perf.get('peak_rss_mb')} MB"
        h.append(f"<tr><td><b>{html.escape(app_id)}</b><br><span class=detail>{html.escape(', '.join(a['categories']))}</span></td>"
                 f"<td>{_pill(b.get('status'))}</td><td>{times}</td><td><code>{errs}</code></td><td>{bin_txt}</td>"
                 f"<td>{probes}</td><td>{tests}</td><td>{perf_txt}</td></tr>")
    h.append("</table>")

    for app_id, a in c["apps"].items():
        p = a.get("probes")
        if not p:
            continue
        h.append(f"<h2>API behaviour probes — {html.escape(app_id)}</h2><table><tr><th>Group</th><th>Agreement</th><th>Counts</th></tr>")
        for g, gv in sorted(p["groups"].items()):
            h.append(f"<tr><td>{html.escape(g)}</td><td>{gv['percent']} %</td><td>{html.escape(str(gv['counts']))}</td></tr>")
        h.append("</table><details><summary>Differing probes</summary><table><tr><th>Key</th><th>Status</th><th>Xcode</th><th>Candidate</th></tr>")
        for k, r in p["rows"].items():
            if r["status"] in ("different", "near", "missing"):
                h.append(f"<tr><td><code>{html.escape(k)}</code></td><td>{_pill(r['status'])}</td>"
                         f"<td><code>{html.escape(str(r['reference'])[:300])}</code></td><td><code>{html.escape(str(r['candidate'])[:300])}</code></td></tr>")
        h.append("</table></details>")

    for app_id, a in c["apps"].items():
        t = a.get("tests")
        if t and t.get("rows"):
            h.append(f"<h2>Tests — {html.escape(app_id)} <span class=detail>({html.escape(t['basis'])})</span></h2>"
                     "<table><tr><th>Test</th><th>Expected / Xcode</th><th>Candidate</th></tr>")
            for k, r in t["rows"].items():
                h.append(f"<tr><td><code>{html.escape(k)}</code></td><td>{_pill(r['reference'])}</td><td>{_pill(r['candidate'])}</td></tr>")
            h.append("</table>")

    for app_id, a in c["apps"].items():
        s = a.get("screens")
        if not s:
            continue
        h.append(f"<h2>Screens — {html.escape(app_id)}</h2><div class=shots>")
        for name, r in s["rows"].items():
            ci = cand / app_id / "screens" / f"{name}.png"
            imgs = []
            if ref is not None and (ref / app_id / "screens" / f"{name}.png").exists():
                imgs.append(f"<img loading=lazy alt='Xcode {html.escape(name)}' src='{src(ref / app_id / 'screens' / (name + '.png'))}'>")
            if ci.exists():
                imgs.append(f"<img loading=lazy alt='candidate {html.escape(name)}' src='{src(ci)}'>")
            diff = (r.get("full") or {}).get("diff_image")
            if diff:
                imgs.append(f"<img loading=lazy alt='diff {html.escape(name)}' src='{src(Path(diff))}'>")
            metric = ""
            if r.get("content"):
                metric = f"SSIM {r['content']['ssim']} · Δpx {100 * r['content']['pixel_diff_ratio']:.1f} %"
            row_cls = "row" if len(imgs) > 1 else ""
            h.append(f"<div class=shot><div class='{row_cls}'>{''.join(imgs)}</div><p>{html.escape(name)} {_pill(r['status'])} {metric}</p></div>")
        h.append("</div>")

    cp = c.get("compile_probes")
    if cp:
        h.append("<h2>Compile probes</h2><table><tr><th>Snippet</th><th>Expectation</th><th>Xcode</th><th>Candidate</th><th>Candidate error</th></tr>")
        for k, v in cp.items():
            rs = "untested" if v.get("reference_ok") is None else ("ok" if v["reference_ok"] else "failed")
            h.append(f"<tr><td><code>{html.escape(k)}</code></td><td class=detail>{html.escape(v.get('expect') or '')}</td><td>{_pill(rs)}</td>"
                     f"<td>{_pill('ok' if v['candidate_ok'] else 'failed')}</td><td><code>{html.escape('; '.join(v['candidate_errors'])[:300])}</code></td></tr>")
        h.append("</table>")
    h.append("<p class=detail>Statuses: validated = matches Xcode's result; partial; unsupported = fails; untested = no reference data. "
             "Scores are never extrapolated from the candidate alone. Generated by orchard (bench/dashboard).</p></main></html>")
    out.write_text("\n".join(h), encoding="utf-8")
    return out
