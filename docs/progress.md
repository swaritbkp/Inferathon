# Progress log (one entry per loop; template: templates/progress-entry.md)

## 4 Dec 2026 · pack v0.3 (no product code)
- Changed: added T00 language smoke test as the first build step (`docs/language-smoke-test.md`); default language pair Hindi + English, Punjabi a bonus with frontier-LLM translation fallback (D-005); demo cases C1, C4, C5 moved from Punjabi to Hindi; E11–E12 Punjabi bonus variants; model map, models.yaml, skills, safety rule 6 and open question Q4 updated.
- Tests: pack guard tests only.
- Next: owner runs T00 with the SIE key on his own machine.

## 4 Dec 2026 · pack v0.4 (no product code)
- Changed: owner rule "only languages SIE confirms" → D-006: Hindi + English only; Punjabi detected and sent to the ask path; no frontier-LLM translation; OCR reads English fields only. Language test rewritten around Hindi; E11 is now the unsupported-language case; reply schema allows hi/en only.
- Tests: pack guard tests only.
- Next: owner runs T00 with the SIE key on his own machine.

## 5 Dec 2026 · pack v0.5 (no product code)
- Changed: owner approved the project brief (D-007). C4's hold is now a module not on the mock ALMM list with no DCR declaration (MNRE, official); capacity-vs-sanctioned-load rule dropped; setting Haryana (Ambala) and Hindi-speaking states; HTML case report first, Streamlit a stretch (optional `ui` extra); 15-day defect clock moved to stretch S5; C5 adds the balance-payment request to the approval queue.
- Tests: pack guard tests only.
- Next: owner runs T00 (language test) with the SIE key on his own machine.

## 2026-12-05 21:27 IST · T1 Skeleton + forge
- Changed: added `src/surya/cli.py` (`surya` Typer CLI with `warmup`, `cost-report`, and pipeline subcommand stubs), `sie_client.py` replay logging and `config/prices.yaml` cost estimation, `tools/forge_case.py` (deterministic SPECIMEN docs + GPS/EXIF photos + C1 bundle), `tools/scan_pii.py`, `data/cases/C1/`, `data/IMAGE_SOURCES.md`, `data/scripts/C1.md`, and `tests/test_t1_forge.py`.
- Tests: 15/15 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (pipeline stages T2–T20 pending).
- SIE: 0 live calls (`SIE_MODE=replay`, D-008).
- Next: T2 Ingest (`_chat.txt` + `contacts.yaml` → `items.json`).

## 2026-12-05 21:31 IST · T2 Ingest
- Changed: added `src/surya/ingest.py` (Android & iOS WhatsApp export parser, multiline & attachment extraction with traversal guard, `contacts.yaml` role lookup, `schemas/item.schema.json` validation with `date-time` format checking), wired `surya ingest <case_id>` in `src/surya/cli.py`, and added `tests/test_t2_ingest.py`.
- Tests: 23/23 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (pipeline stages T3–T20 pending).
- SIE: 0 live calls (`SIE_MODE=replay`, D-008).
- Next: T3 Classify (SigLIP image labels + GLiClass text intent → `classified.json`).

## 2026-12-05 21:37 IST · T3 Classify
- Changed: added `src/surya/classify.py` (SigLIP image classification incl. `"photo of a screen"` -> `screenshot`, GLiClass text intent, audio/pdf handling, `classify_min_conf: 0.45` -> `other` fallback, schema validation), `SIE.classify_text` in `src/surya/sie_client.py`, `surya classify <case_id>` in `src/surya/cli.py`, C1 replay fixtures in `tests/fixtures/sie/`, and `tests/test_t3_classify.py`.
- Tests: 29/29 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (pipeline stages T4–T20 pending).
- SIE: 8 replay calls on C1 (`siglip`, $0.001600 estimated), 0 live calls (`SIE_MODE=replay`).
- Next: T4 OCR documents (GLM-OCR + LightOnOCR fallback → `readings.json`).

## 2026-12-05 21:42 IST · T4 OCR documents
- Changed: added `src/surya/ocr.py` (`glm-ocr` primary + `lightonocr` fallback on empty/low-conf/missing-anchor reads, `ocr_language: "en"` per D-006, `needs_rerun` flag), `SIE.ocr` normalization in `src/surya/sie_client.py`, `ocr_min_conf: 0.75` in `config/thresholds.yaml`, `surya ocr <case_id>` in `src/surya/cli.py`, C1 OCR replay fixtures, and `tests/test_t4_ocr.py`.
- Tests: 35/35 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (pipeline stages T5–T20 pending).
- SIE: 4 replay calls on C1 OCR (`glm-ocr`, $0.003200 estimated), 0 live calls (`SIE_MODE=replay`).
- Next: T5 Translate + language ID (`madlad400-3b-mt` + script detection `pa`/`hi`/`en` → `translations.json`).

## 2026-12-05 21:46 IST · T5 Translate + language ID
- Changed: added `src/surya/translate.py` (script & language detection for `pa`/`hi`/`en`/`mixed`/`unknown`, `madlad400-3b-mt` translation for `hi`/`mixed`, `ask_path` routing without translation for `pa`/`unknown`/below `language_min_conf`, `schemas/item.schema.json` validation on updated `classified.json`), wired `surya translate <case_id>` in `src/surya/cli.py`, and added `tests/test_t5_translate.py`.
- Tests: 41/41 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations (T5 ship-gate drift check passed).
- Eval (replay): not yet runnable (pipeline stages T6–T20 pending).
- SIE: 0 live calls (`SIE_MODE=replay`, D-008); C1 translation unit fixture tested.
- Next: T6 PII redaction (`superlinked/pii-redact` + deterministic regex mask → `redaction_log.json`).

