// Real 1920-px (1440 CSS px at 4/3 scale) captures of the Surya Desk workbench (runs/report/index.html).
// Usage: node capture.mjs <puppeteer-core dir> <chrome.exe> <report html> <out dir>
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import path from "node:path";

const [pptrDir, chrome, report, out] = process.argv.slice(2);
const require = createRequire(path.join(pptrDir, "package.json"));
const puppeteer = require(pptrDir);
const url = pathToFileURL(report).href;

const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ["--no-sandbox"] });
const page = await browser.newPage();
await page.setViewport({ width: 1440, height: 810, deviceScaleFactor: 4 / 3 });
await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "dark" }]);

async function open(tab) {
  await page.goto(url, { waitUntil: "load" });
  await page.click(`#${tab}`);
  await page.evaluate(() => document.fonts && document.fonts.ready);
  await new Promise((r) => setTimeout(r, 400));
}
async function full(name) {
  await page.screenshot({ path: path.join(out, `${name}.png`), fullPage: true });
  const h = await page.evaluate(() => document.documentElement.scrollHeight);
  console.log(name, h);
}
async function setRange(id, v) {
  await page.evaluate((id, v) => {
    const e = document.getElementById(id);
    e.value = String(v);
    e.dispatchEvent(new Event("input", { bubbles: true }));
    e.dispatchEvent(new Event("change", { bubbles: true }));
  }, id, v);
  await new Promise((r) => setTimeout(r, 150));
}
async function pickCase(c) {
  await page.select("#caseSel", c);
  await new Promise((r) => setTimeout(r, 250));
}

await open("t1");
await pickCase("C1");
await full("t1-c1");
await pickCase("C5");
await full("t1-c5");
// Live what-if: a big bill on a small roof and a 3 kW sanctioned load
await pickCase("C1");
await setRange("kwh", 900);
await setRange("roof", 300);
await setRange("load", 3);
await full("t1-whatif");

for (const t of ["t2", "t3", "t4"]) { await open(t); await full(t); }
await browser.close();
