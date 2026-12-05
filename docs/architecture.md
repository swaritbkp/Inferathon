# Architecture

```
data/cases/<id>/whatsapp/_chat.txt + media
        │
   [1 ingest] parse chat export → items[] (sender, role customer|crew|office, time, type hint, file)
        │
   [2 classify] image → SigLIP zero-shot (doc types + site photo types); text → GLiClass (intent)
        │
   [3 read] docs/nameplates → GLM-OCR (fallback LightOnOCR); voice → Whisper large-v3-turbo
        │
   [4 translate] MADLAD-400 3B → English working copy (original kept; language tag stored)
        │
   [5 redact] PII model → masked text for any non-SIE use; raw kept in memory only
        │
   [6 extract] GLiNER2 schema extraction → typed fields per document / voice note
        │
   [7 photo checks] Grounding DINO / OWLv2 → count modules, find inverter label & meter;
        │              crop → OCR serial / meter no.; geo-tag: OCR overlay + EXIF; blur score (Pillow)
        │
   [8 match] names (transliteration + fuzzy + BGE-M3 embeddings), consumer no. vs meter no. (pattern + position on bill),
        │      module model → mock ALMM list (BGE-M3 retrieve top-20 → Qwen3 reranker), serial sets (exact/edit distance)
        │
   [9 decide] rules/claims/*.yaml evaluated in code; GLiNER2.5-Decide only for fuzzy yes/no from text
        │      ("does the crew say all panels are installed?") → verdicts with reason codes + citations
        │
  [10 forms] mock subsidy + net-metering application (JSON + PDF "MOCK — not submitted")
        │
  [11 reply] Qwen3 LLM drafts per recipient (from structured asks, not free text) → MADLAD back-translation check
        │
  [12 guard] Qwen3Guard (+ rule checks: no Aadhaar, no bank no., no promises of subsidy amount/date)
        │
  [13 approve] queue: money, bank change, anything held → installer approves/rejects in UI
        │
  [14 report] runs/<id>/case_report.json (+ static HTML report, `surya report`)
```

| # | Stage | Artefact (schema) | Models (key in `config/models.yaml`) |
|---|---|---|---|
| 1 | ingest | `items.json` (item) | — |
| 2 | classify | `classified.json` | `image_classifier`, `text_classifier` |
| 3 | read | `readings.json` | `ocr`, `ocr_fallback`, `asr` |
| 4 | translate | `translations.json` | `translator` |
| 5 | redact | in-memory + `redaction_log.json` | `pii` |
| 6 | extract | `fields.json` (document_fields) | `extractor` |
| 7 | photo checks | `photo_checks.json` (photo_check) | `detector`, `detector_alt`, `ocr` |
| 8 | match | `matches.json` (match) | `embedder`, `reranker` |
| 9 | decide | `verdicts.json` (verdict) | `decider` (text only) |
| 10 | forms | `forms/*.json`, `forms/*.pdf` (application) | — |
| 11 | reply | `drafts.json` (reply) | `llm`, `translator` |
| 12 | guard | `drafts.json` + guard fields | `guard` |
| 13 | approve | `approvals.json` (approval) | — |
| 14 | report | `case_report.json` (case_report) | — |

Design choices:
- **Rules in code, not in the LLM.** Models read and match; YAML rules decide. The LLM only phrases replies from a structured ask list, so it cannot invent a requirement.
- **Crop-then-read.** Detect the inverter label / meter, crop, then OCR the crop: far better serials than OCR on the whole photo.
- **Re-check incrementally.** A new item re-runs only the checks whose inputs changed (`depends_on` in each rule).
- **Every number shown has provenance**: item id, crop box, model, confidence.