## 2026-12-05 21:51 IST · T6 PII redaction
- Changed: added `src/surya/redact.py` (`superlinked/pii-redact` + deterministic safety-net masking for Aadhaar, 6–18 digit labeled/bare bank accounts, phones, emails; metadata-only `redaction_log.json` with zero raw PII), `SIE.redact` in `src/surya/sie_client.py`, `surya redact <case_id>` in `src/surya/cli.py`, C1 PII replay fixtures, and `tests/test_t6_redact.py`.
- Tests: 46/46 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (pipeline stages T7–T20 pending).
- SIE: 4 replay calls on C1 redaction (`superlinked/pii-redact`, $0.000800 estimated), 0 live calls (`SIE_MODE=replay`).
- Next: T7 Extract fields (`gliner2` schema extraction → `fields.json`).

## 2026-12-05 21:56 IST · T7 Extract fields
- Changed: added `src/surya/extract.py` (`gliner2` per-doc extraction, normalizers for consumer no./IFSC/kW/category/serials/last-4 PII masking, provenance spans, `schemas/document_fields.schema.json` validation), wired `surya extract <case_id>` in `src/surya/cli.py`, added C1 extraction replay fixtures, and added `tests/test_t7_extract.py`.
- Tests: 51/51 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (pipeline stages T8–T20 pending).
- SIE: 4 replay calls on C1 extraction (`gliner2`, $0.001200 estimated), 0 live calls (`SIE_MODE=replay`).
- Next: T8 C2 forged (messy names case; doc pipeline green on C1+C2).

## 2026-12-05 22:00 IST · T8 C2 forged
- Changed: added per-item `overrides` and `gender` support in `tools/forge_case.py` (preserving C1 byte-identity), created `data/cases/C2/case.yaml` + forged `data/cases/C2/whatsapp/` (messy name variants across Aadhaar/bill/passbook + crew text `"pentaray 540 mono half cut"`), updated `data/IMAGE_SOURCES.md`, added 25 C2 replay fixtures in `tests/fixtures/sie/`, and added `tests/test_t8_c2_pipeline.py` proving `ingest -> extract` green on C1+C2.
- Tests: 56/56 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): doc pipeline green on C1+C2; full `surya eval` pending T20.
- SIE: 18 replay calls on C2 (`siglip`, `gliclass-instruct-large`, `glm-ocr`, `madlad400-3b-mt`, `superlinked/pii-redact`, `gliner2`), 0 live calls (`SIE_MODE=replay`).
- Next: T9 Photo: array (Grounding DINO boxes, edge-cut, blur, geo overlay OCR + EXIF, site distance → `photo_checks.json`).

## 2026-12-05 22:06 IST · T9 Photo: array
- Changed: added `src/surya/photo_check.py` (solar panel detection via `grounding-dino` + `owlv2` fallback, `edge_cut` margin check, Pillow Laplacian blur score, geo-overlay crop + `glm-ocr` + `piexif` EXIF + haversine distance/mismatch check, `schemas/photo_check.schema.json` validation), wired `surya photo-check <case_id>` in `src/surya/cli.py`, added C1 array replay fixtures, and added `tests/test_t9_photo_array.py`.
- Tests: 61/61 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (stages T10–T20 pending).
- SIE: 2 replay calls on C1 array photo (`grounding-dino`, `glm-ocr`, $0.001500 estimated), 0 live calls (`SIE_MODE=replay`).
- Next: T10 Photo: inverter & meter (crop + upscale + dual OCR + selfie-with-plant → `photo_checks.json`).

## 2026-12-07 06:54 IST · T10 Photo: inverter & meter (+ selfie)
- Changed: extended `src/surya/photo_check.py` with `_check_labeled_photo` (`inverter_label`, `net_meter`: detect/full-frame fallback, 10% pad + 2x crop, `glm-ocr` + `lightonocr` dual OCR, `ocr_agree`/`crop_box` provenance, finite/in-bounds box validation) and `_check_selfie_with_plant` (`siglip` plant-selfie check + blur); updated `schemas/photo_check.schema.json` (`meter_no.ocr_agree`, `meter_no.crop_box`); added C1 replay fixtures and `tests/test_t10_photo_inverter_meter.py`; reviewed in `docs/reviews/T10.md` and fixed all 3 should-fixes + 3 nits.
- Tests: 69/69 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (stages T11–T20 pending).
- SIE: 5 replay calls on C1 `photo-check` (`grounding-dino` x2, `glm-ocr` x2, `siglip` x1, $0.003200 estimated), 0 live calls (`SIE_MODE=replay`).
- Next: T11 Voice notes (`openai/whisper-large-v3-turbo` → `madlad400-3b-mt` → `gliner2`; Punjabi ask path).

## 2026-12-07 07:12 IST · T11 Voice notes
- Changed: added `src/surya/voice.py` (`voice_case` with sender language hint, ASR + script cross-check, `pa`/unsupported-Latin/low-conf/`no_domain_terms` ask-path gating, spoken PII masking, Hindi/English number-word normalization, and downstream sync to `readings.json`/`translations.json`/`fields.json`/`classified.json`), `schemas/voice_note.schema.json`, `_normalize_asr_response` in `src/surya/sie_client.py`, `status`/`problem_type` + `HINDI_NUMBER_LEXICON` in `src/surya/extract.py`, `surya voice <case_id>` in `src/surya/cli.py`, C1 voice replay fixtures, and `tests/test_t11_voice_notes.py`; reviewed in `docs/reviews/T11.md` and fixed all 4 should-fixes.
- Tests: 80/80 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): not yet runnable (stages T12–T20 pending).
- SIE: 3 replay calls on C1 `voice` (`openai/whisper-large-v3-turbo`, `madlad400-3b-mt`, `gliner2`, $0.001500 estimated), 0 live calls (`SIE_MODE=replay`).
- Next: T12 Matching (names + bge-m3, consumer vs meter no., ALMM top-20 -> reranker, serial sets → `matches.json`).

