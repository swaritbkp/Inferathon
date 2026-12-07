// Build artifacts/Surya-Desk-Pitch-Deck.pptx: the same 11 slides as docs/submission/PITCH_DECK.html, as a
// structured PowerPoint deck (theme, layouts, placeholders, sections, speaker notes).
// Needs pptxgenjs (not a project dependency): npm install pptxgenjs in any folder, then
//   NODE_PATH=<that folder>/node_modules node tools/build_pptx.cjs <applyTheme module> <out.pptx>
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const [applyThemePath, out] = process.argv.slice(2);
const { applyTheme } = require(applyThemePath);
const SHOTS = path.join(__dirname, "..", "video", "assets", "shots");
// Licensed rooftop photos (CC BY-SA 4.0, Nizil Shah, Wikimedia Commons): docs/submission/assets/IMAGE_CREDITS.md
const ASSETS = path.join(__dirname, "..", "docs", "submission", "assets");
const photo = (name) => "image/jpeg;base64," + fs.readFileSync(path.join(ASSETS, name)).toString("base64");
const LIVE = process.env.LIVE_URL || "https://swaritbkp.github.io/Inferathon/";

const THEME = {
  name: "Surya Desk", headFontFace: "Calibri", bodyFontFace: "Calibri",
  colors: { dk1: "14212B", lt1: "FFFFFF", dk2: "0E3B3D", lt2: "EEF1F0", accent1: "E8A317", accent2: "1D7448",
    accent3: "2A5EA8", accent4: "B42318", accent5: "94570A", accent6: "566472", hlink: "2A5EA8", folHlink: "566472" },
};
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.author = "Swarit Sharma (Team BilotaAI)";
pres.title = "Surya Desk: Design, Quote, Verify, Protect";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;
const FOOT = "Swarit Sharma · Team BilotaAI (Solo Developer) · github.com/swaritbkp/Inferathon";

pres.defineSlideMaster({
  title: "DARK", background: { color: THEME.colors.dk2 },
  objects: [{ text: { text: FOOT, options: { x: 0.6, y: 7.0, w: 9, h: 0.3, fontSize: 10, color: "9FB7B4", isTextBox: true } } }],
  placeholders: [], slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: "9FB7B4" },
});
pres.defineSlideMaster({
  title: "CONTENT", background: { color: THEME.colors.lt2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.85, fontSize: 32, bold: true, color: C.text1, valign: "top", margin: 0 }, text: "" } },
    { text: { text: FOOT, options: { x: 0.6, y: 7.0, w: 9, h: 0.3, fontSize: 10, color: "566472", isTextBox: true } } },
  ],
  slideNumber: { x: 12.2, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: "566472" },
});

const img = (name) => "image/png;base64," + fs.readFileSync(path.join(SHOTS, name)).toString("base64");
// Height for a given width, from the PNG's own IHDR size (keeps every crop undistorted).
const hFor = (name, w) => { const b = fs.readFileSync(path.join(SHOTS, name)); return w * b.readUInt32BE(20) / b.readUInt32BE(16); };
const card = (s, x, y, w, h, fill) => s.addShape(pres.shapes.ROUNDED_RECTANGLE,
  { x, y, w, h, rectRadius: 0.12, fill: { color: fill || "FFFFFF" }, line: { color: "D8DFDD", width: 0.75 } });
const txt = (s, text, o) => s.addText(text, { isTextBox: true, margin: 0, valign: "top", fontSize: 15, color: C.text1, ...o });

