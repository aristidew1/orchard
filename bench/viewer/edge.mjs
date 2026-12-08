// x86sim serve's phone page in the installed Microsoft Edge (Playwright's playwright-core, no browser download:
// `npm i playwright-core`), with probe.js: what this browser gets. Steps: stats (6 s of probe stats), lat (15 drags),
// shot (the canvas as drawn, NAME-canvas.png, for cmp.sh against x86sim screenshot), ping (the socket's round trip).
//   node edge.mjs URL OUTJSON [--headed] [--steps stats,lat,shot,ping] [--w 700 --h 1000 --dpr 1.5] [--name tag]
// URL: a control link with its #/phone/<device id>, e.g. http://127.0.0.1:7380/?t=TOKEN#/phone/device-a64-NAME
import { chromium } from "playwright-core";
import { readFileSync, writeFileSync } from "node:fs";

const A = process.argv.slice(2);
const arg = (k, d) => (A.includes(k) ? A[A.indexOf(k) + 1] : d);
const url = A[0], out = A[1];
const steps = arg("--steps", "stats,lat").split(",");
const W = Number(arg("--w", "700")), H = Number(arg("--h", "1000"));
const name = arg("--name", "edge");
const probe = readFileSync(new URL("./probe.js", import.meta.url), "utf8");
const browser = await chromium.launch({ channel: "msedge", headless: !A.includes("--headed") });
const dpr = Number(arg("--dpr", "1.5"));
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: dpr });
const page = await ctx.newPage();
page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") console.error("[page]", m.text()); });
await page.goto(url);
const live = () => window.__x86simEngine && window.__x86simEngine.screen === "live";
await page.waitForFunction(live, null, { timeout: 30000 });
await page.waitForTimeout(2500);
const res = { ua: await page.evaluate(() => navigator.userAgent) };
await page.evaluate(probe);
res.info = await page.evaluate(() => {
  const e = window.__x86simEngine, c = e.o.canvas;
  return { codec: e.codec, encoder: e.encoder, quality: e.quality, fps: e.fps, stream: [e.fw, e.fh], backing: [c.width, c.height],
    css: [c.clientWidth, c.clientHeight], dpr: devicePixelRatio, decCodec: e.decCodec };
});
// can this browser decode the stream's profile in hardware, in software
res.hw = await page.evaluate(async () => {
  const e = window.__x86simEngine, r = {};
  if (!e.decCodec) return null;
  for (const hw of ["prefer-hardware", "prefer-software"]) {
    r[hw] = (await VideoDecoder.isConfigSupported({ codec: e.decCodec, codedWidth: e.fw, codedHeight: e.fh, hardwareAcceleration: hw })).supported;
  }
  return r;
});
for (const s of steps) {
  if (s === "stats") res.stats = await page.evaluate(() => window.__vp.stats(6000));
  if (s === "lat") res.lat = await page.evaluate(() => window.__vp.lat(15));
  if (s === "shot") {
    // the canvas as drawn, to compare with x86sim screenshot (cmp.sh)
    const b64 = await page.evaluate(() => window.__x86simEngine.o.canvas.toDataURL("image/png").split(",")[1]);
    writeFileSync(`${name}-canvas.png`, Buffer.from(b64, "base64"));
    res.shot = `${name}-canvas.png`;
  }
  if (s === "ping") {
    // the socket's round trip: {t: ping} / {t: pong}, 20 times
    res.ping = await page.evaluate(async () => {
      const e = window.__x86simEngine, r = [];
      for (let i = 0; i < 20; i++) {
        const t = performance.now();
        await new Promise((ok) => {
          const ws = e.ws, old = ws.onmessage;
          ws.onmessage = (ev) => { if (typeof ev.data === "string" && ev.data.includes('"pong"')) { ws.onmessage = old; ok(); } return old(ev); };
          e.send({ t: "ping", c: i });
        });
        r.push(performance.now() - t);
        await new Promise((ok) => setTimeout(ok, 50));
      }
      r.sort((a, b) => a - b);
      return { p50: +r[10].toFixed(2), min: +r[0].toFixed(2), max: +r[19].toFixed(2) };
    });
  }
}
writeFileSync(out, JSON.stringify(res, null, 1));
console.log(JSON.stringify(res));
await browser.close();