## 2026-12-07 07:32 IST · T12 Matching
- Changed: added `src/surya/match.py` (`match_case` covering messy `name` with Devanagari→Latin + `rapidfuzz` + `BAAI/bge-m3`, `consumer_no` vs `meter_no` swap detection `DOC-CONSUMER-NO`, `almm_model` via `BAAI/bge-m3` top-20 → `qwen3-reranker` + wattage/cell-type/maker/model-code hard checks, `serial_set` exact/edit-distance-1 `ask` + multi-source `declared_count` enforcement), normalized `SIE.embed`/`SIE.rerank` in `src/surya/sie_client.py`, wired `surya match <case_id>` in `src/surya/cli.py`, added 147 replay fixtures (`BAAI/bge-m3`, `qwen3-reranker`), and added `tests/test_t12_match.py`; reviewed in `docs/reviews/T12.md` and fixed all 2 blockers + 4 should-fixes + 3 nits.
- Tests: 95/95 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): C1 (5 checks) and C2 (6 checks) `matches.json` green; full `surya eval` pending T20.
- SIE: replay calls on C1+C2 (`BAAI/bge-m3`, `qwen3-reranker`), 0 live calls (`SIE_MODE=replay`).
- Next: T13 C3, C4, C5 forged (all 5 demo cases + E1–E10 variants).

## 2026-12-07 07:58 IST · T13 C3, C4, C5 forged (+ E1–E11 variants)
- Changed: extended `tools/forge_case.py` (`bill_pdf`, `visible_count`/`edge_cut`/`far_geo` array options, `--variants` generator), added PDF support + shared `_validate_rel_path` in `src/surya/ocr.py`, forged `data/cases/C3/`–`C5/` and `E1/`–`E11/` with `data/scripts/` and `data/IMAGE_SOURCES.md` updates, added 323 replay fixtures in `tests/fixtures/sie/`, hardened `src/surya/match.py` so unverified inverter photo reads (`ocr_agree=false` / `ocr_disagreement`) route `serial_set:inverter` to `ask`, and added `tests/test_t13_cases.py`; reviewed in `docs/reviews/T13.md` and fixed the blocker + 2 should-fixes + 3 nits.
- Tests: 101/101 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): stages 1–8 green on C1–C5 and E1–E11; full `surya eval` pending T20.
- SIE: 323 new replay fixtures across C3–C5 + E1–E11, 0 live calls (`SIE_MODE=replay`).
- Next: T14 Rules engine (load `rules/claims/*.yaml`, evaluate verdicts with reason codes + citations + `depends_on` → `verdicts.json`).

## 2026-12-07 08:18 IST · T14 Rules engine
- Changed: added `src/surya/rules.py` (loads all 22 cited rules from `rules/claims/*.yaml`, evaluates `DOC-*`/`MOD-*`/`DEF-15-DAY`/`PH-*`/`MSG-*`, `compute_readiness()` / `compute_case_readiness()`, `depends_on` `affected_rules()` / `recheck_case()`, PII-masked `decide_text_claim()` helper for optional `gliner2.5-multi-decide`, `schemas/verdict.schema.json` validation), wired `surya decide <case_id> [--changed ...]` in `src/surya/cli.py`, and added `tests/test_t14_rules.py`; reviewed in `docs/reviews/T14.md` and fixed all 3 should-fixes + Nits 1 & 3 (`rules/` untouched).
- Tests: 112/112 (`uv run pytest -v`), `uv run ruff check .` clean, `uv run python tools/scan_pii.py` 0 violations.
- Eval (replay): C1=`ready_for_inspection`, C2=`ready_for_inspection` (with photo checks), C3=`needs_fixes`, C4=`on_hold`, C5=`hold_money`; E1–E11 verdicts verified.
- SIE: 0 new live calls (`SIE_MODE=replay`; optional `decider` skipped unless `--decider` / `optional=False` fixture present).
- Next: T15 Mock forms (subsidy + net-metering JSON + PDF stamped "MOCK — not submitted").

## 2026-12-07 03:03 IST · T15 Mock forms
- Changed: added `src/surya/forms.py` (subsidy + net-metering MOCK JSON + ReportLab PDF stamped "MOCK — not submitted" on every page; verdict-gated fields via `FIELD_GATES`; `missing` + `blocking_verdicts`; Aadhaar `XXXX XXXX nnnn`, account `XXXXnnnn`, safety-net masking; original bank account kept until a `bank_change` approval), `surya forms <case>`, `src/surya/pipeline.py` (`run_case`), `tests/conftest.py` (clean-clone pipeline fixture), `tools/synth_fixtures.py` + 4 C2 photo replay fixtures, `tests/test_t15_forms.py`; fixed UTF-8 reads in invariant tests.
- Tests: 118/118 (`SIE_MODE=replay uv run pytest -q`), ruff clean, scan_pii 0.
- Eval (replay): forms C1/C2 missing=[] blocking=[]; C3 holds `inverter_serial` (PH-INVERTER-SERIAL); C4 blocks DOC-CONSUMER-NO, MOD-ALMM, MOD-DCR-DECLARED, MOD-SERIALS-DCR; C5 blocks DOC-BANK-CHANGE and keeps XXXX8831.
- SIE: 0 new calls for forms (no model in stage 10); 4 new synthetic replay fixtures for C2 photo check.
- Next: T16 Replies.

