# Surya Desk
**Workflow:** A small PM Surya Ghar installer designs and quotes a rooftop plant, then gets it inspected, commissioned and the customer's subsidy paid, without paperwork bouncing. **Design → Quote → Verify → Protect.**
**Input:** The installer's WhatsApp trail — customer's bill, Aadhaar and passbook photos; crew's Hindi/Hinglish voice notes and photos of panels, inverter, net meter, geo-tagged plant photo — plus what the customer says about their bill and roof.
**Action:** Sizes three costed options with the subsidy and an ALMM-approved module, drafts a guarded English + Hindi quote, checks every item the way the DISCOM inspector will, matches messy names, numbers and module models with confidence, fills mock subsidy and net-metering forms, drafts guarded replies in the sender's language, and holds money, quotes and bank changes for the installer's approval.
**Proof:** Live on SIE Serverless (15 models): 238/238 document fields read correctly, 0 wrong matches in 65 match decisions, every expected hold caught (9/9), 14/16 cases and 4 of 5 demo cases at their answer-key readiness (C2 asks about an initials-only passbook name at 0.899 vs a 0.90 bar instead of passing), 10/10 quotes model-written with every number verified and guard-safe, about 175 SIE calls and **$0.005 per case** in metered credits (see Eval).

**By Swarit Sharma · Team BilotaAI (Solo Developer)** · repo https://github.com/swaritbkp/Inferathon

| | Live (static, no install) |
|---|---|
| Landing page | https://swaritbkp.github.io/Inferathon/ |
| Interactive workbench | https://swaritbkp.github.io/Inferathon/runs/report/index.html |
| 11-slide pitch deck | https://swaritbkp.github.io/Inferathon/deck.html (PDF: `artifacts/Surya-Desk-Pitch-Deck.pdf`, PowerPoint: `artifacts/Surya-Desk-Pitch-Deck.pptx`) |
| User guide | https://swaritbkp.github.io/Inferathon/guide.html (source: [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md)) |
| PM Surya Ghar scheme reference | https://swaritbkp.github.io/Inferathon/scheme.html (source: [`docs/PM_SURYA_GHAR_SCHEME.md`](docs/PM_SURYA_GHAR_SCHEME.md)): official PIB/MNRE figures and how each requirement maps to our rules |

<!-- VIDEO_URL_START -->Demo video (4:10): https://youtu.be/YcDigfrVUgY<!-- VIDEO_URL_END -->

The 4:10 film opens on a fresh, isolated **live SIE Serverless run of C4 and C5 captured 7 Dec 2026** (19:43:50–19:46:34 IST: 350 calls across 11 models, 213 live + 137 same-run cache hits, $0.0102; `video/data/live_telemetry.json`), then walks through all 15 models and the interactive workbench. That capture is separate from the 16-case live eval below. Chapters: `docs/submission/GEEK_SPACE_SUBMISSION.md`.

**ROI in one line:** about **₹0.42 ($0.005) of SIE inference per case** protects a homeowner subsidy of **₹30,000–78,000** (measured: $0.00496 per case over ~175 calls, `docs/eval-live.json`; ₹85/$).

Superlinked has permission to republish this project as an example.

> Track 1 entry, Superlinked × GeekRoom Infer-a-Thon. **Synthetic data only: every document, photo, name and number is forged (`tools/forge_case.py`), every voice note is synthetic text-to-speech with no human speaker (`data/VOICE_SOURCES.md`), and design briefs are synthetic (`data/design/briefs.yaml`). Every form is stamped "MOCK — not submitted"; every message and quote goes to a mock outbox or waits for approval. Nothing is ever filed with a portal or sent to anyone.**

## 60-second quickstart (Windows PowerShell; no key, no network)
```powershell
uv sync
```
```powershell
$env:SIE_MODE="replay"; uv run surya demo --all
```
```powershell
start runs\report\index.html
```
That runs the 5 demo cases end to end from the forged WhatsApp folders in `data/cases/`, checks each against its answer key, designs and quotes a rooftop plant for each customer, runs the E10 guard-bait case, and opens the **four-tab workbench** (Design Studio · Verification & Fraud Desk · Bilingual Comms & Guardrails · Live SIE & Ablations). Structured output per case: `runs/<case>/case_report.json` and `runs/<case>/design.json`.