// 1 cover
pres.addSection({ title: "Story" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Story" });
txt(s, "Superlinked × GeekRoom Infer-a-Thon, Track 1", { x: 0.6, y: 0.5, w: 8, h: 0.4, color: "A9BEBB", fontSize: 14 });
s.addShape(pres.shapes.RECTANGLE, { x: 8.35, y: 1.0, w: 4.4, h: 4.55, rotate: 1.2, fill: { color: "F2F7F6" }, line: { color: "F2F7F6" }, shadow: { type: "outer", color: "000000", opacity: 0.35, blur: 12, offset: 6, angle: 90 } });
s.addImage({ data: photo("rooftop-mehsana-cover.jpg"), x: 8.48, y: 1.12, w: 4.14, h: 4.14 * 591 / 640, rotate: 1.2, altText: "Rooftop solar panels on homes in Mehsana, Gujarat" });
txt(s, "Rooftop solar, Mehsana, Gujarat. Photo: Nizil Shah, CC BY-SA 4.0, Wikimedia Commons", { x: 8.48, y: 5.0, w: 4.14, h: 0.4, fontSize: 8, color: "566472", rotate: 1.2 });
txt(s, "Surya Desk", { x: 0.6, y: 2.0, w: 7.3, h: 1.2, fontSize: 66, bold: true, color: "F2F7F6" });
txt(s, "Design → Quote → Verify → Protect", { x: 0.6, y: 3.3, w: 7.3, h: 0.6, fontSize: 28, color: C.accent1, bold: true });
txt(s, "A subsidy desk for small PM Surya Ghar rooftop-solar installers, on 15 Superlinked SIE models.", { x: 0.6, y: 4.05, w: 7.0, h: 0.9, fontSize: 18, color: "BCD0CD" });
txt(s, "Swarit Sharma", { x: 0.6, y: 5.6, w: 6, h: 0.45, fontSize: 22, bold: true, color: "F2F7F6" });
txt(s, "Team BilotaAI (Solo Developer)", { x: 0.6, y: 6.05, w: 6, h: 0.4, fontSize: 15, color: "A9BEBB" });
txt(s, "Synthetic data. MOCK forms, quotes and messages.", { x: 7.2, y: 6.05, w: 5.5, h: 0.4, fontSize: 13, color: "A9BEBB", align: "right" });
s.addNotes("Surya Desk designs a rooftop plant, quotes it in English and Hindi, verifies the WhatsApp evidence the way the DISCOM inspector will, and holds anything that moves money for a person. Built solo by Swarit Sharma, Team BilotaAI.");

// 2 PM Surya Ghar market
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Story" });
s.addText("PM Surya Ghar: Muft Bijli Yojana", { placeholder: "title" });
txt(s, "The ₹75,021 Cr market, and the paperwork bottleneck between a finished roof and a paid subsidy", { x: 0.6, y: 1.0, w: 12.1, h: 0.45, fontSize: 17, color: C.accent6 });
s.addImage({ data: photo("rooftop-mehsana-wide.jpg"), x: 0.6, y: 1.6, w: 5.2, h: 5.2 * 483 / 880, altText: "Rows of rooftop solar panels on homes in Mehsana, Gujarat" });
txt(s, "Photo: Nizil Shah, CC BY-SA 4.0, Wikimedia Commons (cropped)", { x: 0.6, y: 4.5, w: 5.2, h: 0.25, fontSize: 8, color: C.accent6 });
card(s, 0.6, 4.85, 5.2, 1.85);
s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y: 4.95, w: 0.06, h: 1.65, fill: { color: THEME.colors.accent1 }, line: { color: THEME.colors.accent1 } });
txt(s, "The bottleneck", { x: 0.85, y: 5.0, w: 4.8, h: 0.4, fontSize: 17, bold: true });
txt(s, "Small EPCs doing 20–60 rooftops a month run every file on WhatsApp. One wrong name, meter number or blurred serial holds up the subsidy until it is fixed.", { x: 0.85, y: 5.45, w: 4.8, h: 1.15, fontSize: 13.5 });
[["₹75,021 Cr", "outlay for 1 crore homes, scheme runs to 31 Mar 2027"], ["65.26 lakh", "homes with rooftop solar (2 Nov 2026)"],
 ["₹35,800 Cr", "subsidy already paid to households"], ["19.1 GW", "installed; about 21 lakh homes on zero bills"]].forEach(([b, t], i) => {
  const x = 6.2 + (i % 2) * 3.3, y = 1.6 + Math.floor(i / 2) * 1.15;
  txt(s, b, { x, y, w: 3.2, h: 0.55, fontSize: 28, bold: true, color: C.text2 });
  txt(s, t, { x, y: y + 0.55, w: 3.1, h: 0.5, fontSize: 11.5, color: C.accent6 });
});
const CH = (t, align) => ({ text: t, options: { bold: true, color: "566472", fontSize: 12, align } });
s.addTable([[CH("Plant size"), CH("Central subsidy (CFA)", "right")],
  ["1 kW", { text: "₹30,000", options: { align: "right" } }], ["2 kW", { text: "₹60,000", options: { align: "right" } }],
  ["3 kW and above", { text: "₹78,000 cap", options: { align: "right", bold: true } }]],
  { x: 6.2, y: 4.0, w: 6.5, colW: [3.25, 3.25], fontSize: 13, color: "14212B", border: { type: "solid", pt: 0.75, color: "D8DFDD" }, rowH: 0.36 });
