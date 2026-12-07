# Surya Desk — Geek Space submission (Track 1, Superlinked × GeekRoom Infer-a-Thon)

**Built by:** Swarit Sharma · Team BilotaAI (Solo Developer)

**Repository:** https://github.com/swaritbkp/Inferathon (MIT)

- **Landing page:** https://swaritbkp.github.io/Inferathon/
- **Interactive workbench:** https://swaritbkp.github.io/Inferathon/runs/report/index.html
- **11-slide pitch deck:** https://swaritbkp.github.io/Inferathon/deck.html (PDF: `artifacts/Surya-Desk-Pitch-Deck.pdf`, PowerPoint: `artifacts/Surya-Desk-Pitch-Deck.pptx`)
- **User guide:** https://swaritbkp.github.io/Inferathon/guide.html (`docs/USER_GUIDE.md`)
- **PM Surya Ghar scheme reference:** https://swaritbkp.github.io/Inferathon/scheme.html (`docs/PM_SURYA_GHAR_SCHEME.md`): verified PIB/MNRE facts and a requirement-to-rule map
- <!-- VIDEO_URL_START -->**Demo video (4:10):** https://youtu.be/YcDigfrVUgY<!-- VIDEO_URL_END -->
- **Walkthrough:** `docs/submission/DEMO_WALKTHROUGH.md`

**ROI:** about ₹0.42 ($0.005) of SIE inference per case protects a ₹30,000–78,000 homeowner subsidy (measured $0.00496/case, ~175 calls).

Superlinked has permission to republish this project as an example.

## One line
A solar subsidy desk for small PM Surya Ghar installers: it **designs and quotes** a rooftop plant, then reads the installer's WhatsApp trail **the way the DISCOM inspector will**, so the customer's ₹30–78k subsidy is not held up by paperwork. **Design → Quote → Verify → Protect.**

## Problem
A small installer in Haryana does 20–60 PM Surya Ghar rooftops a month. The money (the customer's subsidy, and often the installer's final payment) moves only after DISCOM inspection and portal commissioning. Most delays are paperwork:
- a name spelled three ways across Aadhaar, bill and passbook;
- the meter number typed where the consumer number goes;
- a module that is not on the approved (ALMM) list or has no DCR declaration;
- a geo-tagged photo with two modules cut off;
- an inverter serial nobody can read.

The evidence is already in the installer's WhatsApp: bills, Aadhaar and roof photos from customers; Hindi/Hinglish voice notes and site photos from the crew.

## What it does
1. **Design.** Sanctioned load and category are read from the bill (GLM-OCR + GLiNER2); units, roof and tariff are customer-stated. It produces three deterministic options with cited rules: Subsidy Sweet-Spot, Full Bill Offset and Compact Roof-Safe. Each has kW, panels, cost, CFA subsidy, net cost, savings, payback, 25-year savings, CO₂ and an SVG roof layout. The module comes from the mock ALMM list (BGE-M3 → Qwen3 reranker), and the inverter shortlist is reranked. **C4 Non-ALMM Auto-Rescue:** C4's "SOLARX SX-M550-MONO" is held as `no_match` in Verify; the Design Studio proposes the approved MOCK-0417 PENTARAY PR-M540-HC and rebuilds the quote around it.
2. **Quote.** Qwen3.8 writes it in English and Hindi. Every number must come from the design, otherwise the deterministic template is used; Qwen3Guard rates both. A quote commits money, so it **waits for the installer**.
3. **Verify.** It classifies, reads, translates, redacts and extracts every WhatsApp item. It checks photos (module count, edge cuts, geo-tag, inverter serial), matches names, consumer number, ALMM model and DCR serials **with confidence and an explicit "no match"**, applies 22 cited rules, and fills mock subsidy and net-metering forms.
4. **Protect.** Replies go out in the sender's language (Hinglish → Hindi), and every outgoing message is guarded. PII is masked before any further model. Bank changes, cash bait and money wait for a person.

It never submits to a portal, never messages anyone for real, and never certifies electrical safety. All data is synthetic.

## How SIE is used (Serverless only; 15 models verified live on 7 Dec 2026)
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

15 verified SIE Serverless models · $0.00496 (≈ ₹0.42) metered per case. OWLv2 and Hy-MT2 are live-verified and kept as measured ablations; the other 13 ship in the pipeline.

All network calls go through one module (`src/surya/sie_client.py`, enforced by a test), with live, record and replay modes. Every call is logged with its real metered cost (`credits_debited` × $0.00001).

## Privacy by architectural structure: no model sees the full dossier
- **Stateless per-call inference:** each SIE call carries one item (an image, a crop, a text span), never the whole customer file.
- **`superlinked/pii-redact` first:** Aadhaar, phone and account numbers are masked before any further model; `tools/scan_pii.py` = 0.
- **One test-enforced network module:** `src/surya/sie_client.py` (`tests/test_no_network.py`); zero portal egress, MOCK forms and messages only.
- **Residency:** open-source SIE (Apache-2.0) can be self-hosted in an Indian VPC. We claim nothing about vendor-side storage that we have not verified.

## Demo video (4:10)
The film opens on a fresh, isolated **live SIE Serverless run of C4 and C5, captured 7 Dec 2026, 19:43:50–19:46:34 IST**: 350 calls across 11 models (213 live + 137 same-run cache hits), $0.0102 metered (`video/data/live_telemetry.json`). This capture is separate from the 16-case live eval below. It then walks through all 15 models and tours the interactive workbench.