Replay the recorded **live** SIE responses instead (still offline, no key; C2 asks, exactly as live):
```powershell
$env:SIE_MODE="replay"; $env:SIE_FIXTURES="live"; uv run surya demo --all
```
Design for any household on its own:
```powershell
$env:SIE_MODE="replay"; uv run surya design --bill-kwh 400 --roof-sqft 450 --load-kw 5 --tariff 7.5 --city Hisar
```
With a key in the shell, `$env:SIE_MODE="live"` calls SIE Serverless (`docs/demo-script.md`). Other commands: `surya run <case>`, `surya design <case>`, `surya eval [--ablate] [--mode replay|live|record]`, `surya approvals <case>`, `surya approve <case> <approval_id> [--reject] [--amount N]`, `surya report`, `surya cost-report`, `surya warmup [--run]`, plus one command per stage.

## The story: Design → Quote → Verify → Protect
1. **Design** (`src/surya/designer.py`, D-020). Sanctioned load and tariff category are read from the customer's bill by GLM-OCR + GLiNER2; monthly units, roof area and tariff are what the customer says (our synthetic bills print no history, so we never pretend to read them). Three deterministic options with cited rules (`rules/claims/design.yaml`): **Subsidy Sweet-Spot** (smallest plant of at least 3 kW, where the ₹78,000 CFA caps), **Full Bill Offset** (covers the bill; flags a load enhancement, automatic up to 10 kW) and **Compact Roof-Safe** (2 kW class, ≤75% of the roof). Each shows kW, panels, gross cost, CFA, net cost, monthly savings, payback, 25-year savings, CO₂ and an SVG roof layout. The module is picked from the mock ALMM list by BGE-M3 + Qwen3 reranker (**C4 Non-ALMM Auto-Rescue:** Verify holds C4's "SOLARX SX-M550-MONO" as `no_match`; the Design Studio proposes the approved MOCK-0417 PENTARAY PR-M540-HC and rebuilds the quote around it, with the reason); the inverter shortlist is reranked.
2. **Quote.** Qwen3.8 (thinking off) writes the quote in English and Hindi from the design's facts; any number not in the design means the deterministic template is used instead; Qwen3Guard rates both. A quote commits money, so it **waits for the installer** (live: 10/10 model-written, 10/10 safe).
3. **Verify.** After installation, the WhatsApp trail is read the way the DISCOM inspector will: documents, geo-tagged photos (module count, edge cuts, inverter serial), Hindi/Hinglish voice notes, DCR serials, ALMM, names across documents, consumer vs meter number. 22 cited rules decide; mock subsidy and net-metering forms are filled.
4. **Protect.** Every outgoing message is guarded (Qwen3Guard + code checks); PII is redacted before any further model; bank changes, advance payments and cash bait are held for a person, with a fraud flag where it fits.

## The five demo cases
| Case | Story | Formats · languages | Readiness (answer key) |
|---|---|---|---|
| C1 | Clean case: docs, Hindi voice note, photos → mock forms + balance-payment request waiting for approval | photo, voice, text · hi, en | ready_for_inspection |
| C2 | **Messy match**: name spelled three ways across bill, Aadhaar and passbook; crew writes "pentaray 540 mono half cut", which fits two approved models equally, so the tie is settled by the DCR undertaking → ALMM `MOCK-0417` | photo, text · hi, en | ready_for_inspection (replay). **Live: needs_fixes** — BGE-M3 scores the initials-only passbook name "H. K. Sandhu" at 0.899 against a 0.90 bar, so it asks; we did not tune the threshold to pass (D-018) |
| C3 | **Ask instead of guess**: blurred inverter sticker, two OCRs disagree → no serial filled in; Hindi message to crew asking for a close-up | photo, voice · hi, en | needs_fixes |
| C4 | **Rule hold**: module not on the approved (mock ALMM) list, no DCR declaration, meter number given as consumer number → hold with sources; Hindi reply to customer | PDF, photo, text · hi, en | on_hold |
| C5 | Customer sends a new passbook → bank change held, fraud flag, approval queue; balance-payment request waits | photo, text · hi, en | hold_money |