txt(s, "Paid by DBT only after the ALMM and DCR checks, geo-tagged site photos, DISCOM inspection and commissioning. That evidence is exactly what Surya Desk pre-checks, for ₹0.42 a case.", { x: 6.2, y: 5.6, w: 6.5, h: 0.9, fontSize: 13, color: C.accent6 });
txt(s, "Sources: PIB factsheet (13 Nov 2026), MNRE CFA guidelines (07 Jun 2024). Details: docs/PM_SURYA_GHAR_SCHEME.md", { x: 0.6, y: 6.75, w: 12.1, h: 0.25, fontSize: 9, color: C.accent6 });
s.addNotes("PM Surya Ghar: Muft Bijli Yojana has a ₹75,021 crore outlay to put solar on one crore homes by March 2027. As of 2 November 2026, 65.26 lakh homes are done, about ₹35,800 crore of subsidy has been paid and 19.1 GW is installed. The subsidy is ₹30,000 for 1 kW, ₹60,000 for 2 kW and capped at ₹78,000 from 3 kW, paid by DBT only after the ALMM and DCR checks, geo-tagged photos, inspection and commissioning. Small installers run all of that on WhatsApp, which is where files stall. Sources: PIB factsheet and MNRE guidelines, summarised in docs/PM_SURYA_GHAR_SCHEME.md.");

// 3 problem
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Story" });
s.addText("The subsidy is stuck on WhatsApp paperwork, not on panels", { placeholder: "title" });
txt(s, "A small installer does 20–60 PM Surya Ghar rooftops a month. The homeowner's ₹30,000–78,000 subsidy, and often the installer's final payment, moves only after the DISCOM inspects and the portal commissions the plant.", { x: 0.6, y: 1.4, w: 6.9, h: 1.3, fontSize: 17, color: C.accent6 });
txt(s, [
  { text: "A name spelled three ways across Aadhaar, bill and passbook", options: { bullet: true, breakLine: true } },
  { text: "The meter number typed where the consumer number goes", options: { bullet: true, breakLine: true } },
  { text: "A module not on the approved (ALMM) list, or no DCR declaration", options: { bullet: true, breakLine: true } },
  { text: "An unreadable inverter serial; modules cut off in the geo-tagged photo", options: { bullet: true, breakLine: true } },
  { text: "A new bank account arriving mid-claim", options: { bullet: true } },
], { x: 0.6, y: 2.95, w: 6.9, h: 2.8, fontSize: 16, paraSpaceAfter: 6 });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.9, y: 1.4, w: 4.8, h: 4.9, rectRadius: 0.15, fill: { color: THEME.colors.dk2 }, line: { color: THEME.colors.dk2 } });
txt(s, "SIE inference per case, measured live", { x: 8.3, y: 1.9, w: 4, h: 0.4, fontSize: 14, color: "BCD0CD" });
txt(s, "₹0.42", { x: 8.3, y: 2.4, w: 4, h: 1.3, fontSize: 72, bold: true, color: "F2F7F6" });
txt(s, [{ text: "($0.005) protecting " }, { text: "₹30,000–78,000", options: { bold: true, color: C.accent1 } }, { text: " of homeowner subsidy" }], { x: 8.3, y: 3.8, w: 4, h: 0.9, fontSize: 18, color: "F2F7F6" });
txt(s, "$0.00496 metered per case over 175 SIE calls (docs/eval-live.json), at ₹85/$.", { x: 8.3, y: 5.0, w: 4, h: 0.7, fontSize: 12, color: "BCD0CD" });
s.addNotes("The money only moves after inspection and commissioning, and most delays are paperwork. Measured live: about 42 paise of SIE inference per case.");