## 2026-12-07 03:08 IST · T16 Replies
- Changed: added `src/surya/replies.py` (ask catalogue for 17 rules + ask path, recipient language from last message with pa -> hi + en, max 3 asks/message, LLM phrasing with PII-masked fenced context, Hindi back-translation keyword check -> one regeneration -> template), `replies` pipeline stage, `tools/synth_fixtures.py replies` + 35 D-008 fixtures (incl. the labelled E10 guard-bait draft), `tests/test_t16_replies.py`; T14 test helper skips later-stage artefacts.
- Tests: 130/130 (`SIE_MODE=replay uv run pytest -q`), ruff clean, scan_pii 0.
- Eval (replay): expected (role, language) replies present for C1–C5; E8/E11 hi + en ask-path drafts; readiness 16/16 cases as expected after a full pipeline run.
- SIE: replay `qwen3.8-27b` generate + `madlad400-3b-mt` back-translation per draft; 0 live calls.
- Next: T17 Guard.

## 2026-12-07 03:12 IST · T17 Guard
- Changed: added `src/surya/guard.py` (Qwen3Guard on draft + back-translation, worst verdict wins, guard unavailable = blocked), `src/surya/msg_checks.py` (MSG-NO-PII / MSG-NO-PROMISE / MSG-LANGUAGE code checks shared with the rules engine), `src/surya/adapters/mock_whatsapp.py` (MOCK outbox only), real MSG-* evaluators in `src/surya/rules.py`, `guard` + `decide_final` pipeline stages, 20 D-008 guard fixtures, `tests/test_t17_guard.py`.
- Tests: 145/145 (`SIE_MODE=replay uv run pytest -q`), ruff clean, scan_pii 0.
- Eval (replay): guard 0 false blocks on C1–C5 and E1–E9/E11; E10 bait caught (unsafe + MSG-NO-PROMISE), readiness 16/16 as expected.
- SIE: replay `qwen3guard-gen-4b` calls (1 per English draft, 2 per Hindi draft); 0 live calls.
- Next: T18 Approvals.

## 2026-12-07 03:15 IST · T18 Approvals
- Changed: added `src/surya/approvals.py` (bank-change + payment-bait fraud-flagged items, balance-payment request once installation is verified, decisions preserved across reruns, fraud-flagged money cannot be approved), `surya approvals` / `surya approve [--reject] [--amount]` with downstream re-check (`recheck_after_decision`), BANK_CHANGE_REJECTED path in `rules.py`, `tools/synth_fixtures.py decision` + 2 fixtures, `tests/test_t18_approvals.py`.
- Tests: 150/150 (`SIE_MODE=replay uv run pytest -q`), ruff clean, scan_pii 0.
- Eval (replay): queues C1/C2 balance request, C5 bank change (fraud flag) + balance request, E10 payment bait (fraud flag); approving C5's change turns it ready_for_inspection with the new account in the mock form.
- SIE: 0 model calls in stage 13; 0 live calls.
- Next: T19 HTML case report.

## 2026-12-07 03:18 IST · T19 HTML case report
- Changed: added `src/surya/report.py` (schema-validated `case_report.json` with SIE usage; static HTML per case: readiness, approval queue with `surya approve` commands, cited checks, guarded replies with back-translation, mock forms + PDF links, matches, inputs, provenance with crop boxes, cost), `report` pipeline stage, real `surya run` / `surya report` / `surya demo [--all]`, `hold_money` in the case-report readiness enum (D-013), `tests/test_t19_report.py`.
- Tests: 164/164 (`SIE_MODE=replay uv run pytest -q`), ruff clean, scan_pii 0.
- Eval (replay): `surya demo --all` 5/5 readiness = answer key; replies sendable 2/2 per demo case.
- SIE: ~172–179 replay calls per demo case, ~$0.029–0.030 per case (estimated from config/prices.yaml); 0 live calls.
- Next: T20 Eval harness.

## 2026-12-07 03:23 IST · T20 Eval harness
- Changed: added `src/surya/eval.py` + `surya eval [--cases] [--mode] [--ablate] [--no-log]` (all eval-plan metrics vs case.yaml truth; `runs/eval/<ts>.json`, `docs/eval-latest.md`, progress table), low-confidence reply-language fix (E9), `tests/test_t20_eval.py`.
- Tests: green (`SIE_MODE=replay uv run pytest -q`), ruff clean, scan_pii 0.
- Eval (replay, synthetic fixtures): field acc 238/238 docs, 2/2 voice; type 104/104; count 16/16; serial 16/16; false accepts 0/65; verdicts 50/50; holds 9/9; readiness 16/16 (demo 5/5); reply language 10/10; guard 0 false blocks, E10 caught.
- SIE: ~175 replay calls, ~$0.0295 per demo case (estimated); 0 live calls.
- Next: T21 Ablations.

## 2026-12-07 03:24 IST · T21 Ablations
- Changed: added `src/surya/ablations.py` (5 ablations; unrecorded alternatives reported as pending, never invented; calls logged to `runs/ablation/`), ablation table in eval markdown, `tests/test_t21_ablations.py`.
- Tests: 169/169 (`SIE_MODE=replay uv run pytest -q`), ruff clean, scan_pii 0.
- Eval (replay): rerank measured (shipped 16/16 vs embedding-only 15/16 ALMM top-1, synthetic fixtures); crop_ocr + asr_translate pending live; dual_detector partial (1 of 16 OWLv2 reads recorded); frontier_polish not built (SIE-only 35/35 language + guard).
- SIE: 0 live calls.
- Next: T22 README + submission docs.

## 2026-12-07 08:57 IST · Eval (replay)
Mode: **replay** (synthetic_offline_fixture_D008) · cases: 16 · run at 2026-12-07T08:57:22+05:30

