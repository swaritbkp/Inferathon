// Cue-synchronised, high-DPI walkthrough of the live Surya Desk site for the demo film.
//
// Serves docs/site/dist at / and runs/ at /runs (the GitHub Pages layout) from an ephemeral local
// server, drives the UI beats of video/storyboard.json on the exact beat clock (voice duration +
// breath, from video/data/beat_durations.json), records one continuous CDP screencast at
// deviceScaleFactor 2, and cuts it into one 30 fps clip per beat (video/assets/ui/<beat>.mp4).
// Every action's clip time and on-screen rect go to video/data/ui_cues.json.
//
// Usage (repo root):  node video/scripts/record_walkthrough.mjs <dir with node_modules/playwright> [--probe]
import { createRequire } from "node:module";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..", "..");
const VIDEO = path.join(REPO, "video");
const [pwDir, ...flags] = process.argv.slice(2);
const PROBE = flags.includes("--probe");
const require = createRequire(path.join(pwDir, "package.json"));
const { chromium } = require("playwright");

// Stage geometry: the UI clip fills the 68% main stage card (see tools/build_v3.py).
export const CLIP_W = 1240, CLIP_H = 930;       // displayed px in the 1920x1080 film
const CSS_W = 1200, CSS_H = 900, DPR = 2;        // ~103% of CSS px; punch-ins add 1.25-1.6x on top
const FPS = 30;

const sb = JSON.parse(fs.readFileSync(path.join(VIDEO, "storyboard.json"), "utf8"));
const durs = PROBE ? {} : JSON.parse(fs.readFileSync(path.join(VIDEO, "data", "beat_durations.json"), "utf8"));
const uiBeats = sb.beats.filter((b) => b.ui);

// ---------- static server ----------
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
  ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".pdf": "application/pdf", ".woff2": "font/woff2" };
function resolve(urlPath) {
  const p = decodeURIComponent(urlPath.split("?")[0]);
  const base = p.startsWith("/runs/") ? path.join(REPO, p) : path.join(REPO, "docs", "site", "dist", p);
  let f = path.normalize(base);
  if (!f.startsWith(REPO)) return null;
  if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, "index.html");
  return fs.existsSync(f) ? f : null;
}
const server = http.createServer((req, res) => {
  const f = resolve(req.url);
  if (!f) { res.writeHead(404); res.end("not found"); return; }
  res.writeHead(200, { "content-type": MIME[path.extname(f)] || "application/octet-stream" });
  fs.createReadStream(f).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const ORIGIN = `http://127.0.0.1:${server.address().port}/`;

// ---------- browser ----------
const browser = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true });
const ctx = await browser.newContext({ viewport: { width: CSS_W, height: CSS_H }, deviceScaleFactor: DPR, colorScheme: "dark",
  reducedMotion: "no-preference" });
