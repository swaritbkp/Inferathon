// Real 1920-px (1440 CSS px at 4/3 scale) captures of the Surya Desk workbench (runs/report/index.html):
// full tabs (for the video) and element crops (for the video and the pitch deck).
// Usage: node capture.mjs <puppeteer-core dir> <chrome.exe> <report html> <out dir>
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
import path from "node:path";

const [pptrDir, chrome, report, out] = process.argv.slice(2);
const require = createRequire(path.join(pptrDir, "package.json"));
const puppeteer = require(pptrDir);
const url = pathToFileURL(report).href;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ["--no-sandbox"] });
const page = await browser.newPage();
await page.setViewport({ width: 1440, height: 810, deviceScaleFactor: 4 / 3 });
await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "dark" }]);

async function open(tab) {
  await page.goto(url, { waitUntil: "load" });
  await page.click(`#${tab}`);
  await page.evaluate(() => document.fonts && document.fonts.ready);
  await wait(300);
}
async function full(name) {
  await page.screenshot({ path: path.join(out, `${name}.png`), fullPage: true });
  console.log(name, await page.evaluate(() => document.documentElement.scrollHeight));
}
async function crop(name, selector) {
  const h = await page.$(selector);
  if (!h) { console.log("missing", selector); return; }
  await h.screenshot({ path: path.join(out, `crop-${name}.png`) });
  console.log("crop", name);
}
async function setRange(id, v) {
  await page.evaluate((id, v) => {
    const e = document.getElementById(id);
    e.value = String(v);
    e.dispatchEvent(new Event("input", { bubbles: true }));
  }, id, v);
  await wait(150);
}
async function pickCase(c) {
  await page.select("#caseSel", c);
  await wait(250);
}
const parentPanel = (id) => `.panel:has(#${id})`;

await open("t1");
await pickCase("C1");
await full("t1-c1");
await crop("kpis", "#kpis");
await crop("options", parentPanel("opts"));
await crop("blueprint", parentPanel("svgBox"));
await crop("finance", parentPanel("tiers"));
await pickCase("C5");
await full("t1-c5");
await crop("quote", parentPanel("quote"));
await pickCase("C4");
await full("t1-c4");
await crop("inputs-c4", parentPanel("caseSel"));
await crop("rescue", "#rescue .rescue");
// live what-if: a big bill on a small roof and a 3 kW sanctioned load
await pickCase("C1");
await setRange("kwh", 900);
await setRange("roof", 300);
await setRange("load", 3);
await full("t1-whatif");
await crop("options-whatif", parentPanel("opts"));

await open("t2");
await full("t2");
await crop("cases", "#cards");
await crop("c2", "#c2box");
await crop("c5-before", "#c5box");
await page.click('#c5box .seg button[data-v="after"]');
await wait(200);
await crop("c5-after", "#c5box");
await full("t2-after");

await open("t3");
await full("t3");
await crop("stack", parentPanel("stack"));
await crop("comms", "#comms");

await open("t4");
await full("t4");
await crop("trace", parentPanel("trace"));
await crop("econ", parentPanel("econ"));
await crop("abl", parentPanel("abl"));
await browser.close();