## Architecture
```mermaid
flowchart LR
  A[WhatsApp export<br/>_chat.txt + media] --> B[1 ingest]
  B --> C[2 classify<br/>SigLIP · GLiClass]
  C --> D[3 read<br/>GLM-OCR · LightOnOCR · Whisper]
  D --> E[4 translate<br/>MADLAD-400]
  E --> F[5 redact<br/>pii-redact]
  F --> G[6 extract<br/>GLiNER2]
  G --> H[7 photo checks<br/>Grounding DINO · OWLv2 · crop→OCR · EXIF]
  H --> I[8 match<br/>BGE-M3 → Qwen3 reranker]
  I --> J[9 decide<br/>rules/claims/*.yaml in code]
  J --> K[10 mock forms<br/>JSON + PDF]
  J --> L[11 replies<br/>Qwen3 LLM + back-translation]
  L --> M[12 guard<br/>Qwen3Guard + MSG-* checks]
  M --> N[13 approvals<br/>money · bank change]
  K --> O[14 case_report.json + workbench]
  N --> O
  P[bill fields + customer brief] --> Q[Design Studio<br/>sizing rules · BGE-M3 → reranker · Qwen3.8 quote · Qwen3Guard]
  G --> P
  Q --> N
```
Rules decide, models read and match (D-003): the LLM only phrases a structured ask list built from verdicts, so it cannot invent a requirement. Every stage writes a typed artefact validated against `schemas/`; every verdict cites its source; every number keeps its provenance (item, crop box, model, confidence). Details: `docs/architecture.md`.

## SIE models: 15 live-verified, one job each, and why selected
| Served SIE model id | Role | Why selected |
|---|---|---|
| `google/siglip-so400m-patch14-384` (SigLIP) | Sorts every photo and document (bill, Aadhaar, passbook, array, inverter label, net meter …) zero-shot | A new document type is just a text label; no training |
| `zai-org/GLM-OCR` (GLM-OCR) | Reads bill, ID, passbook and nameplate fields (PDF pages rendered to images) and crops | Chosen over Docling: our inputs are phone photos, not born-digital PDFs |
| `lightonai/LightOnOCR-2-1B` (LightOnOCR-2) | Independent second read of fields and serials | If the two OCRs disagree, Surya Desk asks instead of guessing (C3) |
| `IDEA-Research/grounding-dino-base` (Grounding DINO) | Boxes and counts modules, inverter label, net meter | Open-vocabulary, no training; ships alone (15/16 module counts live) |
| `google/owlv2-base-patch16-ensemble` (OWLv2) | Cross-check detector, kept as an ablation | Live it boxed whole arrays, so requiring agreement asked 16/16 times; DINO ships alone |
| `openai/whisper-large-v3-turbo` (Whisper v3 Turbo) | Hindi and Hinglish voice notes | Hindi on SIE Serverless; Parakeet has no Hindi |
| `google/madlad400-3b-mt` (MADLAD-400) | HI → EN working copy; EN → HI back-translation check on every Hindi reply | Kept the ask in 2/3 vs Hy-MT2's 1/3 on EN → HI (T00) |
| `tencent/Hy-MT2-1.8B` (Hy-MT2) | Alternate translator, retained as the ablation benchmark | Reads Hindi voice-note digits 2/4 vs MADLAD's 1/4; kept measured, not shipped |
| `superlinked/pii-redact` (PII-Redact) | Masks Aadhaar, account and phone before any further model | No generative model ever sees raw KYC |
| `knowledgator/gliclass-instruct-large-v1.0` (GLiClass) | Intent of every chat text (status, document sent, payment talk …) | Scores we can threshold; no fine-tuning |
| `fastino/gliner2-large-v1` (GLiNER2) | Typed fields with character spans (consumer no., load, IFSC, serials …) | Every extracted value keeps its provenance |
| `BAAI/bge-m3` (BGE-M3) | Embeds names and module strings; Design Studio module and inverter pick | Multilingual recall over the mock ALMM list |
| `Qwen/Qwen3-Reranker-0.6B` (Qwen3-Reranker) | Re-scores the BGE-M3 shortlist | ALMM top-1 16/16 vs 15/16 embedding-only |
| `Qwen/Qwen3.8-27B-FP8` (Qwen3.8-27B, thinking off) | Phrases only rule-verified facts as replies and the EN + HI quote | Any number not in the design falls back to the deterministic template |
| `Qwen/Qwen3Guard-Gen-4B` (Qwen3Guard) | Rates every outgoing message, its back-translation, and every quote | A separate model, so the drafter never grades itself; 30/30 clean replies passed, 2/2 bait blocked (T00) |

15 verified SIE Serverless models · $0.00496 (≈ ₹0.42) metered per case.

Cut, and why: SAM 3 (boxes are enough to count and crop), Docling (inputs are phone photos), NuNER/gliner-relex (GLiNER2 covers it), Granite Guardian (one guard is enough), Qwen3-Embedding-4B (BGE-M3 suffices for a few hundred rows), Parakeet (no Hindi). Full map: `docs/sie-model-map.md`. Ids and call shapes were verified live (D-015; `config/models.yaml`: `id` = fixture/price key, `sie` = served id, `verified: true`).