await ctx.route(/^https?:\/\/(?!127\.0\.0\.1)/, (r) => r.abort()); // no egress: everything is local
await ctx.addInitScript(() => {
  const css = `#__cur{position:fixed;left:0;top:0;width:30px;height:30px;z-index:2147483647;pointer-events:none;
     transform:translate(-4px,-3px);filter:drop-shadow(0 2px 4px rgba(0,0,0,.55))}
   .__rip{position:fixed;z-index:2147483646;pointer-events:none;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;
     border:3px solid #2dd4bf;background:rgba(45,212,191,.22);animation:__r .62s cubic-bezier(.2,.7,.2,1) forwards}
   @keyframes __r{to{transform:scale(4.2);opacity:0}}`;
  const add = () => {
    if (document.getElementById("__cur")) return;
    const s = document.createElement("style"); s.textContent = css; document.head.append(s);
    const c = document.createElement("div"); c.id = "__cur";
    c.innerHTML = `<svg width="30" height="30" viewBox="0 0 30 30"><path d="M4 3 L4 24 L9.5 18.6 L13.4 27 L17 25.4 L13.2 17.2 L21 17.2 Z" fill="#fff" stroke="#0b0f14" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
    const p = window.__curPos || { x: innerWidth * 0.62, y: innerHeight * 0.55 };
    c.style.left = p.x + "px"; c.style.top = p.y + "px";
    document.body.append(c);
  };
  addEventListener("mousemove", (e) => { window.__curPos = { x: e.clientX, y: e.clientY }; const c = document.getElementById("__cur");
    if (c) { c.style.left = e.clientX + "px"; c.style.top = e.clientY + "px"; } }, true);
  addEventListener("mousedown", (e) => { const r = document.createElement("div"); r.className = "__rip";
    r.style.left = e.clientX + "px"; r.style.top = e.clientY + "px"; document.body.append(r); setTimeout(() => r.remove(), 700); }, true);
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", add); else add();
});
const page = await ctx.newPage();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let cur = { x: CSS_W * 0.62, y: CSS_H * 0.55 };

async function goto(rel) {
  await page.goto(ORIGIN + rel, { waitUntil: "load" });
  await page.evaluate(() => document.fonts && document.fonts.ready);
  await page.mouse.move(cur.x, cur.y);
  await sleep(120);
}
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
async function moveTo(x, y, ms = 650) {
  const a = { ...cur }, n = Math.max(8, Math.round(ms / 16)), t0 = Date.now();
  for (let i = 1; i <= n; i++) {
    const k = ease(i / n);
    await page.mouse.move(a.x + (x - a.x) * k, a.y + (y - a.y) * k);
    const due = t0 + (ms * i) / n - Date.now();
    if (due > 0) await sleep(due);
  }
  cur = { x, y };
}
async function smoothScroll(targetY, ms = 1100) {
  await page.evaluate(([y, ms]) => new Promise((done) => {
    const y0 = scrollY, dy = Math.max(0, Math.min(y, document.documentElement.scrollHeight - innerHeight)) - y0, t0 = performance.now();
    const e = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
    const f = (now) => { const k = Math.min(1, (now - t0) / ms); scrollTo(0, y0 + dy * e(k)); k < 1 ? requestAnimationFrame(f) : done(); };
    requestAnimationFrame(f);
  }), [targetY, ms]);
}
async function rectOf(sel) {
  return page.evaluate((s) => { const e = document.querySelector(s); if (!e) return null;
    const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; }, sel);
}
async function centerOf(sel) { const r = await rectOf(sel); return r && { x: r.x + r.w / 2, y: r.y + r.h / 2 }; }
async function scrollToSel(sel, top = 70) {
  const y = await page.evaluate(([s, top]) => { const e = document.querySelector(s); return e ? e.getBoundingClientRect().top + scrollY - top : null; }, [sel, top]);
  if (y !== null) await smoothScroll(y);
}

// ---------- screencast ----------
const FR = path.join(VIDEO, ".frames");
fs.rmSync(FR, { recursive: true, force: true });
fs.mkdirSync(FR, { recursive: true });
const frames = []; // {t (epoch s), file}
const cdp = await ctx.newCDPSession(page);
let fi = 0;
cdp.on("Page.screencastFrame", async (f) => {
  const file = path.join(FR, `f${String(fi++).padStart(6, "0")}.jpg`);
  fs.writeFileSync(file, Buffer.from(f.data, "base64"));
  frames.push({ t: f.metadata.timestamp, file });
  try { await cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }); } catch {}
});
async function startCast() {
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: CSS_W * DPR, maxHeight: CSS_H * DPR, everyNthFrame: 1 });
}
async function stopCast() { await cdp.send("Page.stopScreencast"); }

// ---------- actions ----------
const cues = [];
async function doAction(beat, a, t0) {
  const log = async (sel, extra = {}) => {
    if (!a.cue) return;
    const r = sel ? await rectOf(sel) : null;
    cues.push({ beat: beat.beat_id, cue: a.cue, do: a.do, t: +((Date.now() - t0) / 1000).toFixed(3),
      rect: r && { x: r.x / CSS_W, y: r.y / CSS_H, w: r.w / CSS_W, h: r.h / CSS_H }, ...extra });
  };
  switch (a.do) {
    case "goto": await goto(a.url); break;
    case "goto_back": await goto(a.url); await page.evaluate(() => scrollTo(0, 0)); break;
    case "scroll": await smoothScroll(await page.evaluate((f) => document.documentElement.scrollHeight * f, a.to), 1600); break;
    case "flash": {
      await goto(a.url);
      await log(null, { url: a.url });
      await smoothScroll(CSS_H * 0.55, 1500);
      break;
    }
    case "click": {
      const sel = a.sel || `a:text-is("${a.text}")`;
      const loc = a.sel ? page.locator(a.sel).first() : page.getByRole("link", { name: a.text }).first();
      await loc.scrollIntoViewIfNeeded();
      const bb = await loc.boundingBox();
      await moveTo(bb.x + bb.width / 2, bb.y + bb.height / 2);
      await log(a.sel || null, a.sel ? {} : { rect_override: { x: bb.x / CSS_W, y: bb.y / CSS_H, w: bb.width / CSS_W, h: bb.height / CSS_H } });
      await sleep(180);
      const nav = a.sel ? null : page.waitForLoadState("load");
      await page.mouse.down(); await sleep(90); await page.mouse.up();
      if (nav) { await sleep(500); await nav; await page.evaluate(() => document.fonts && document.fonts.ready); await page.mouse.move(cur.x, cur.y); }
      void sel;
      break;
    }
    case "tab": {
      const c = await centerOf(`#${a.id}`);
      if (await page.evaluate(() => scrollY > 10)) await smoothScroll(0, 700);
      const c2 = (await centerOf(`#${a.id}`)) || c;
      await moveTo(c2.x, c2.y);
      await log(`#${a.id}`);
      await page.mouse.down(); await sleep(80); await page.mouse.up();
      await sleep(250);
      break;
    }
    case "preset": {
      const sel = `#presets button[data-id="${a.id}"]`;
      const y = await page.evaluate((s) => document.querySelector(s).getBoundingClientRect().top, sel);
      if (y < 60 || y > CSS_H - 120) await scrollToSel("#presets", 160);
      const c = await centerOf(sel);
      await moveTo(c.x, c.y);
      await log("#presets");
      await page.mouse.down(); await sleep(80); await page.mouse.up();
      break;
    }
    case "drag": {
      const sel = `#${a.id}`;
      const r0 = await rectOf(sel);
      if (r0.y < 60 || r0.y > CSS_H - 160) { await scrollToSel(sel, 260); }
      const r = await rectOf(sel);
      const { min, max } = await page.evaluate((s) => { const e = document.querySelector(s); return { min: +e.min, max: +e.max }; }, sel);
      const xAt = (v) => r.x + 8 + ((v - min) / (max - min)) * (r.w - 16);
      const y = r.y + r.h / 2;
      await moveTo(xAt(a.from), y, 500);
      await log(sel, { panel: await rectOf(".panel:has(#svgBox)") });
      await page.mouse.down();
      const n = 60, t1 = Date.now(), ms = 1700;
      for (let i = 1; i <= n; i++) {
        const v = a.from + (a.to - a.from) * ease(i / n);
        await page.mouse.move(xAt(v), y);
        await page.evaluate(([s, v]) => { const e = document.querySelector(s); if (Math.abs(+e.value - v) > (+e.step || 1)) {
          e.value = String(v); e.dispatchEvent(new Event("input", { bubbles: true })); } }, [sel, v]);
        const due = t1 + (ms * i) / n - Date.now();
        if (due > 0) await sleep(due);
      }
      await page.mouse.up();
      cur = { x: xAt(a.to), y };
      break;
    }
    case "select": {
      const sel = `#${a.id}`;
      const r = await rectOf(sel);
      if (r.y < 60 || r.y > CSS_H - 160) await scrollToSel(sel, 200);
      const c = await centerOf(sel);
      await moveTo(c.x, c.y);
      await page.mouse.down(); await sleep(80); await page.mouse.up();
      await page.selectOption(sel, a.value);
      await page.evaluate((s) => document.querySelector(s).dispatchEvent(new Event("change", { bubbles: true })), sel);
      await log(sel, { value: a.value });
      await page.keyboard.press("Escape").catch(() => {});
      break;
    }
    case "scroll_to": {
      await scrollToSel(a.sel, a.sel === "#svgBox" ? 120 : 70);
      await log(a.sel);
      const c = await centerOf(a.sel);
      if (c) await moveTo(Math.min(CSS_W - 60, c.x + 120), Math.min(CSS_H - 60, Math.max(80, c.y)), 600);
      break;
    }
    case "hover": {
      const r = await rectOf(a.sel);
      if (r.y < 60 || r.y > CSS_H - 120) await scrollToSel(a.sel, 300);
      const c = await centerOf(a.sel);
      await moveTo(c.x, c.y, 700);
      await log(a.sel);
      break;
    }
    default: throw new Error("unknown action " + a.do);
  }
}

