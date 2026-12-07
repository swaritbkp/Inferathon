# AGENTS.md — Surya Desk (source of truth for every agent and every tool)

Working name: **Surya Desk** — a solar subsidy desk for small rooftop-solar installers. Rename freely in `docs/decisions.md`.

## Mission
A small installer in Haryana, Punjab or another Hindi-speaking state does 20–60 PM Surya Ghar rooftops a month. The money (the customer's ₹30–78k subsidy, and often the installer's final payment) only moves once the DISCOM inspects and the portal commissions the plant. Most delays are paperwork: a name spelled three ways across Aadhaar, bill and passbook; the meter number typed where the consumer number goes; a module that isn't on the approved list or has no DCR declaration; a geo-tagged photo where two modules are cut off; an inverter serial nobody can read; a DCR undertaking whose serials don't match the panels on the roof.

The evidence already exists — in the installer's WhatsApp: customers send bill, Aadhaar and roof photos; the crew sends Hindi voice notes and photos of panels, inverter and net meter.

**Surya Desk** reads that WhatsApp trail and, per customer:
1. sorts every incoming item (document, site photo, voice note, text) and reads it (OCR, speech-to-text, translation);
2. extracts typed fields (consumer number, sanctioned load, category, names, IFSC, module make/model/serials, inverter serial, meter number);
3. checks each site photo the way the inspector will: all modules visible and counted, geo-tag overlay present and plausible, inverter nameplate and serial legible, net meter present and its number matching the bill;
4. matches messy text to reference lists with a confidence score (module model → mock ALMM list; names across documents; consumer number vs meter number) and says **no match** rather than guess;
5. applies cited rules (`rules/claims/`) to give a readiness verdict per check with reason codes;
6. fills a **mock** subsidy application and net-metering form (pre-filled PDF + JSON, stamped "MOCK — not submitted");
7. drafts replies in the sender's language (English or Hindi; Hinglish gets Hindi) — "resend a close-up of the inverter sticker", "please send the passbook page with your name" — each one checked by a guard model;
8. holds anything that commits money or looks like fraud (bank account change, advance payment) for the installer's approval;

It never submits to a government portal, never messages anyone for real, never certifies electrical safety.

## Hackathon frame (Track 1 must-haves) — full text in `docs/hackathon-rules.md`
- Uses SIE meaningfully, **Serverless only** (owner's decision). Each model earns its place (`docs/sie-model-map.md`).
- ≥3 input formats (photo, PDF, voice, text) and ≥2 languages: **English + Hindi/Hinglish only, the languages SIE's models confirm live** (`docs/language-smoke-test.md`, D-006, D-019). Any other script is never translated; it gets the ask path.
- Typed structured records; messy matching with confidence and explicit no-match; rule-based decisions with explanation; replies in the person's language; guard on every outgoing message; money waits for a person; structured JSON output.
- Demo: 5 cases, 3 formats, 2 languages, one messy match, one ask-instead-of-guess, one rule hold, final output.
- README opens with four lines: **Workflow, Input, Action, Proof** (template: `templates/readme-top.md`).
- Name the closest existing product and what we do that it doesn't (`docs/prd.md` → Competition).

## Pipeline in one breath
`ingest WhatsApp export → classify item → read (OCR / ASR) → translate → redact PII → extract fields → check photos (detect, count, read serials, geo-tag) → match (names, consumer no., ALMM model, serials) → apply rules → fill mock forms → draft replies → guard → approval queue → case report JSON`.
Each stage writes a typed artefact (`schemas/`). Details: `docs/architecture.md`.

## Stack (change only via `docs/decisions.md`)
- Python **3.12+** (sie-sdk needs ≥3.12), `uv`. Package `src/surya/`, CLI `surya` (Typer).
- SIE: `sie-sdk` via `src/surya/sie_client.py` only; Serverless; modes live/replay/record (`rules/sie-usage.md`).
- UI: **static HTML case report first** (D-007): index of cases → one page per case (inputs, checks with traffic lights and reasons, mock forms, drafted replies with guard verdicts, approval queue). Streamlit only as a stretch.
- PDFs: reportlab (mock forms). Images: Pillow, piexif (EXIF GPS/time).
- Data: JSON files under `data/` and `runs/`. No database.
- Tests: pytest (+ `-m e2e` for live SIE). Lint: ruff.
- Optional frontier LLM only on PII-redacted text, for reply polishing. Pipeline must pass the demo with SIE models alone.

## How to work
- Follow `loops/sdlc-loop.md`; unattended: `loops/autonomous-run.md`. One backlog item at a time (`docs/backlog.md`).
- Schema and failing test before code. Run against `data/cases/` and score with `docs/eval-plan.md`.
- Log each loop in `docs/progress.md`; decisions in `docs/decisions.md`; blockers in `docs/open-questions.md`.
- Domain facts come from `docs/domain-pm-surya-ghar.md` and `rules/claims/`. If you need a fact that isn't there, add an open question; never invent a rule.

## Hard rules (read `rules/` in full)
- No live submission anywhere; outbound is mock only (`rules/no-live-submission.md`).
- Synthetic data only; Aadhaar masked to last 4 everywhere (`rules/data-privacy.md`).
- Every check cites a source (`rules/rule-sourcing.md`).
- No guessing below threshold; ask or mark `needs_human`.
- Guard on every outgoing message; money and bank-detail changes go to the approval queue (`rules/safety.md`).
- SIE key only from the environment; never in a file, log or chat.
- Never skip, weaken or delete a test. Never edit `rules/` (owner only).

## Definition of done (project)
All items in `docs/demo-and-submission.md` ticked; eval table and cost-per-case in README; `uv run surya demo --all` runs all 5 cases from a clean clone (replay mode with no key; live mode with a key).