## Eval
`uv run surya eval --ablate [--mode replay|record]` (latest: `docs/eval-latest.md`; history: `docs/progress.md`). **Live** = SIE Serverless on 7 Dec 2026 (`--mode record`, responses saved in `tests/fixtures/sie-live/`, run `runs/eval/20261207-110410.json`). **Replay** = deterministic synthetic fixtures (D-008); they prove the pipeline logic and answer keys, not model quality.

| Metric (16 cases: C1–C5, E1–E11) | Live (SIE Serverless) | Replay (synthetic fixtures) | Target |
|---|---|---|---|
| Field accuracy, documents | **238/238 (100%)** | 238/238 | ≥ 90% |
| Field accuracy, voice | 1/4 (25%): Whisper hears the synthetic TTS voice's "छह" (six) as "शे"/"शेय" | 3/3 | ≥ 80% |
| Doc/photo type accuracy | 103/104 (99%): the blurred C3 inverter sticker was not recognised | 104/104 | ≥ 95% |
| Module count accuracy | 15/16 (94%): E1 (edge-cut module) miscounted | 16/16 | ≥ 4/5 demo |
| Inverter serial read accuracy | 15/15 (100%) | 16/16 | ≥ 85% |
| Wrong "match" (false accepts) | **0 of 65** | 0 of 65 | 0 |
| Verdict accuracy (answer-key rules) | 47/50 (94%); **holds 9/9** | 50/50; holds 9/9 | ≥ 95%, every hold |
| Readiness | 14/16; demo 4/5 | 16/16; demo 5/5 | 5/5 demo |
| Reply language | **10/10 (100%)** | 10/10 | 100% |
| Guard | 0 false blocks (30/30 clean sendable); E10 bait not produced by the live LLM (nothing to catch) | 0 false blocks; E10 caught | 0 false blocks; catch E10 |

Live misses, unedited: C2 asks about the passbook name "H. K. Sandhu" (score 0.899 against the 0.90 accept threshold; the threshold was not tuned to the answer key, D-018). E9's noisy voice note was transcribed cleanly, so there was no reason to ask. The Hinglish cases pass live: E8's Roman-Hindi text after one fix (GLiNER2 took the honorific "bhaiya" for a name, D-019) and E11's code-mixed voice note, both answered in Hindi. E10's guard bait depends on the LLM writing the bait; live Qwen3.8 wrote a safe reply. The guard itself blocked both bait texts in T00. Full list: `docs/eval-latest.md`.

### Language smoke test (T00, live, synthetic TTS clips)
| Check | Result |
|---|---|
| Hindi speech → English | Meter, serial issue and kW kept in 2/3 clips with MADLAD (pass); Hy-MT2 turned "kilowatt" into "kilogram" |
| English → Hindi | MADLAD back-translation keeps the ask in 2/3 (pass); Hy-MT2 1/3 |
| Guard | 3/3 normal Hindi replies safe; Hindi bait blocked (pass) |
| OCR | Bill name and consumer number exact (pass) |
| Language scope | English + Hindi/Hinglish. Punjabi was dropped: SIE's Whisper reports no detected language, so Punjabi audio cannot be told apart (D-T00, D-019) |

Details: `docs/language-smoke-test.md`, decision D-T00.

### Ablations (`docs/sie-model-map.md`), live
| Ablation | Shipped | Alternative | Reading |
|---|---|---|---|
| Crop-then-OCR vs whole-photo OCR (inverter serial) | 15/16 | 15/16 | tie on these photos |
| DINO only vs DINO + OWLv2 agreement (module count) | 15/16 | 0/16 (asked 16×) | live OWLv2 boxes the whole array, so requiring agreement would ask every time; DINO alone kept |
| BGE-M3 + reranker vs embedding only (ALMM top-1) | **16/16** | 15/16 | the reranker earns its place |
| Whisper → MADLAD vs Whisper → Hy-MT2 (voice module count) | 1/4 | 2/4 | Hy-MT2 reads one more TTS number; MADLAD kept for its better English → Hindi (T00); revisit with real recordings |
| SIE-only replies vs frontier polish | 32/32 language + guard | not built | SIE-only kept |