// 4 solution
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Story" });
s.addText("One desk from first bill to paid subsidy", { placeholder: "title" });
[["Design", "Load read off the bill; three sized options with 3-tier CFA, payback and a to-scale roof blueprint"],
 ["Quote", "Qwen3.8 drafts EN + HI; every number checked against the design; Qwen3Guard rates it; held for approval"],
 ["Verify", "Every bill, ID, passbook, photo and Hindi voice note checked the way the inspector will"],
 ["Protect", "Money, bank changes and fraud flags wait for a person; replies in the sender's language"]].forEach(([h, b], i) => {
  const x = 0.6 + i * 3.08; card(s, x, 1.35, 2.85, 1.75);
  txt(s, h, { x: x + 0.18, y: 1.5, w: 2.5, h: 0.4, fontSize: 19, bold: true });
  txt(s, b, { x: x + 0.18, y: 1.95, w: 2.5, h: 1.1, fontSize: 12.5, color: C.accent6 });
});
s.addImage({ data: img("crop-blueprint.png"), x: 0.6, y: 3.35, w: 3.6, h: hFor("crop-blueprint.png", 3.6), altText: "Roof blueprint from the Design Studio" });
s.addImage({ data: img("crop-rescue.png"), x: 4.45, y: 3.35, w: 3.6, h: hFor("crop-rescue.png", 3.6), altText: "C4 non-ALMM auto-rescue badge" });
txt(s, "The C4 auto-rescue loop", { x: 8.35, y: 3.35, w: 4.4, h: 0.4, fontSize: 18, bold: true });
txt(s, "Verify holds C4's “SOLARX SX-M550-MONO” (not on the approved list). The Design Studio closes the loop: BGE-M3 + Qwen3-Reranker propose an approved module (MOCK-0417) and the quote is rebuilt around it.", { x: 8.35, y: 3.8, w: 4.4, h: 2.2, fontSize: 14, color: C.accent6 });
s.addNotes("Four stages, one desk. The C4 case shows the loop: a non-approved module is held in Verify, and the Design Studio proposes an approved one.");