// Off-camera state each UI beat starts from (the clip is cut from the beat's own clock only).
const START = {
  b14: async () => { await goto("index.html"); },
  b15: async () => {},                                         // continues from b14's click into the workbench
  b16: async () => {},
  b17: async () => {},
  b18: async () => {},
  b19: async () => { await goto("runs/report/index.html"); await page.click("#t2"); },
  b20: async () => {},
};

if (PROBE) {
  for (const [name, rel, tab] of [["landing", "index.html"], ["wb-t1", "runs/report/index.html", "t1"], ["wb-t2", "runs/report/index.html", "t2"], ["wb-t4", "runs/report/index.html", "t4"]]) {
    await goto(rel); if (tab) await page.click(`#${tab}`); await sleep(300);
    await page.screenshot({ path: path.join(VIDEO, ".frames", `probe-${name}.png`) });
  }
  console.log("probe frames in video/.frames"); await browser.close(); server.close(); process.exit(0);
}

const segs = [];
await startCast();
for (const b of uiBeats) {
  await stopCast();
  await (START[b.beat_id] || (async () => {}))();
  await sleep(250);
  await startCast();
  await sleep(150);
  const dur = durs[b.beat_id];
  if (!dur) throw new Error("no duration for " + b.beat_id);
  const t0 = Date.now();
  segs.push({ beat: b.beat_id, start: t0 / 1000, dur });
  for (const a of b.ui) {
    const due = t0 + a.at * dur * 1000 - Date.now();
    if (due > 0) await sleep(due);
    await doAction(b, a, t0);
  }
  const rest = t0 + dur * 1000 - Date.now();
  if (rest > 0) await sleep(rest); else console.log(`WARN ${b.beat_id} overran by ${(-rest / 1000).toFixed(2)}s`);
  await sleep(120);
}
await stopCast();
await sleep(300);
await browser.close();
server.close();