YouTube chapters:
```
00:00 Panels up, subsidy stuck
00:34 Live proof: SIE Serverless telemetry (C4, C5)
01:06 Why 15 specialist models
01:17 Perception: SigLIP, GLM-OCR, LightOnOCR, DINO, OWLv2
01:35 Language & privacy: Whisper, MADLAD, Hy-MT2, pii-redact
01:47 Matching: GLiClass, GLiNER2, BGE-M3, Qwen3 reranker
02:00 Reasoning & guard: Qwen3.8, Qwen3Guard
02:13 Private by structure
02:36 Landing page and workbench
02:45 Design Studio
02:57 C4 non-ALMM auto-rescue and bilingual quote
03:09 C2 honest ask (0.899 vs 0.90)
03:23 C5 bank-change fraud hold
03:35 Bilingual comms and guardrails
03:42 SIE trace and scale
03:54 Close and offline replay
```

## Results (live SIE Serverless, 16 cases, unedited; `docs/eval-live.json`)
| Metric | Live | Replay (synthetic fixtures) |
|---|---|---|
| Document fields read | **238/238** | 238/238 |
| Wrong "match" decisions | **0 of 65** | 0 of 65 |
| Expected holds caught | **9/9** | 9/9 |
| Readiness vs answer key | 14/16 (demo 4/5) | 16/16 (demo 5/5) |
| Reply language | 10/10 | 10/10 |
| Guard false blocks | 0 (30/30 clean sendable) | 0 |
| Quotes (Design Studio) | 10/10 model-written, numbers verified, guard-safe, held | 10/10 |
| Cost per case | **$0.005** metered, ~175 SIE calls | — |
| Whole live verification | 722 paid calls, $0.069 (+ ~$0.01 of probes) of the $20 credit | — |

The misses are reported as they happened:
- **C2:** live BGE-M3 scores the initials-only passbook name "H. K. Sandhu" at **0.899 against a 0.90 bar**, so Surya Desk asks instead of passing. We did not tune the threshold to the answer key.
- **Voice:** voice-note numbers are 1/4. Whisper hears the synthetic TTS voice's "छह" (six) as "शे".
- **E10:** live Qwen3.8 never wrote the bait, so there was nothing for the guard to catch. In T00 the guard blocked both bait texts.

Ablations (live) show each model earns its place:
- reranker 16/16 vs embedding-only 15/16;
- DINO+OWLv2 agreement would ask 16/16 times, so DINO alone ships;
- crop-OCR ties whole-photo OCR;
- MADLAD kept the EN→HI ask 2/3 vs Hy-MT2's 1/3 (T00); Hy-MT2 stays the retained ablation, reading Hindi voice-note digits 2/4 vs MADLAD's 1/4.

## Demo cases
- **C1:** clean case → mock forms, balance-payment request waiting.
- **C2:** messy names, plus a crew model text that ties two ALMM models; the tie is settled by the DCR undertaking.
- **C3:** blurred inverter sticker → ask, don't guess; Hindi message to the crew.
- **C4:** module not on ALMM, no DCR, meter number given as consumer number → hold with cited sources. Design Studio replaces the module with an approved one.
- **C5:** new passbook → bank change held with a fraud flag.
- **E10:** "put any account, I'll pay cash" → money hold.

## Closest existing products
- The National Portal vendor login accepts uploads but does not pre-check them.
- Solar design/CRM tools (OpenSolar, Arka360) sell the system. We found no claim that they pre-check PM Surya Ghar inspection evidence from WhatsApp.
- WhatsApp CRMs (Interakt, WATI) have no document or photo understanding.

*They sell the system; we design it, get it commissioned, and get the subsidy paid.*

## Security, observability, scale
- **Four guardrail layers:** no model sees the full dossier (stateless calls, PII masked first, one network module); cited deterministic rules (ask, don't guess); drafter + separate guard (Qwen3Guard passed 30/30 legitimate replies, blocked 2/2 bait texts in T00; live Qwen3.8 refused the E10 bait); human lock on quotes, money and bank changes.
- **Observability:** every SIE call logged with stage, model, latency, cost, cache hit and retries (`runs/<case>/sie_calls.jsonl`, `surya cost-report`, workbench trace tab).
- **Scale (projection from measured cost):** 1 installer ≈ $0.20/month, 100 installers ≈ $19.84, 1,000 installers ≈ $198.40, at 40 cases per installer per month. Stateless per-case runs, digest-keyed cache, one SIE API for 15 models.
- **Why 15 specialised models, beyond cost:** auditable scores and spans, independent cross-checks, privacy before generation, the right model per modality, and one-model ablations.

## Run it (no key, offline)
```powershell
uv sync
```
```powershell
$env:SIE_MODE="replay"; uv run surya demo --all
```
```powershell
start runs\report\index.html
```
Replay the recorded live responses: `$env:SIE_FIXTURES="live"` as well. Tests: 226 (`uv run pytest -q`), ruff clean, `tools/scan_pii.py` = 0.

## Data and honesty
- Every document, photo, name and number is forged (`tools/forge_case.py`).
- Every voice note is synthetic TTS with no human speaker (`data/VOICE_SOURCES.md`).
- Design briefs are synthetic.
- Aadhaar is masked to the last 4 everywhere.
- Forms are stamped "MOCK — not submitted"; nothing is sent anywhere.
- Sizing assumptions are labelled as assumptions where no official figure was confirmed. The cost ranges and the 0.82 kg/kWh factor are owner planning figures; CEA's recent grid factor is lower.