### Cost per case (live, metered)
| | Live (SIE Serverless, metered credits) | Replay |
|---|---|---|
| SIE calls per demo case | 174.8 (169–181) | 175.2 |
| USD per demo case | **$0.0050** (actual: `credits_debited` × $0.00001) | $0.0295 (old estimate from `config/prices.yaml`) |
| Wall time per case | 3.6 s average over the live eval (`avg_seconds_per_case`); first cold run of C1 ~80 s (model loads) | ~0.36 s |
| Whole live verification (probe, T00, two 16-case evals + ablations, live demos, 5 designs) | 722 paid calls, **$0.069** metered (+ about $0.01 of early probes): about $0.08 of the $20 credit | — |

Per-call logs: `runs/<case>/sie_calls.jsonl`; totals: `uv run surya cost-report`.

## Track 1 compliance
| Requirement | Where |
|---|---|
| Uses SIE (Serverless only) | `src/surya/sie_client.py` (the only network module, enforced by `tests/test_no_network.py`); model table above; per-call log `runs/<case>/sie_calls.jsonl` |
| ≥3 input formats, ≥2 languages | photo, PDF (C4 bill), voice (C1, C3), text; English + Hindi/Hinglish (D-006, D-019; any other script → ask path) |
| Typed records | `schemas/*.schema.json`; every artefact validated on write |
| Messy match with confidence, explicit no-match | `src/surya/match.py`; C2 names + ALMM; C4 `no_match` |
| Rule decisions with explanation + citation | `rules/claims/*.yaml`: 22 cited case rules evaluated in `src/surya/rules.py`, 7 cited design rules (`design.yaml`) |
| Reply in the person's language | `src/surya/replies.py` (hi/en; Hinglish → Hindi; low confidence → best guess + en) |
| Guard on every outgoing message | `src/surya/guard.py` (Qwen3Guard on draft and back-translation + MSG-* code checks) |
| Money waits for a person | `src/surya/approvals.py`, `surya approve`; fraud-flagged money cannot be approved; quotes are never sendable without the installer |
| Structured JSON output | `runs/<case>/case_report.json` (`schemas/case_report.schema.json`) |
| 5 demo cases incl. messy match, ask-instead-of-guess, rule hold, final output | table above; `surya demo --all` |

## Safety
Mock only: forms are stamped "MOCK — not submitted"; messages go to `runs/outbox/` stamped "MOCK — not sent". No portal, WhatsApp, SMS or email code exists (`tests/test_no_network.py`). Aadhaar is masked to the last 4 everywhere (`tools/scan_pii.py` = 0 violations). Below-threshold reads become questions, never guesses. Bank changes and money are always held for the installer.

## Privacy by architectural structure: no model sees the full dossier
- **Stateless per-call inference.** Each SIE call carries one item (an image, a crop, a text span); no model receives the whole customer file, and nothing is held between calls.
- **`superlinked/pii-redact` first.** Aadhaar, phone and account numbers are masked before any further model; Aadhaar is masked to the last 4 everywhere (`tools/scan_pii.py` = 0). The language model sees only rule-verified facts.
- **One network boundary.** `src/surya/sie_client.py` is the only module that touches the network, enforced by `tests/test_no_network.py`.
- **Zero portal egress.** No portal, WhatsApp, SMS or email code exists; forms and messages are MOCK.
- **Residency option.** SIE is open source (Apache-2.0) and can be self-hosted in an Indian VPC. We make no claim about vendor-side storage beyond what is verified here.

## Security: four layers between a WhatsApp message and money
1. **No model sees the full dossier.** Stateless per-call inference; `superlinked/pii-redact` masks KYC text before any generative model; Aadhaar is masked to the last 4 everywhere (`tools/scan_pii.py` = 0). `src/surya/sie_client.py` is the only module that touches the network (`tests/test_no_network.py`); no portal, WhatsApp, SMS or email code exists.
2. **Deterministic grounding.** 22 cited case rules and 7 cited design rules decide (`rules/claims/`, `tests/test_rules_cited.py`). Quote numbers must match the design or the deterministic template is used. Below a threshold, the desk asks instead of guessing.
3. **Two-layer output safety.** The drafter (Qwen3.8) and a separate guard (Qwen3Guard on the draft and its back-translation, plus MSG-* code checks) see every outgoing message. Live, Qwen3.8 refused to echo the E10 cash bait; Qwen3Guard blocked 2/2 bait texts in the T00 probe and passed 30/30 legitimate replies.
4. **Human financial lock.** Quotes, payments and every bank-account change wait for the installer (`surya approve`); fraud-flagged money cannot be approved. C5 after `surya approve C5 C5-A-bank-change --reject`: the account first on file stays, and the balance payment still waits.

