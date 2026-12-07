// Export docs/submission/PITCH_DECK.html to a 1280x720-per-page PDF and per-slide PNGs for QA.
// Usage: node tools/deck_pdf.mjs <puppeteer-core dir> <chrome.exe> <deck.html> <out.pdf> [png dir]
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import path from "node:path";

const [pptrDir, chrome, deck, outPdf, pngDir] = process.argv.slice(2);
const require = createRequire(path.join(pptrDir, "package.json"));
const puppeteer = require(pptrDir);
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ["--no-sandbox"] });
const page = await browser.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
await page.setViewport({ width: 1280, height: 720, deviceScaleFactor: 1 });
await page.goto(pathToFileURL(deck).href, { waitUntil: "load" });
const n = await page.$$eval(".slide", (s) => s.length);
const overflow = await page.$$eval(".slide", (slides) => slides.map((s, i) => {
  s.classList.add("on");
  const r = s.getBoundingClientRect(); const bad = [];
  s.querySelectorAll("*").forEach((e) => { const b = e.getBoundingClientRect();
    if (b.width && (b.bottom > r.bottom + 1 || b.right > r.right + 1)) bad.push(`${e.tagName}.${e.className}`); });
  s.classList.remove("on");
  return bad.length ? `slide ${i + 1}: ${bad.slice(0, 4).join(", ")}` : null;
}).filter(Boolean));
if (pngDir) {
  for (let i = 0; i < n; i++) {
    await page.evaluate((k) => document.querySelectorAll(".slide").forEach((s, j) => s.classList.toggle("on", j === k)), i);
    await page.screenshot({ path: path.join(pngDir, `slide-${i + 1}.png`) });
  }
}
await page.pdf({ path: outPdf, width: "1280px", height: "720px", printBackground: true, preferCSSPageSize: true });
console.log(JSON.stringify({ slides: n, overflow, errors }));
await browser.close();