// ---------- cut per-beat clips ----------
// Screencast timestamps share the epoch clock; frames arrive only on change, so each frame is held
// until the next one (ffconcat durations), then resampled to a constant 30 fps.
const OUTD = path.join(VIDEO, "assets", "ui");
fs.mkdirSync(OUTD, { recursive: true });
frames.sort((a, b) => a.t - b.t);
const report = [];
for (const s of segs) {
  const end = s.start + s.dur;
  let list = frames.filter((f) => f.t >= s.start && f.t < end);
  const before = frames.filter((f) => f.t < s.start).pop();
  if (before) list = [{ ...before, t: s.start }, ...list];
  if (!list.length) throw new Error("no frames for " + s.beat);
  const lines = ["ffconcat version 1.0"];
  for (let i = 0; i < list.length; i++) {
    const t = Math.max(list[i].t, s.start), nt = i + 1 < list.length ? list[i + 1].t : end;
    lines.push(`file '${list[i].file.replace(/\\/g, "/")}'`, `duration ${Math.max(0.001, nt - t).toFixed(4)}`);
  }
  lines.push(`file '${list[list.length - 1].file.replace(/\\/g, "/")}'`);
  const cf = path.join(FR, `${s.beat}.ffconcat`);
  fs.writeFileSync(cf, lines.join("\n"));
  const out = path.join(OUTD, `${s.beat}.mp4`);
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", cf,
    "-vf", `fps=${FPS},scale=${CLIP_W}:${CLIP_H}:flags=lanczos,format=yuv420p`, "-t", s.dur.toFixed(3),
    "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-profile:v", "high", "-movflags", "+faststart", out]);
  report.push({ beat: s.beat, frames: list.length, fps_in: +(list.length / s.dur).toFixed(1), dur: s.dur });
}
fs.writeFileSync(path.join(VIDEO, "data", "ui_cues.json"), JSON.stringify({
  note: "t = seconds from the start of that beat's clip; rect = element box as a fraction of the clip (x, y, w, h)",
  clip: { w: CLIP_W, h: CLIP_H, css_w: CSS_W, css_h: CSS_H, dpr: DPR, fps: FPS }, segments: report, cues }, null, 1));
fs.rmSync(FR, { recursive: true, force: true });
console.log(JSON.stringify(report));