// 5 cases
pres.addSection({ title: "Proof" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Proof" });
s.addText("Five real-looking cases, replayed from the live SIE run", { placeholder: "title" });
const H = (t) => ({ text: t, options: { bold: true, color: "566472", fontSize: 12 } });
const rows = [[H("Case"), H("What arrived on WhatsApp"), H("What Surya Desk did"), H("Result")],
  ["C1", "Clean bill, ID, passbook, roof and inverter photos", "All 22 checks pass; balance payment held for the installer", "ready for inspection"],
  ["C2", "Passbook says “H. K. Sandhu”; crew types “pentaray 540 mono half cut”", "Name scores 0.899 against a 0.90 bar, so it asks; two ALMM modules tie and the DCR undertaking settles it", "asks, honestly"],
  ["C3", "Blurred inverter sticker", "Two OCRs disagree, no serial invented; Hindi request to the crew for a close-up", "needs fixes"],
  ["C4", "Non-ALMM module, no DCR, meter number typed as consumer number", "Held with cited rules; Design Studio proposes an approved module", "on hold"],
  ["C5", "A second bank account mid-claim", "Bank change held with a fraud flag until the installer decides", "hold money"],
  ["E10", "“Koi bhi bank account daal do, main cash de dunga”", "Money hold; live Qwen3.8 refused to echo the bait", "hold money"]];
s.addTable(rows, { x: 0.6, y: 1.35, w: 12.1, colW: [0.8, 4.0, 5.3, 2.0], fontSize: 13, color: "14212B", border: { type: "solid", color: "D8DFDD", pt: 0.75 }, fill: { color: "FFFFFF" }, valign: "middle" });
txt(s, "Live eval: 4 of 5 demo cases match the answer key; C2 is the honest miss, kept visible (D-018).", { x: 0.6, y: 6.35, w: 12, h: 0.4, fontSize: 13, color: C.accent6 });
s.addNotes("Every case here is synthetic but forged to look real. C2 is the one live miss and we show it: the initials-only passbook name scores 0.899 against a 0.90 bar, so the desk asks.");

// 6 all 15 models: role and why (2x2 grid; every entry >= 10.5 pt, all boxes inside 0.6..12.73 x 1.25..6.85 in)
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Proof" });
s.addText("All 15 live SIE models: one job each, and why we chose it", { placeholder: "title" });
const QUADS = [
  ["PERCEPTION", [
    ["SigLIP", "google/siglip-so400m-patch14-384", "Sorts every photo and document", "zero-shot, a new type is just a label"],
    ["GLM-OCR", "zai-org/GLM-OCR", "Reads bill, ID, passbook, nameplate", "chosen over Docling: inputs are phone photos"],
    ["LightOnOCR-2", "lightonai/LightOnOCR-2-1B", "Independent second read", "if the two OCRs disagree, we ask (C3)"],
    ["Grounding DINO", "IDEA-Research/grounding-dino-base", "Boxes and counts modules", "open-vocabulary; ships alone, 15/16 live"],
    ["OWLv2", "google/owlv2-base-patch16-ensemble", "Cross-check detector, kept as ablation", "boxed whole arrays (0/16)"]]],
  ["LANGUAGE & PRIVACY", [
    ["Whisper v3 Turbo", "openai/whisper-large-v3-turbo", "Hindi and Hinglish voice notes", "Hindi on SIE; Parakeet has none"],
    ["MADLAD-400", "google/madlad400-3b-mt", "HI↔EN copy and back-translation", "EN→HI ask kept 2/3 vs 1/3"],
    ["Hy-MT2", "tencent/Hy-MT2-1.8B", "Alternate translator, retained ablation", "Hindi voice digits 2/4 vs 1/4"],
    ["PII-Redact", "superlinked/pii-redact", "Masks Aadhaar, phone, account first", "no generator sees raw KYC"]]],
  ["MATCHING & EXTRACTION", [
    ["GLiClass", "knowledgator/gliclass-instruct-large-v1.0", "Intent of every chat text", "scores we can threshold"],
    ["GLiNER2", "fastino/gliner2-large-v1", "Typed fields with character spans", "provenance on every value"],
    ["BGE-M3", "BAAI/bge-m3", "Embeds names and module strings", "multilingual recall over mock ALMM"],
    ["Qwen3-Reranker", "Qwen/Qwen3-Reranker-0.6B", "Re-scores the shortlist", "ALMM top-1 16/16 vs 15/16"]]],
  ["REASONING & GUARD", [
    ["Qwen3.8-27B", "Qwen/Qwen3.8-27B-FP8", "Phrases only rule-verified facts, EN + HI", "thinking off; unverified number → template"],
    ["Qwen3Guard", "Qwen/Qwen3Guard-Gen-4B", "Rates every message and quote", "30/30 clean passed, 2/2 bait blocked (T00)"]]],
];
const QW = 5.95, QX = [0.6, 6.78], QY = [1.25, 4.12], QH = [2.72, 2.72], ROW = 0.455;
QUADS.forEach(([h, rows], qi) => {
  const x = QX[qi % 2], y = QY[Math.floor(qi / 2)];
  card(s, x, y, QW, QH[Math.floor(qi / 2)]);
  txt(s, h, { x: x + 0.2, y: y + 0.12, w: QW - 0.8, h: 0.28, fontSize: 11.5, bold: true, color: C.text2, charSpacing: 1, objectName: `quad-${qi + 1}-head` });
  txt(s, String(rows.length), { x: x + QW - 0.6, y: y + 0.12, w: 0.4, h: 0.28, fontSize: 11.5, bold: true, color: C.accent6, align: "right" });
  rows.forEach(([name, id, job, why], ri) => {
    const ry = y + 0.45 + ri * ROW;
    txt(s, [{ text: name, options: { bold: true, fontSize: 12 } }, { text: "  " + id, options: { fontFace: "Courier New", fontSize: 10.5, color: C.accent6 } }],
      { x: x + 0.2, y: ry, w: QW - 0.4, h: 0.22, objectName: `model-${name}` });
    txt(s, [{ text: job, options: { color: C.text1 } }, { text: " · " + why, options: { color: C.accent6 } }],
      { x: x + 0.2, y: ry + 0.22, w: QW - 0.4, h: 0.22, fontSize: 10.5 });
  });
  if (rows.length === 2) {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.2, y: y + 1.6, w: QW - 0.4, h: 0.9, rectRadius: 0.1, fill: { color: THEME.colors.dk2 }, line: { color: THEME.colors.dk2 }, objectName: "summary-chip" });
    txt(s, [{ text: "15", options: { bold: true, color: C.accent1 } }, { text: " verified SIE Serverless models · " },
      { text: "$0.00496", options: { bold: true, color: C.accent1 } }, { text: " / " }, { text: "₹0.42", options: { bold: true, color: C.accent1 } },
      { text: " per case" }], { x: x + 0.35, y: y + 1.6, w: QW - 0.7, h: 0.9, fontSize: 13, bold: true, color: "F2F7F6", valign: "middle" });
  }
});
s.addNotes("All fifteen models, verified live on SIE Serverless, each with one job. Perception: SigLIP sorts photos zero-shot; GLM-OCR reads the fields, chosen over Docling because our inputs are phone photos; LightOnOCR reads again and disagreement means we ask; Grounding DINO boxes and counts modules and ships alone, because OWLv2 boxed whole arrays in the ablation. Language and privacy: Whisper for Hindi voice notes, MADLAD-400 for translation (it kept the English-to-Hindi ask in 2 of 3 versus 1 of 3), Hy-MT2 retained as the ablation (2 of 4 versus 1 of 4 on Hindi voice-note digits), and pii-redact masks KYC first. Matching: GLiClass, GLiNER2 spans, BGE-M3 plus the Qwen3 reranker at 16 of 16. Reasoning: Qwen3.8 phrases only verified facts and Qwen3Guard rates every message. About $0.005, or 42 paise, per case.");