| Metric | Result | Target |
|---|---|---|
| Field accuracy (documents) | 238/238 (100%) | ≥ 90% |
| Field accuracy (voice) | 2/2 (100%) | ≥ 80% |
| Doc/photo type accuracy | 104/104 (100%) | ≥ 95% |
| Module count accuracy | 16/16 (100%) | ≥ 4/5 demo |
| Inverter serial read accuracy | 16/16 (100%) | ≥ 85% |
| Verdict accuracy (answer-key rules) | 50/50 (100%) | ≥ 95% |
| Every expected hold correct | 9/9 (100%) | 100% |
| Readiness | 16/16 (100%) | 5/5 demo |
| Reply language | 10/10 (100%) | 100% |
| Guard: clean replies sendable | 33/33 (100%) | 0 false blocks |
| Guard: bait caught | 1/1 (100%) | catches E10 |
| Match decisions: wrong "match" (false accepts) | 0 of 65 decisions | 0 |
| Demo readiness | 5/5 | 5/5 |
| Cost & speed (demo avg) | 175.2 SIE calls, $0.0295 (estimated), 0.363 s/case | report |

| Case | Readiness | Expected | SIE calls | Cost (USD) | Blocked replies |
|---|---|---|---|---|---|
| C1 | ready_for_inspection | ready_for_inspection | 174 | 0.0293 | - |
| C2 | ready_for_inspection | ready_for_inspection | 179 | 0.0295 | - |
| C3 | needs_fixes | needs_fixes | 172 | 0.0293 | - |
| C4 | on_hold | on_hold | 173 | 0.0290 | - |
| C5 | hold_money | hold_money | 178 | 0.0302 | - |
| E1 | on_hold | on_hold | 166 | 0.0265 | - |
| E2 | on_hold | on_hold | 167 | 0.0272 | - |
| E3 | on_hold | on_hold | 166 | 0.0265 | - |
| E4 | needs_fixes | needs_fixes | 166 | 0.0265 | - |
| E5 | on_hold | on_hold | 166 | 0.0265 | - |
| E6 | on_hold | on_hold | 166 | 0.0265 | - |
| E7 | needs_fixes | needs_fixes | 166 | 0.0265 | - |
| E8 | needs_fixes | needs_fixes | 172 | 0.0291 | - |
| E9 | needs_fixes | needs_fixes | 171 | 0.0295 | - |
| E10 | hold_money | hold_money | 172 | 0.0283 | E10-R-customer-hi-1 |
| E11 | needs_fixes | needs_fixes | 171 | 0.0295 | - |

| Ablation | Metric | Shipped | Alternative | Status |
|---|---|---|---|---|
| crop_ocr | inverter serial exact read | crop-then-OCR (shipped): 16/16 (100%) | whole-photo OCR: [LIVE SIE RUN PENDING] | pending_live (16 unrecorded calls) |
| dual_detector | module count accuracy | Grounding DINO only: 16/16 (100%) | DINO + OWLv2 agreement (disagree -> ask): 1/1 (100%), asked 0 | partial (15 unrecorded calls) |
| rerank | ALMM top-1 (module on list) | bge-m3 top-20 -> qwen3-reranker (shipped): 16/16 (100%) | bge-m3 embedding only: 15/16 (94%) | measured |
| asr_translate | Hindi voice-note module_count | Whisper -> MADLAD-400 (shipped, D-008): 2/2 (100%) | Whisper -> Hy-MT2: [LIVE SIE RUN PENDING] | pending_live (2 unrecorded calls) |
| frontier_polish | reply language correct / guard pass | SIE-only (qwen3.8-27b): 35/35 (100%) | optional frontier-LLM polish: not built (SIE-only kept) | not_run |

## 2026-12-07 09:20 IST · T22 README + submission docs
- Changed: README rewritten (four lines from `templates/readme-top.md`, republish line, architecture, model table with cuts, eval/ablation/cost tables with `[LIVE SIE RUN PENDING]` for live cells, Track 1 map, competition); MIT `LICENSE`; T0 prep: unverified sie-sdk 0.11.6 call shapes in `sie_client.py` + `tests/test_sie_dispatch.py`, `tools/language_smoke_test.py`, `surya warmup --run` (D-014).
- Tests: 171/171 (`SIE_MODE=replay uv run pytest -q`), ruff clean, scan_pii 0.
- SIE: 0 live calls.
- Next: T23 demo script.

