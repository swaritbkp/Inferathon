# Surya Desk
**Workflow:** A small PM Surya Ghar installer gets rooftop solar inspected, commissioned and the customer's subsidy paid, without paperwork bouncing.
**Input:** The installer's WhatsApp trail — customer's bill, Aadhaar and passbook photos; crew's Hindi voice notes and photos of panels, inverter, net meter, geo-tagged plant photo.
**Action:** Reads and checks every item the way the DISCOM inspector will, matches messy names, numbers and module models with confidence, fills mock subsidy and net-metering forms, drafts guarded replies in the sender's language, and holds money and bank changes for approval.
**Proof:** 5 of 5 demo cases (16 of 16 with eval variants) match their answer keys; 100% field accuracy (238/238 document fields, replay); 0 wrong matches in 65 match decisions; ~175 SIE calls and ~$0.03 per case on SIE Serverless (estimated, replay; live: [LIVE SIE RUN PENDING]) (see Eval).

Superlinked has permission to republish this project as an example.

> Track 1 entry, Superlinked × GeekRoom Infer-a-Thon. **Synthetic data only. Every form is stamped "MOCK — not submitted"; every message goes to a mock outbox. Nothing is ever filed with a portal or sent to anyone.**

## Run it (Windows PowerShell; no key needed)
```powershell
uv sync
```
```powershell
$env:SIE_MODE="replay"; uv run surya demo --all
```
```powershell
start runs\report\index.html
```
`surya demo --all` runs all 5 demo cases end to end from the forged WhatsApp folders in `data/cases/`, checks each case's readiness against its answer key, and writes the static HTML report (`runs/report/`) plus `runs/<case>/case_report.json`, the final structured output.

Other commands: `surya run <case>`, `surya eval [--ablate] [--mode replay|live|record]`, `surya approvals <case>`, `surya approve <case> <approval_id> [--reject] [--amount N]`, `surya report`, `surya cost-report`, `surya warmup [--run]`, plus one command per stage (`ingest`, `classify`, `ocr`, `translate`, `redact`, `extract`, `photo-check`, `voice`, `match`, `decide`, `forms`).

## The five demo cases
| Case | Story | Formats · languages | Readiness |
|---|---|---|---|
| C1 | Clean case: docs, Hindi voice note, photos → mock forms + balance-payment request waiting for approval | photo, voice, text · hi, en | ready_for_inspection |
| C2 | **Messy match**: name spelled three ways across bill, Aadhaar and passbook; crew writes "pentaray 540 mono half cut" → ALMM `MOCK-0417` with confidence and explanation | photo, text · hi, en | ready_for_inspection |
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
  K --> O[14 case_report.json + HTML]
  N --> O