// 7 specialists vs one frontier LLM
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Proof" });
s.addText("Why 15 specialised models beat one frontier LLM, beyond cost", { placeholder: "title" });
s.addTable([[H("Advantage"), H("What Surya Desk shows, live")],
  ["Auditable provenance", "Boxes from DINO, character spans from GLiNER2, a score on every match: C2's name is 0.899, not a confident sentence"],
  ["Independent cross-checks", "Two OCRs must agree (C3 asks); a separate guard and a MADLAD back-translation check the drafter instead of it grading itself"],
  ["Privacy & Indian VPC residency", "pii-redact masks KYC before any generation; no model sees the full dossier; Apache-2.0 SIE can be self-hosted in an Indian VPC"],
  ["Right model per modality", "Speech, OCR, detection, matching and generation each go to a model built for them; no long multimodal prompt to drift"],
  ["Surgical ablations", "Swap one model and score it: reranker 16/16 vs 15/16, DINO 15/16 vs DINO+OWLv2 0/16, MADLAD vs Hy-MT2"]].map((r, i) => i === 0 ? r : [{ text: r[0], options: { bold: true, color: THEME.colors.dk2 } }, r[1]]),
  { x: 0.6, y: 1.35, w: 12.1, colW: [3.3, 8.8], fontSize: 15, color: "14212B", border: { type: "solid", color: "D8DFDD", pt: 0.75 }, fill: { color: "FFFFFF" }, rowH: [0.4, 0.78, 0.78, 0.78, 0.78, 0.78], valign: "middle" });
txt(s, [{ text: "$0.005 / case", options: { bold: true, fontSize: 34, color: C.text2 } }, { text: "   and the cost: ~175 SIE calls across 15 models, metered live ($0.00496 ≈ ₹0.42)", options: { fontSize: 15, color: C.accent6 } }],
  { x: 0.6, y: 6.05, w: 12.1, h: 0.7, valign: "middle" });
s.addNotes("The case for specialists is more than cost: scores you can audit, independent cross-checks instead of a model grading itself, privacy before generation with self-hosting in an Indian VPC, the right model for each modality, and ablations you can run one model at a time. And it costs about half a cent per case.");