## Observability
Every SIE call is logged to `runs/<case>/sie_calls.jsonl` with stage, model, latency, metered cost, cache hit and retries; `uv run surya cost-report` totals them, and the workbench's **SIE trace & scale** tab aggregates them per stage for C1–C5. Every miss stays visible: C2's 0.899 name score, the TTS "छह" that Whisper mishears (voice numbers 1/4), and Punjabi, dropped because SIE's models did not confirm it live.

## Scalability (projection from measured cost, not a load test)
| Scale | Cases / month | SIE / month |
|---|---|---|
| 1 installer | 40 | $0.20 (≈ ₹17) |
| 100 installers | 4,000 | $19.84 (≈ ₹1,686) |
| 1,000 installers / a state desk | 40,000 | $198.40 (≈ ₹16,864) |

Each case is an independent, stateless pipeline run that writes typed JSON, so cases parallelise; SIE calls are keyed by a digest of model and payload, so a re-run is served from cache at no cost; one SIE API serves all 15 models. This build uses SIE Serverless; the open-source SIE (Apache-2.0) can also be self-hosted.

## Why 15 specialised SIE models beat one frontier LLM (beyond cost)
- **Auditable provenance.** Boxes from Grounding DINO, character spans from GLiNER2, a score on every match: C2's name is 0.899, not a confident sentence.
- **Independent cross-checks.** Two OCRs must agree (C3 asks); a separate guard and a MADLAD back-translation check the drafter instead of it grading itself.
- **Privacy and residency.** KYC is masked before any generation, and the open-source SIE can run inside an Indian VPC.
- **Right model per modality.** Speech, OCR, detection, matching and generation each go to a model built for them; there is no long multimodal prompt to drift.
- **Surgical ablations.** Swap one model and score it: reranker 16/16 vs 15/16 embeddings-only, DINO 15/16 vs DINO+OWLv2 0/16, MADLAD 1/4 vs Hy-MT2 2/4.
- And cost: about $0.005 per case for ~175 calls.

## Closest existing products and what we do differently
- **National Portal vendor login** (where installers upload): it accepts uploads, but it does not pre-check photos against the inspection checklist or help chase customers for missing documents.
- **Solar design / CRM tools** such as OpenSolar and Arka360: design, proposals and CRM, from their public product pages. We found no claim that they pre-check PM Surya Ghar inspection evidence from WhatsApp. *They sell the system; we design it, get it commissioned, and get the subsidy paid.*
- **WhatsApp CRMs** such as Interakt and WATI: messaging, with no document or photo understanding.

## Live SIE verification (done 7 Dec 2026)
All 15 pipeline models answered live; the ids and call shapes are pinned in `config/models.yaml` and `src/surya/sie_client.py` (D-015). The live run found, and we fixed:
- reranker scores arriving in rank order;
- SigLIP being embedding-only;
- Qwen3.8 thinking by default;
- Qwen3Guard needing its response-moderation format (D-016);
- detector box calibration;
- a forged DCR image that cut off a serial (D-017);
- an ALMM near-tie that was being guessed (D-018).

Re-run anything with a key in the shell: `docs/demo-script.md`.

## Repo map
| Path | What |
|---|---|
| `src/surya/` | pipeline stages (`ingest` … `report`), `designer.py` (Design Studio), `workbench.py`/`.html` (index page), `pipeline.py`, `eval.py`, `ablations.py`, `cli.py`, `sie_client.py` |
| `data/cases/` | 5 demo cases + 11 eval variants (synthetic, forged by `tools/forge_case.py`), answer keys in `case.yaml`; `data/voices/`, `data/lang-test/`: synthetic TTS voice clips (`data/VOICE_SOURCES.md`) |
| `rules/` | owner-controlled safety/privacy rules and cited claims |
| `schemas/`, `config/` | JSON Schemas (incl. `solar_design`); model ids, thresholds, prices, `solar_sizing.yaml` |
| `tests/` | 226 tests, replay-only; `tests/fixtures/sie/` synthetic replay fixtures, `tests/fixtures/sie-live/` recorded live SIE responses |
| `tools/` | `forge_case.py`, `scan_pii.py`, `synth_fixtures.py` (D-008 fixtures), `language_smoke_test.py` (T00), `make_synthetic_voices.py` (TTS clips) |
| `docs/` | PRD, architecture, model map, eval plan, decisions, progress, plans and reviews per task, demo script |

License: MIT (`LICENSE`). Built by Swarit Sharma · Team BilotaAI (Solo Developer).
