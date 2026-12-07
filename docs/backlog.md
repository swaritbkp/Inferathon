# Backlog (top to bottom). Tick `[x]` only with a passing test + eval line in progress.md.

## Milestones (IST) — deadline Sun 7 Dec 2026 (no time published; submit by afternoon). Side track to NiveshVaani (D-007)
- **Fri 5 Dec**: owner runs T00 + T0 on his laptop (SIE key in shell, record fixtures); agents: T1–T8 on fixtures (C1, C2 green)
- **Sat 6 Dec** (owner's other deadlines): agents T9–T18 on replay fixtures (C3–C5 green); owner records ~8 Hindi voice notes and picks site photos
- **Sun 7 Dec morning**: T19 HTML report, T20 eval, live run, T22 README, T23 video, public repo (MIT) and submit
- Cut order if late: upload bundle → second OCR → balance-payment request → photo ablations

## Tasks
- [ ] **T00 Language smoke test — BLOCKED (needs owner: SIE_API_KEY in the shell, live mode)** — follow `docs/language-smoke-test.md`: 3 Hindi clips, 3 replies, guard bait, one bill, one Punjabi clip for language ID; Whisper turbo, Hy-MT2 vs MADLAD, GLM-OCR, Qwen3Guard. Write D-T00. **Languages: Hindi + English only (D-006); Punjabi is detected and gets the ask path.** *(Blocked: `SIE_API_KEY` is empty in `.env`; proceeding in `SIE_MODE=replay` per D-008.)*
- [ ] **T0 SIE probe — BLOCKED (needs owner: SIE_API_KEY in the environment, live mode)** — for each key in `config/models.yaml`: confirm serverless availability and exact id, find the SDK call shape for OCR/ASR/translate/image-classify/detect/guard, record one fixture each, note latency and cost. (Language quality is T00; T0 covers the remaining models.) Fill `config/prices.yaml` with the owner. *(Blocked: `SIE_API_KEY` is empty in `.env`; proceeding in `SIE_MODE=replay` per D-008.)*
- [x] **T1 Skeleton + forge** — `uv` project, Typer CLI (`surya ingest|run|eval|demo|warmup|cost-report`), `tools/forge_case.py` for C1 from `case.yaml`, `tools/scan_pii.py`, `data/reference/almm_mock.csv`.
- [x] **T2 Ingest** — parse WhatsApp export (`_chat.txt` + media; handle Android and iOS date formats) → `items.json`; roles from a `contacts.yaml` per case.
- [x] **T3 Classify** — SigLIP labels for images (incl. "photo of a screen"), GLiClass for text; thresholds; negative test with an irrelevant photo.
- [x] **T4 OCR documents** — GLM-OCR on bill/Aadhaar/passbook; fallback trigger; store markdown + conf.
- [x] **T5 Translate + language ID** — to English with the translator D-T00 picked (Hy-MT2 or MADLAD); Punjabi or unknown language → tag it and send to the ask path; language tag per item (script detection: Gurmukhi/Devanagari/Latin + model); keep original.
- [x] **T6 PII redaction** — mask before any non-SIE call; unit test that no 12-digit Aadhaar-like or full account number survives.
- [x] **T7 Extract fields** — GLiNER2 schema per doc type; normalise consumer no., IFSC, load kW, category; provenance spans.
- [x] **T8 C2 forged** — messy names case; doc pipeline green on C1+C2.
- [x] **T9 Photo: array** — Grounding DINO "solar panel" boxes → count, edge-cut flag; blur score; geo overlay OCR + EXIF; distance to site.
- [x] **T10 Photo: inverter & meter** — detect label/meter → crop → OCR serial/meter no.; second OCR on disagreement; selfie-with-plant presence (SigLIP).
- [x] **T11 Voice notes** — Whisper → translator per D-T00 → GLiNER2 (module count, serials spoken, status); Hindi only; a Punjabi clip is not transcribed for facts, it triggers a polite ask for the detail in Hindi, English or a photo.
- [x] **T12 Matching** — names (use the English name line on each document; Devanagari → Latin where needed, token sort, initials) + bge-m3; consumer vs meter no.; ALMM via bge-m3 top-20 → reranker; serial sets; decisions match/ask/no_match with explanation.
- [x] **T13 C3, C4, C5 forged** — all 5 demo cases + E1–E10 variants.
- [x] **T14 Rules engine** — load `rules/claims/*.yaml`, evaluate in code, verdicts with reason codes + source; readiness roll-up; `depends_on` for incremental re-check.
- [x] **T15 Mock forms** — subsidy application + net-metering application JSON + PDF stamped "MOCK — not submitted"; `missing` and `blocking_verdicts` lists.
- [x] **T16 Replies** — build ask list from verdicts → Qwen3 drafts in recipient's language → back-translate → `drafts.json`.
- [ ] **T17 Guard** — Qwen3Guard + MSG-* rule checks; blocked drafts not sendable; E10 bait caught.
- [ ] **T18 Approvals** — queue for bank-account change (fraud flag) and the installer's balance-payment request to the customer; approve/reject recorded in `approvals.json`.
- [ ] **T19 HTML case report** (D-007) — `surya report` writes one static HTML page per case plus an index: traffic lights, reasons with sources, provenance (item, crop, model, confidence), mock forms, drafted replies with guard verdicts, approval queue; approve/reject via CLI (`surya approve <case> <id>`); cost per case.
- [ ] **T20 Eval harness** — `surya eval`, metrics table, cost/latency report.
- [ ] **T21 Ablations** — the 5 in `docs/sie-model-map.md`; numbers into README.
- [ ] **T22 README top + submission docs** — four lines, architecture image, model table with cuts, eval table, competition line.
- [ ] **T23 Demo script + warm-up + recording checklist** — see `docs/demo-and-submission.md`.

## Should (only if all above are green)
- [ ] S1 Incremental re-check when a new photo arrives (live demo moment: crew resends close-up → C3 turns green).
- [ ] S2 One-click "evidence pack" PDF per case.
- [ ] S3 Hindi UI labels.
- [ ] S4 Streamlit view over the same JSON (only if the HTML report is done).
- [ ] S5 15-day defect clock (news-reported rule, label "reported").
- [ ] S6 Real public ALMM list instead of the mock (counts as "hooked up to something real").

## Cut (record reason in decisions.md when moving here)