```
Rules decide, models read and match (D-003): the LLM only phrases a structured ask list built from verdicts, so it cannot invent a requirement. Every stage writes a typed artefact validated against `schemas/`; every verdict cites its source; every number keeps its provenance (item, crop box, model, confidence). Details: `docs/architecture.md`.

## SIE models (Serverless only; one job each)
| Key | Model | Job |
|---|---|---|
| `image_classifier` | SigLIP | photo/document type (bill, Aadhaar, passbook, array, inverter label, net meter, selfie with plant …) |
| `text_classifier` | GLiClass instruct large | intent of texts (status, document sent, payment talk …) |
| `ocr` / `ocr_fallback` | GLM-OCR / LightOnOCR | English fields on documents and crops; disagreement between the two = ask, not guess |
| `asr` | Whisper large-v3-turbo | Hindi voice notes; language ID routes Punjabi to the ask path |
| `translator` | MADLAD-400 3B (Hy-MT2 1.8B as `translator_alt`) | hi → en working copy; back-translation check on Hindi replies |
| `pii` | superlinked/pii-redact | mask Aadhaar, account, phone before any further model |
| `extractor` | GLiNER2 | typed fields with spans (consumer no., load, IFSC, serials …) |
| `detector` (+ `detector_alt`) | Grounding DINO (+ OWLv2) | module boxes and count, inverter label, net meter |
| `embedder` + `reranker` | BGE-M3 + Qwen3 reranker | module model → mock ALMM list; name variants |
| `guard` | Qwen3Guard-Gen-4B | every outgoing message (and its English back-translation) |
| `llm` | Qwen3 (27B) | phrase the structured asks politely in the recipient's language |

Cut, and why: SAM 3 (boxes are enough to count and crop), Docling (inputs are phone photos), NuNER/gliner-relex (GLiNER2 covers it), Granite Guardian (one guard is enough), Qwen3-Embedding-4B (BGE-M3 suffices for a few hundred rows), Parakeet (no Hindi). Full map: `docs/sie-model-map.md`. Model ids are provisional until the live T0 probe (`config/models.yaml`, `verified: false`).

## Eval
`uv run surya eval --ablate` (latest: `docs/eval-latest.md`; history: `docs/progress.md`). **Replay numbers run on deterministic synthetic replay fixtures (D-008). They prove the pipeline logic and the answer keys, not model quality.** Live numbers: [LIVE SIE RUN PENDING].

| Metric (16 cases: C1–C5, E1–E11) | Replay | Live | Target |
|---|---|---|---|
| Field accuracy, documents | 238/238 (100%) | [LIVE SIE RUN PENDING] | ≥ 90% |
| Field accuracy, voice | 2/2 (100%) | [LIVE SIE RUN PENDING] | ≥ 80% |
| Doc/photo type accuracy | 104/104 (100%) | [LIVE SIE RUN PENDING] | ≥ 95% |
| Module count accuracy | 16/16 (100%) | [LIVE SIE RUN PENDING] | ≥ 4/5 demo |
| Inverter serial read accuracy | 16/16 (100%) | [LIVE SIE RUN PENDING] | ≥ 85% |
| Wrong "match" (false accepts) | 0 of 65 | [LIVE SIE RUN PENDING] | 0 |
| Verdict accuracy (answer-key rules) | 50/50 (100%); holds 9/9 | [LIVE SIE RUN PENDING] | ≥ 95%, every hold |
| Readiness | 16/16 (demo 5/5) | [LIVE SIE RUN PENDING] | 5/5 demo |
| Reply language | 10/10 (100%) | [LIVE SIE RUN PENDING] | 100% |
| Guard | 0 false blocks (33/33 clean sendable); E10 bait caught | [LIVE SIE RUN PENDING] | 0 false blocks; catch E10 |

### Ablations (`docs/sie-model-map.md`)
| Ablation | Shipped | Alternative | Status |
|---|---|---|---|
| Crop-then-OCR vs whole-photo OCR (serial read) | 16/16 | [LIVE SIE RUN PENDING] | pending live |
| DINO only vs DINO + OWLv2 agreement (count) | 16/16 | [LIVE SIE RUN PENDING] (1/1 recorded) | partial |
| BGE-M3 + reranker vs embedding only (ALMM top-1) | 16/16 | 15/16 | measured (replay fixtures) |
| Whisper → MADLAD vs Whisper → Hy-MT2 (voice field) | 2/2 | [LIVE SIE RUN PENDING] | pending live |
| SIE-only replies vs frontier polish | 35/35 language + guard | not built | SIE-only kept |

An alternative with no recorded calls is reported as pending; nothing is estimated or invented.

### Cost per case
| | Replay (estimated from `config/prices.yaml`) | Live |
|---|---|---|
| SIE calls per demo case | ~175 (172–179) | [LIVE SIE RUN PENDING] |
| USD per demo case | ~$0.0295 (estimated) | [LIVE SIE RUN PENDING] |
| Seconds per case | ~0.36 s (replay, no network) | [LIVE SIE RUN PENDING] |

Regenerate with `uv run surya cost-report`.

## Track 1 compliance
| Requirement | Where |
|---|---|
| Uses SIE (Serverless only) | `src/surya/sie_client.py` (the only network module, enforced by `tests/test_no_network.py`); model table above; per-call log `runs/<case>/sie_calls.jsonl` |
| ≥3 input formats, ≥2 languages | photo, PDF (C4 bill), voice (C1, C3), text; Hindi + English (Punjabi detected → ask path, D-006) |
| Typed records | `schemas/*.schema.json`; every artefact validated on write |
| Messy match with confidence, explicit no-match | `src/surya/match.py`; C2 names + ALMM; C4 `no_match` |
| Rule decisions with explanation + citation | `rules/claims/*.yaml` (22 cited rules) evaluated in `src/surya/rules.py` |
| Reply in the person's language | `src/surya/replies.py` (hi/en; pa writer gets hi + en; low confidence → best guess + en) |
| Guard on every outgoing message | `src/surya/guard.py` (Qwen3Guard on draft and back-translation + MSG-* code checks) |
| Money waits for a person | `src/surya/approvals.py`, `surya approve`; fraud-flagged money cannot be approved |
| Structured JSON output | `runs/<case>/case_report.json` (`schemas/case_report.schema.json`) |
| 5 demo cases incl. messy match, ask-instead-of-guess, rule hold, final output | table above; `surya demo --all` |

## Safety
Mock only: forms are stamped "MOCK — not submitted"; messages go to `runs/outbox/` stamped "MOCK — not sent". No portal, WhatsApp, SMS or email code exists (`tests/test_no_network.py`). Aadhaar is masked to the last 4 everywhere (`tools/scan_pii.py` = 0 violations). Below-threshold reads become questions, never guesses. Bank changes and money are always held for the installer.

## Closest existing products and what we do differently
- **National Portal vendor login** (where installers upload): it accepts uploads, but it does not pre-check photos against the inspection checklist or help chase customers for missing documents.
- **Solar design / CRM tools** such as OpenSolar and Arka360 (claims to be verified): design, proposals and CRM. We found no claim that they pre-check PM Surya Ghar inspection evidence from WhatsApp. *They sell the system; we get it commissioned and the subsidy paid.*
- **WhatsApp CRMs** such as Interakt and WATI: messaging, with no document or photo understanding.

## Tonight: live SIE run (owner)
Put `SIE_API_KEY` in the shell only, never in a file. The SDK call shapes for OCR, ASR, translation, image classification, detection, guard and redaction are implemented from the installed `sie-sdk` 0.11.6 types but **not yet verified live** (T0). The first `record` run confirms them or fails loudly in `src/surya/sie_client.py`. Commands: `docs/demo-script.md`.

## Repo map
| Path | What |
|---|---|
| `src/surya/` | pipeline stages (`ingest` … `report`), `pipeline.py`, `eval.py`, `ablations.py`, `cli.py`, `sie_client.py` |
| `data/cases/` | 5 demo cases + 11 eval variants (synthetic, forged by `tools/forge_case.py`), answer keys in `case.yaml` |
| `rules/` | owner-controlled safety/privacy rules and cited claims |
| `schemas/`, `config/` | JSON Schemas; model ids, thresholds, prices |
| `tests/` | 171 tests, replay-only; `tests/fixtures/sie/` replay fixtures |
| `tools/` | `forge_case.py`, `scan_pii.py`, `synth_fixtures.py` (D-008 fixtures), `language_smoke_test.py` (T00) |
| `docs/` | PRD, architecture, model map, eval plan, decisions, progress, plans and reviews per task, demo script |

License: MIT (`LICENSE`).