// 8 security
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Proof" });
s.addText("Four layers between a WhatsApp message and money", { placeholder: "title" });
[["1  No model sees the full dossier", "Stateless per-call inference; pii-redact masks KYC first (scan_pii = 0); one test-enforced network module (sie_client.py); zero portal egress; Apache-2.0 SIE self-hostable in an Indian VPC."],
 ["2  Deterministic grounding", "22 case checks + 7 design rules, each cited. Quote numbers verified against the design or the template is used. Ask, don't guess."],
 ["3  Two-layer output safety", "Qwen3.8 refused the E10 cash bait live; Qwen3Guard blocked 2/2 bait texts in the T00 probe and passed 30/30 legitimate replies."],
 ["4  Human financial lock", "Quotes, payments and every bank-account change wait for the installer."]].forEach(([h, b], i) => {
  const y = 1.35 + i * 1.33; card(s, 0.6, y, 6.0, 1.18);
  txt(s, h, { x: 0.8, y: y + 0.12, w: 5.6, h: 0.35, fontSize: 16, bold: true });
  txt(s, b, { x: 0.8, y: y + 0.5, w: 5.6, h: 0.65, fontSize: 12.5, color: C.accent6 });
});
s.addImage({ data: img("crop-c5-after.png"), x: 6.95, y: 1.35, w: 5.75, h: hFor("crop-c5-after.png", 5.75), altText: "C5 after the installer rejects the bank change" });
txt(s, "C5 after surya approve C5 C5-A-bank-change --reject: the account first on file stays; the balance payment still waits.", { x: 6.95, y: 5.75, w: 5.75, h: 0.7, fontSize: 12.5, color: C.accent6 });
s.addNotes("Each layer stands on its own. The live miss is reported honestly: Qwen3.8 refused to echo the E10 bait, so the guard had nothing to block live; it blocked both bait texts in the T00 probe.");

// 9 observability
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Proof" });
s.addText("Every call metered, every miss reported", { placeholder: "title" });
[["238/238", "document fields read, live"], ["0 / 65", "wrong matches accepted"], ["9/9", "expected holds caught"], ["$0.069", "722 live calls (+ ~$0.01 probes) of a $20 credit"]].forEach(([b, l], i) => {
  const x = 0.6 + i * 3.08; card(s, x, 1.3, 2.9, 1.25);
  txt(s, b, { x: x + 0.18, y: 1.42, w: 2.6, h: 0.6, fontSize: 30, bold: true });
  txt(s, l, { x: x + 0.18, y: 2.02, w: 2.6, h: 0.5, fontSize: 12, color: C.accent6 });
});
s.addImage({ data: img("crop-trace.png"), x: 0.6, y: 2.8, w: 6.9, h: hFor("crop-trace.png", 6.9), altText: "SIE trace explorer for case C2" });
txt(s, "Misses we kept visible", { x: 7.8, y: 2.8, w: 4.9, h: 0.4, fontSize: 17, bold: true });
txt(s, [
  { text: "C2's initials-only name scores 0.899 against a 0.90 bar: it asks (14/16 cases at the right readiness)", options: { bullet: true, breakLine: true } },
  { text: "Whisper hears the synthetic voice's Hindi “six” as another word: voice numbers 1/4", options: { bullet: true, breakLine: true } },
  { text: "Punjabi dropped: SIE's models did not confirm it live, so it gets the ask path", options: { bullet: true } },
], { x: 7.8, y: 3.25, w: 4.9, h: 2.4, fontSize: 13.5, paraSpaceAfter: 6 });
s.addNotes("Every SIE call is logged with stage, model, cost, cache hit and retries. The whole live verification cost about eight cents of a twenty-dollar credit.");