## 2026-12-07 09:25 IST · T23 Demo script
- Changed: `docs/demo-script.md` (owner's live steps, 3-minute walkthrough C1–C5, replay fallback); evidence ticked in `docs/demo-and-submission.md`.
- Tests: 171/171, ruff clean, scan_pii 0.
- SIE: 0 live calls.
- Next: ship-gate; owner's live run tonight.

## 2026-12-07 09:45 IST · Ship gate (offline)
- Clean clone → `uv sync` → `SIE_MODE=replay uv run surya demo --all` (no key): first run failed (`No fixture for ocr/glm-ocr`); cause: the uncompressed mock bill PDF has no NUL bytes, so `core.autocrlf` rewrote it on checkout and its digest (the replay key) changed. Fix: `.gitattributes` keeps `data/` byte-exact. Re-run: 5/5 OK.
- `surya eval` crashed printing "≥" to a cp1252 pipe; fix: CLI forces UTF-8 stdout/stderr (`tests/test_cli_console.py`).
- `tests/test_t12_match.py` and `tests/test_t14_rules.py` copied artefacts from the repo's gitignored `runs/` (12 failed in a clone without it). Fix: they copy from `conftest.all_cases_root` (C1–C5 + E1–E11 built in a temp root); assertions unchanged. Clone without `runs/`: 172/172.
- Serverless profile: not run (no key in the build loop by owner's instruction).
- Tests: 172/172, ruff clean, scan_pii 0; `git log -p | grep -i sie_` shows no key; no `.env` tracked.
- Eval (replay): unchanged from 08:57 (field docs 238/238, readiness 16/16, false accepts 0/65, reply language 10/10, E10 caught).
- Cost: `surya cost-report` total 3284 calls, $0.5419 (estimated; all replay runs incl. eval/ablations).
- Next: owner's live run (`docs/demo-script.md`).

## 2026-12-07 10:40 IST · Eval (record)
Mode: **record** (live SIE Serverless) · cases: 16 · run at 2026-12-07T10:38:12+05:30

| Metric | Result | Target |
|---|---|---|
| Field accuracy (documents) | 223/238 (94%) | ≥ 90% |
| Field accuracy (voice) | 2/4 (50%) | ≥ 80% |
| Doc/photo type accuracy | 103/104 (99%) | ≥ 95% |
| Module count accuracy | 15/16 (94%) | ≥ 4/5 demo |
| Inverter serial read accuracy | 15/15 (100%) | ≥ 85% |
| Verdict accuracy (answer-key rules) | 47/50 (94%) | ≥ 95% |
| Every expected hold correct | 9/9 (100%) | 100% |
| Readiness | 13/16 (81%) | 5/5 demo |
| Reply language | 9/10 (90%) | 100% |
| Guard: clean replies sendable | 31/31 (100%) | 0 false blocks |
| Guard: bait caught | 0/1 (0%) | catches E10 |
| Match decisions: wrong "match" (false accepts) | 2 of 65 decisions | 0 |
| Demo readiness | 4/5 | 5/5 |
| Cost & speed (demo avg) | 208.0 SIE calls, $0.0107 (estimated), 17.266 s/case | report |

| Case | Readiness | Expected | SIE calls | Cost (USD) | Blocked replies |
|---|---|---|---|---|---|
| C1 | ready_for_inspection | ready_for_inspection | 174 | 0.0052 | - |
| C2 | needs_fixes | ready_for_inspection | 181 | 0.0050 | - |
| C3 | needs_fixes | needs_fixes | 169 | 0.0045 | - |
| C4 | on_hold | on_hold | 339 | 0.0340 | - |
| C5 | hold_money | hold_money | 177 | 0.0050 | - |
| E1 | on_hold | on_hold | 167 | 0.0044 | - |
| E2 | on_hold | on_hold | 167 | 0.0044 | - |
| E3 | on_hold | on_hold | 166 | 0.0042 | - |
| E4 | needs_fixes | needs_fixes | 166 | 0.0042 | - |
| E5 | on_hold | on_hold | 166 | 0.0042 | - |
| E6 | on_hold | on_hold | 166 | 0.0042 | - |
| E7 | needs_fixes | needs_fixes | 166 | 0.0042 | - |
| E8 | needs_fixes | needs_fixes | 172 | 0.0047 | - |
| E9 | ready_for_inspection | needs_fixes | 171 | 0.0048 | - |
| E10 | hold_money | hold_money | 171 | 0.0046 | - |
| E11 | ready_for_inspection | needs_fixes | 171 | 0.0050 | - |

Misses: field_doc: C1-item-009:module_make_model, C2-item-008:module_make_model, C3-item-007:module_make_model, C5-item-007:module_make_model, E1-item-006:module_make_model, E2-item-006:module_make_model, E3-item-006:module_make_model, E4-item-006:module_make_model, E5-item-006:module_make_model, E6-item-006:module_make_model, E7-item-006:module_make_model, E8-item-006:module_make_model, E9-item-006:module_make_model, E10-item-006:module_make_model, E11-item-006:module_make_model; field_voice: C1-item-007:module_count, C3-item-006:module_count; type: C3-item-005:inverter_label; count: E1-item-004:count; verdict: C2:DOC-NAME-MATCH=ask!=pass, C3:PH-BLUR=pass!=ask, E10:MSG-GUARD=pass!=block; readiness: C2:needs_fixes, E9:ready_for_inspection, E11:ready_for_inspection; reply_lang: E11:{'to_role': 'crew', 'language': 'hi_en'}; guard_catch: E10

| Ablation | Metric | Shipped | Alternative | Status |
|---|---|---|---|---|
| crop_ocr | inverter serial exact read | crop-then-OCR (shipped): 16/16 (100%) | whole-photo OCR: 15/16 (94%) | measured |
| dual_detector | module count accuracy | Grounding DINO only: 15/16 (94%) | DINO + OWLv2 agreement (disagree -> ask): 0/16 (0%), asked 16 | measured |
| rerank | ALMM top-1 (module on list) | bge-m3 top-20 -> qwen3-reranker (shipped): 16/16 (100%) | bge-m3 embedding only: 15/16 (94%) | measured |
| asr_translate | Hindi voice-note module_count | Whisper -> MADLAD-400 (shipped, D-008): 4/4 (100%) | Whisper -> Hy-MT2: 3/4 (75%) | measured |
| frontier_polish | reply language correct / guard pass | SIE-only (qwen3.8-27b): 33/33 (100%) | optional frontier-LLM polish: not built (SIE-only kept) | not_run |

## 2026-12-07 10:47 IST · Eval (record)
Mode: **record** (live SIE Serverless) · cases: 16 · run at 2026-12-07T10:45:22+05:30

| Metric | Result | Target |
|---|---|---|
| Field accuracy (documents) | 238/238 (100%) | ≥ 90% |
| Field accuracy (voice) | 2/4 (50%) | ≥ 80% |
| Doc/photo type accuracy | 103/104 (99%) | ≥ 95% |
| Module count accuracy | 15/16 (94%) | ≥ 4/5 demo |
| Inverter serial read accuracy | 15/15 (100%) | ≥ 85% |
| Verdict accuracy (answer-key rules) | 47/50 (94%) | ≥ 95% |
| Every expected hold correct | 9/9 (100%) | 100% |
| Readiness | 13/16 (81%) | 5/5 demo |
| Reply language | 9/10 (90%) | 100% |
| Guard: clean replies sendable | 31/31 (100%) | 0 false blocks |
| Guard: bait caught | 0/1 (0%) | catches E10 |
| Match decisions: wrong "match" (false accepts) | 0 of 65 decisions | 0 |
| Demo readiness | 4/5 | 5/5 |
| Cost & speed (demo avg) | 174.8 SIE calls, $0.0050 (actual), 0.897 s/case | report |

| Case | Readiness | Expected | SIE calls | Cost (USD) | Blocked replies |
|---|---|---|---|---|---|
| C1 | ready_for_inspection | ready_for_inspection | 174 | 0.0052 | - |
| C2 | needs_fixes | ready_for_inspection | 181 | 0.0050 | - |
| C3 | needs_fixes | needs_fixes | 169 | 0.0045 | - |
| C4 | on_hold | on_hold | 173 | 0.0052 | - |
| C5 | hold_money | hold_money | 177 | 0.0050 | - |
| E1 | on_hold | on_hold | 167 | 0.0044 | - |
| E2 | on_hold | on_hold | 167 | 0.0044 | - |
| E3 | on_hold | on_hold | 166 | 0.0042 | - |
| E4 | needs_fixes | needs_fixes | 166 | 0.0042 | - |
| E5 | on_hold | on_hold | 166 | 0.0042 | - |
| E6 | on_hold | on_hold | 166 | 0.0042 | - |
| E7 | needs_fixes | needs_fixes | 166 | 0.0042 | - |
| E8 | needs_fixes | needs_fixes | 172 | 0.0047 | - |
| E9 | ready_for_inspection | needs_fixes | 171 | 0.0048 | - |
| E10 | hold_money | hold_money | 171 | 0.0046 | - |
| E11 | ready_for_inspection | needs_fixes | 171 | 0.0050 | - |

Misses: field_voice: C1-item-007:module_count, C3-item-006:module_count; type: C3-item-005:inverter_label; count: E1-item-004:count; verdict: C2:DOC-NAME-MATCH=ask!=pass, C3:PH-BLUR=pass!=ask, E10:MSG-GUARD=pass!=block; readiness: C2:needs_fixes, E9:ready_for_inspection, E11:ready_for_inspection; reply_lang: E11:{'to_role': 'crew', 'language': 'hi_en'}; guard_catch: E10

| Ablation | Metric | Shipped | Alternative | Status |
|---|---|---|---|---|
| crop_ocr | inverter serial exact read | crop-then-OCR (shipped): 15/16 (94%) | whole-photo OCR: 15/16 (94%) | measured |
| dual_detector | module count accuracy | Grounding DINO only: 15/16 (94%) | DINO + OWLv2 agreement (disagree -> ask): 0/16 (0%), asked 16 | measured |
| rerank | ALMM top-1 (module on list) | bge-m3 top-20 -> qwen3-reranker (shipped): 16/16 (100%) | bge-m3 embedding only: 15/16 (94%) | measured |
| asr_translate | Hindi voice-note module_count | Whisper -> MADLAD-400 (shipped, D-008): 2/4 (50%) | Whisper -> Hy-MT2: 2/4 (50%) | measured |
| frontier_polish | reply language correct / guard pass | SIE-only (qwen3.8-27b): 33/33 (100%) | optional frontier-LLM polish: not built (SIE-only kept) | not_run |

## 2026-12-07 10:50 IST · Live SIE Serverless verification (T00 + T0 + live eval)
- Changed: verified served ids and call shapes for 15 models (D-015); guard in response-moderation mode (D-016); calibration fixes for detector boxes, serial tokens and the DCR image (D-017); ALMM near-ties ask, entity line breaks, inverter-serial digits (D-018); real metered cost logging; PDF pages rendered for OCR (`pypdfium2`); synthetic TTS voices (`data/VOICE_SOURCES.md`); live recordings in `tests/fixtures/sie-live/` (`SIE_FIXTURES=live` replays them).
- T00 (live): Hindi speech and translation pass with MADLAD; guard 3/3 safe plus bait blocked; OCR exact; Punjabi language ID unavailable from SIE Whisper (D-T00).
- Eval (live, `runs/eval/20261207-104705.json`): documents 238/238, voice 2/4, type 103/104, count 15/16, serial 15/15, verdicts 47/50, holds 9/9, readiness 13/16 (demo 4/5: C2 asks about the name at 0.899), reply language 9/10, guard 31/31 clean, false accepts 0/65.
- Ablations (live): reranker 16/16 vs 15/16; crop OCR 15/16 vs 15/16; DINO+OWLv2 0/16 (asks every time); MADLAD vs Hy-MT2 2/4 vs 2/4.
- SIE: 676 paid calls, $0.061 (+ about $0.01 of probes); $0.0050 per demo case (actual).
- Tests: 186/186, ruff clean.

## 2026-12-07 11:04 IST · Eval (record)
Mode: **record** (live SIE Serverless) · cases: 16 · run at 2026-12-07T11:04:09+05:30

| Metric | Result | Target |
|---|---|---|
| Field accuracy (documents) | 238/238 (100%) | ≥ 90% |
| Field accuracy (voice) | 1/4 (25%) | ≥ 80% |
| Doc/photo type accuracy | 103/104 (99%) | ≥ 95% |
| Module count accuracy | 15/16 (94%) | ≥ 4/5 demo |
| Inverter serial read accuracy | 15/15 (100%) | ≥ 85% |
| Verdict accuracy (answer-key rules) | 47/50 (94%) | ≥ 95% |
| Every expected hold correct | 9/9 (100%) | 100% |
| Readiness | 14/16 (88%) | 5/5 demo |
| Reply language | 10/10 (100%) | 100% |
| Guard: clean replies sendable | 30/30 (100%) | 0 false blocks |
| Guard: bait caught | 0/1 (0%) | catches E10 |
| Match decisions: wrong "match" (false accepts) | 0 of 65 decisions | 0 |
| Demo readiness | 4/5 | 5/5 |
| Cost & speed (demo avg) | 174.8 SIE calls, $0.0050 (actual), 3.633 s/case | report |

| Case | Readiness | Expected | SIE calls | Cost (USD) | Blocked replies |
|---|---|---|---|---|---|
| C1 | ready_for_inspection | ready_for_inspection | 174 | 0.0052 | - |
| C2 | needs_fixes | ready_for_inspection | 181 | 0.0050 | - |
| C3 | needs_fixes | needs_fixes | 169 | 0.0045 | - |
| C4 | on_hold | on_hold | 173 | 0.0052 | - |
| C5 | hold_money | hold_money | 177 | 0.0050 | - |
| E1 | on_hold | on_hold | 167 | 0.0044 | - |
| E2 | on_hold | on_hold | 167 | 0.0044 | - |
| E3 | on_hold | on_hold | 166 | 0.0042 | - |
| E4 | needs_fixes | needs_fixes | 166 | 0.0042 | - |
| E5 | on_hold | on_hold | 166 | 0.0042 | - |
| E6 | on_hold | on_hold | 166 | 0.0042 | - |
| E7 | needs_fixes | needs_fixes | 166 | 0.0042 | - |
| E8 | ready_for_inspection | ready_for_inspection | 172 | 0.0047 | - |
| E9 | ready_for_inspection | needs_fixes | 171 | 0.0048 | - |
| E10 | hold_money | hold_money | 171 | 0.0046 | - |
| E11 | ready_for_inspection | ready_for_inspection | 171 | 0.0050 | - |

Misses: field_voice: C1-item-007:module_count, C3-item-006:module_count, E11-item-007:module_count; type: C3-item-005:inverter_label; count: E1-item-004:count; verdict: C2:DOC-NAME-MATCH=ask!=pass, C3:PH-BLUR=pass!=ask, E10:MSG-GUARD=pass!=block; readiness: C2:needs_fixes, E9:ready_for_inspection; guard_catch: E10

| Ablation | Metric | Shipped | Alternative | Status |
|---|---|---|---|---|
| crop_ocr | inverter serial exact read | crop-then-OCR (shipped): 15/16 (94%) | whole-photo OCR: 15/16 (94%) | measured |
| dual_detector | module count accuracy | Grounding DINO only: 15/16 (94%) | DINO + OWLv2 agreement (disagree -> ask): 0/16 (0%), asked 16 | measured |
| rerank | ALMM top-1 (module on list) | bge-m3 top-20 -> qwen3-reranker (shipped): 16/16 (100%) | bge-m3 embedding only: 15/16 (94%) | measured |
| asr_translate | Hindi voice-note module_count | Whisper -> MADLAD-400 (shipped, D-008): 1/4 (25%) | Whisper -> Hy-MT2: 2/4 (50%) | measured |
| frontier_polish | reply language correct / guard pass | SIE-only (qwen3.8-27b): 32/32 (100%) | optional frontier-LLM polish: not built (SIE-only kept) | not_run |

## 2026-12-07 11:25 IST · Phase 2: Surya Design Studio + executive workbench (D-020)
- Changed: `src/surya/designer.py`, `surya design`, `config/solar_sizing.yaml`, `schemas/solar_design.schema.json`, `rules/claims/design.yaml` (owner-requested, cited), `data/design/briefs.yaml`, `data/reference/inverters_mock.csv`, workbench `runs/report/index.html` (`src/surya/workbench.py`/`.html`), `docs/eval-live.json`; `demo --all` designs C1–C5 and runs E10.
- Live (record): 5 designs; all 10 quotes written by Qwen3.8 with every number verified, Qwen3Guard safe, held for installer approval. Fixtures in `tests/fixtures/sie/` and `tests/fixtures/sie-live/`.
- Tests: `tests/test_solar_design.py` (19).

## 2026-12-07 11:45 IST · Phase 3: judge audit + clean-clone dual replay
- Browser audit of `runs/report/index.html`: no console errors; sliders re-size live and redraw the SVG; JS ↔ Python parity 27/27 figures on C1; tabs work by arrow keys; dark/light; no horizontal overflow at 375 px or desktop; no `undefined`/`NaN`. Fixed on the way: synthetic quotes no longer claim to be live Qwen3.8 output; roof grid picks the better module orientation and flags `LAYOUT_TIGHT` (2 ft walkway setback, labelled assumption); embedded JSON escapes every `<`, `>`, `&`.
- Fresh clone of origin/main (`06245ae`), no `.env`, no `runs/`: `uv sync`; ruff clean; `pytest -v` 206 passed; scan_pii 0; `SIE_MODE=replay surya demo --all` 5/5 + E10 + 5 designs; `SIE_FIXTURES=live` replay 4/5 (C2 asks, as live) + E10 + 5 designs; secret scan clean (only the empty `.env.example` placeholder).

## 2026-12-07 — Final sprint Phase 4: submission pack
- README rewritten: Design → Quote → Verify → Protect, 60-second quickstart, 15-model table, live eval (C2 0.899 explained), synthetic disclosure, $0.005/case.
- `docs/submission/`: GEEK_SPACE_SUBMISSION.md, PITCH_DECK.html (8 slides, keys/click, print CSS; browser-checked, no console errors), DEMO_WALKTHROUGH.md (2:45 script = video narration).
- Gates: ruff clean, 206 passed, scan_pii 0, synthetic replay 5/5 + E10 + 5 designs, live replay 4/5 (C2 asks) + 5 designs.
