// Viewer probe for x86sim serve's phone page (bench/viewer): evaluated in the page (edge.mjs, or a browser's console /
// devtools for any other browser). window.__vp.stats(ms): what the page receives and draws (codec, sizes, frames a
// second, Mbit/s, frame age at arrival = arrival - capture stamp, arrival to drawn). window.__vp.lat(n): n drags of the
// home screen sent through the page's own socket, timed from the move to the first drawn frame whose pixels changed
// (getImageData of a strip of the canvas), and that frame's capture-to-drawn time through the server's clock (upsrv.py
// must run on the server's host: ws://127.0.0.1:7398). The phone must be on its home screen, nothing else driving it.
(() => {
  if (window.__vp && window.__vp.v === 4) return "already";
  const E = () => window.__x86simEngine;
  const vp = { v: 4, rec: null, trial: null, offset: null };
  const proto = Object.getPrototypeOf(E());
  function hook() {
    const e = E();
    if (e.__vpHooked) return;
    e.__vpHooked = true;
    e.draw = function (src, w, hh, arrive) {
      const r = proto.draw.call(this, src, w, hh, arrive);
      const now = performance.now(), nowDate = Date.now();
      if (vp.rec) { vp.rec.draws.push(now); vp.rec.dec.push(now - arrive); vp.rec.size = [w, hh]; }
      if (vp.trial && !vp.trial.hit) vp.check(now, src && src.timestamp, nowDate);
      return r;
    };
    const oh = proto.onH264, oj = proto.onJpeg;
    e.onH264 = function (key, w, hh, t, data, arrive) {
      if (vp.rec) { vp.rec.pk.push([arrive, data.byteLength, key ? 1 : 0, Date.now() - t / 1000]); }
      return oh.call(this, key, w, hh, t, data, arrive);
    };
    e.onJpeg = function (data, arrive) {
      if (vp.rec) { vp.rec.pk.push([arrive, data.byteLength, 1, NaN]); }
      return oj.call(this, data, arrive);
    };
  }
  const q = (v, p) => { const s = [...v].filter((x) => !isNaN(x)).sort((a, b) => a - b); return s.length ? +s[Math.min(s.length - 1, Math.floor(p * s.length))].toFixed(1) : null; };
  vp.stats = async (ms = 5000) => {
    hook();
    const e = E();
    vp.rec = { draws: [], dec: [], pk: [], size: null };
    const t0 = performance.now();
    await new Promise((r) => setTimeout(r, ms));
    const R = vp.rec; vp.rec = null;
    const dt = (performance.now() - t0) / 1000;
    const iv = R.draws.slice(1).map((t, i) => t - R.draws[i]);
    const bytes = R.pk.reduce((a, p) => a + p[1], 0);
    const c = e.o.canvas;
    return {
      codec: e.codec, encoder: e.encoder, decCodec: e.decCodec, quality: e.quality, fps_asked: e.fps, stream: R.size || [e.fw, e.fh], connW: e.connW,
      canvas_backing: [c.width, c.height], canvas_css: [c.clientWidth, c.clientHeight], dpr: devicePixelRatio,
      drawn_fps: +(R.draws.length / dt).toFixed(1), packets_fps: +(R.pk.length / dt).toFixed(1), mbit_s: +((bytes * 8) / dt / 1e6).toFixed(2),
      keyframes: R.pk.filter((p) => p[2]).length,
      interval_ms: { p50: q(iv, 0.5), p90: q(iv, 0.9), max: q(iv, 1) },
      arrive_to_drawn_ms: { p50: q(R.dec, 0.5), p90: q(R.dec, 0.9) },
      frame_age_at_arrival_ms: { p50: q(R.pk.map((p) => p[3]), 0.5), p90: q(R.pk.map((p) => p[3]), 0.9) },
      hidden: document.hidden,
    };
  };
  // the strip the latency trials watch: a horizontal line at y (0..1 of the canvas), every 2nd pixel
  vp.strip = (y = 0.16) => {
    const e = E(), c = e.o.canvas;
    const yy = Math.round(c.height * y);
    return e.ctx2d.getImageData(0, yy, c.width, 3).data;
  };
  vp.diff = (a, b) => { let s = 0, n = 0; for (let i = 0; i < a.length && i < b.length; i += 8) { s += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]); n += 3; } return n ? s / n : 0; };
  // the frame's capture stamp (a VideoFrame's timestamp is the packet's: unix us on the server's clock) against this
  // page's clock, through the WSL clock offset (vp.clock)
  vp.check = (now, ts, nowDate) => {
    const T = vp.trial;
    const d = vp.diff(vp.strip(T.y), T.base);
    if (d > T.thr) { T.hit = now - T.t0; T.d = d; if (ts && vp.offset != null) T.p2d = nowDate + vp.offset - ts / 1000; }
  };
  // the server's (WSL) clock minus this page's, through upsrv.py's {"t":"now"} on ws://127.0.0.1:7398 (best of 15 RTTs)
  vp.clock = async () => {
    const ws = new WebSocket("ws://127.0.0.1:7398/");
    await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
    const best = [];
    for (let i = 0; i < 15; i++) {
      const a = performance.now(), d0 = Date.now();
      const m = await new Promise((r) => { ws.onmessage = (ev) => r(JSON.parse(ev.data)); ws.send(JSON.stringify({ t: "now", c: i })); });
      const rtt = performance.now() - a;
      best.push([rtt, m.us / 1000 - (d0 + rtt / 2)]);
    }
    ws.close();
    best.sort((x, y) => x[0] - y[0]);
    vp.offset = best[0][1];
    return { offset_ms: +vp.offset.toFixed(2), rtt_ms: +best[0][0].toFixed(2) };
  };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  // n drags: finger down at (x0, yd), wait, then one move by dx (t0 = the move's send), until the strip at y changes
  vp.lat = async (n = 10, o = {}) => {
    hook();
    const e = E();
    const { x0 = 0.7, yd = 0.45, dx = -0.25, y = 0.16, thr = 6, settle = 900 } = o;
    const out = [], p2d = [];
    const clock = await vp.clock().catch(() => null);
    for (let i = 0; i < n; i++) {
      e.send({ t: "touch", p: "down", x: x0, y: yd });
      await sleep(120);
      vp.trial = { base: vp.strip(y), y, thr, t0: 0, hit: 0 };
      await sleep(30);
      vp.trial.base = vp.strip(y);
      vp.trial.t0 = performance.now();
      e.send({ t: "touch", p: "move", x: x0 + dx, y: yd });
      const lim = performance.now() + 1500;
      while (!vp.trial.hit && performance.now() < lim) await sleep(2);
      out.push(vp.trial.hit || null);
      if (vp.trial.hit && vp.trial.p2d != null) p2d.push(vp.trial.p2d);
      vp.trial = null;
      // back where it started, then up: the home screen stays on its page
      e.send({ t: "touch", p: "move", x: x0, y: yd });
      await sleep(60);
      e.send({ t: "touch", p: "up", x: x0, y: yd });
      await sleep(settle);
    }
    const ok = out.filter((x) => x);
    return { n, hits: ok.length, p50: q(ok, 0.5), p90: q(ok, 0.9), min: q(ok, 0), max: q(ok, 1), all: out.map((x) => (x ? +x.toFixed(1) : null)),
      present_to_drawn: { p50: q(p2d, 0.5), p90: q(p2d, 0.9), min: q(p2d, 0) }, clock };
  };
  window.__vp = vp;
  return "ok";
})();