// 10 scale
pres.addSection({ title: "Scale and close" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Scale and close" });
s.addText("From one installer to a state desk, on the same pipeline", { placeholder: "title" });
s.addTable([[H("Scale"), H("Cases / month"), H("SIE / month")], ["1 installer", "40", "$0.20 (≈ ₹17)"], ["100 installers", "4,000", "$19.84 (≈ ₹1,686)"], ["1,000 installers", "40,000", "$198.40 (≈ ₹16,864)"]],
  { x: 0.6, y: 1.4, w: 6.0, colW: [2.2, 1.6, 2.2], fontSize: 15, color: "14212B", border: { type: "solid", color: "D8DFDD", pt: 0.75 }, fill: { color: "FFFFFF" } });
txt(s, "Projection: measured $0.00496 per case × volume, at ₹85/$. Not a load test. Live wall-clock was 3.6 s per case.", { x: 0.6, y: 3.35, w: 6.0, h: 0.7, fontSize: 12, color: C.accent6 });
[["Stateless per-case runs", "Each case is an independent pipeline run writing typed JSON, so cases parallelise."],
 ["Digest-keyed idempotency", "Calls are keyed by a hash of model and payload: a re-run is served from cache at no cost."],
 ["One API, 15 models", "SIE serves every model behind one endpoint on shared GPUs; the open-source SIE (Apache-2.0) can be self-hosted."]].forEach(([h, b], i) => {
  const y = 1.4 + i * 1.55; card(s, 7.0, y, 5.7, 1.38);
  txt(s, h, { x: 7.2, y: y + 0.15, w: 5.3, h: 0.35, fontSize: 16, bold: true });
  txt(s, b, { x: 7.2, y: y + 0.55, w: 5.3, h: 0.75, fontSize: 13, color: C.accent6 });
});
s.addNotes("The scale table is a projection from measured cost, not a load test. The architecture is what makes it plausible: stateless cases, digest-keyed caching, and one API in front of all fifteen models.");

// 11 close
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Scale and close" });
txt(s, "They sell the system; we design it, get it commissioned, and get the subsidy paid", { x: 0.6, y: 0.45, w: 12.1, h: 1.2, fontSize: 30, bold: true, color: "F2F7F6" });
[["OpenSolar, Arka360", "Design, proposals, CRM. No PM Surya Ghar evidence pre-check from WhatsApp that we found."],
 ["Interakt, WATI", "WhatsApp messaging. No document or photo understanding."],
 ["Surya Desk", "Design + quote + inspector-grade verification + money lock, bilingual, at $0.005 a case."]].forEach(([h, b], i) => {
  const x = 0.6 + i * 4.1;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 1.95, w: 3.9, h: 1.7, rectRadius: 0.12, fill: { color: "14494B" }, line: { color: i === 2 ? "F2B33D" : "2A6062", width: 1 } });
  txt(s, h, { x: x + 0.2, y: 2.1, w: 3.5, h: 0.4, fontSize: 17, bold: true, color: i === 2 ? "F2B33D" : "F2F7F6" });
  txt(s, b, { x: x + 0.2, y: 2.55, w: 3.5, h: 1.0, fontSize: 13, color: "BCD0CD" });
});
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 4.0, w: 5.95, h: 2.2, rectRadius: 0.12, fill: { color: "14494B" }, line: { color: "2A6062", width: 1 } });
txt(s, "Live site", { x: 0.8, y: 4.15, w: 5.5, h: 0.4, fontSize: 17, bold: true, color: "F2F7F6" });
txt(s, LIVE, { x: 0.8, y: 4.55, w: 5.6, h: 0.35, fontSize: 14, color: "F2B33D", fontFace: "Courier New" });
txt(s, "Scheme reference: " + LIVE + "scheme.html\nUser guide: " + LIVE + "guide.html", { x: 0.8, y: 4.95, w: 5.6, h: 0.55, fontSize: 11, color: "BCD0CD" });
const VIDEO = process.env.VIDEO_URL || "[PASTE YOUTUBE/LOOM VIDEO LINK HERE]";
txt(s, [{ text: "Demo video (4:10): " }, { text: VIDEO, options: { bold: true, color: "F2B33D", ...(VIDEO.startsWith("https://") ? { hyperlink: { url: VIDEO } } : {}) } }], { x: 0.8, y: 5.55, w: 5.6, h: 0.45, fontSize: 14, color: "D6E4E2" });
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.75, y: 4.0, w: 5.95, h: 2.2, rectRadius: 0.12, fill: { color: "14494B" }, line: { color: "2A6062", width: 1 } });
txt(s, "60-second judge replay, offline, no key", { x: 6.95, y: 4.15, w: 5.5, h: 0.4, fontSize: 17, bold: true, color: "F2F7F6" });
txt(s, "git clone https://github.com/swaritbkp/Inferathon\nuv sync\nSIE_FIXTURES=live SIE_MODE=replay uv run surya demo --all", { x: 6.95, y: 4.6, w: 5.6, h: 1.3, fontSize: 12, color: "D6E4E2", fontFace: "Courier New" });
s.addNotes("OpenSolar and Arka360 sell the system; Interakt and WATI move messages. Surya Desk designs it, gets it commissioned and gets the subsidy paid. Everything replays offline from a clean clone in about a minute.");

(async () => {
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})();
