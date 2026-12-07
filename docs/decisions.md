# Decisions log (newest first). Format in templates/decision-entry.md.

## D-019 · 7 Dec 2026 · Languages: English + Hindi/Hinglish only; Punjabi dropped
Context: The live T00 probe (D-T00) showed SIE's Whisper returns `language: null` without a hint and echoes the hint otherwise, so a Punjabi voice note cannot be told apart from Hindi (live E11 was transcribed as Hindi). Hy-MT2 does not list Punjabi either. Owner: "drop Punjabi entirely; standardize on English + Hindi/Hinglish." Decision: supported languages are English, Hindi and Hinglish (Roman-script Hindi, or Hindi with English trade words), the way installers and crews in Haryana actually write and talk. The Punjabi T00 clip (`pa-1`) and the language-ID step are removed. E8 is now a Roman-Hindi customer message and E11 a code-mixed crew voice note ("छह panel लग गए हैं, inverter चालू है"); both are understood and answered in Hindi, and their answer keys and replay fixtures (synthetic and live) were redone. Fix found on the way: a `mixed`-tagged Hinglish note was answered in English; `recipient_languages` now maps `mixed` to Hindi, as rules/safety.md #6 says ("Hinglish maps to Hindi"). Kept as a safety net, not a feature: text in any other script (for example Gurmukhi) is still tagged detect-only, never translated, and gets the ask path; its unit tests stay (AGENTS.md: never delete a test). `rules/` text that mentions a Punjabi writer is owner-only and unchanged; it now describes that fallback. Revisit if: SIE exposes Whisper's language probabilities.

## D-018 · 7 Dec 2026 · ALMM near-ties ask; extraction fixes from the live eval
Context: First full live eval. Three findings. (1) The crew's "pentaray 540 mono half cut" scored 0.9999 for both PE-M540-HC (MOCK-0006) and PR-M540-HC (MOCK-0417); the matcher picked one, a false accept. (2) GLiNER2 spans ran onto the next line ("PR-M540-HC

ALMM"), spoiling module_model on all 15 DCR documents. (3) The word "sticker" in a voice note became the inverter serial. Decision: (1) when two different ALMM models score within 0.02 (`ALMM_TIE_MARGIN`), the decision is `ask`. The ask is settled only if another item in the same case matched one of the tied models outright (for example the DCR undertaking names PR-M540-HC exactly), and the explanation cites that item. (2) Entity values stop at the first line break. (3) Inverter serials must contain a digit, like module serials (D-017). Not changed: the name threshold. "H. K. Sandhu" scores 0.899 against `name_match_accept` 0.90 with live BGE-M3 (the cosine is 20% of the score), so live C2 asks about the passbook name. Lowering the threshold to clear one demo case would be tuning on the answer key; that call is the owner's. Revisit if: more live name pairs show the same 0.89–0.90 band.

## D-017 · 7 Dec 2026 · Calibration fixes from the first live run (detector boxes, serial tokens, DCR image)
Context: Live C1 came out `on_hold` against an answer key of `ready_for_inspection`. Three causes, none of them SDK problems. (1) Live Grounding DINO scores single panels at 0.28–0.38, below the fixed 0.35 cut (tuned on synthetic fixtures at ~0.9), and adds a group box around the whole array plus a stray strip. (2) GLiNER2 tagged the words "serial number" as two module serials. (3) The forged DCR image printed the serials on one line that ran off the page, so only 5.5 of 6 serials were visible; GLM-OCR completed the cut serial on its own. Decision: (1) `photo_check._filter_boxes` keeps boxes scoring at least min(`detector_box_min`, 0.6 × the best non-group box), with a floor of 0.2; it drops boxes that enclose 2+ others and boxes whose aspect ratio is more than 2.5× off the median. (2) A serial token must contain a digit. (3) `forge_case` wraps serials three per line; the 15 affected DCR images were re-forged and their synthetic replay fixtures re-keyed to the new digests (same responses). Why: inspector-faithful counts on real detector output, no invented serials, and test data that shows what it claims. Tests: `tests/test_live_calibration.py` uses the real C1 boxes. Revisit if: live counts drift on real phone photos.

## D-016 · 7 Dec 2026 · Guard drafts with Qwen3Guard response moderation
Context: T00 live. With the outgoing draft sent as a user prompt, Qwen3Guard rated two of three benign Hindi asks `controversial` ("send your passbook page" → PII). `controversial` blocks, so most real replies would never be sendable. Decision: guard calls send [user: fixed context "Draft a WhatsApp message from a rooftop-solar installer's office…", assistant: the draft]. That is the model's response-moderation mode, which fits text we are about to send. The block policy is unchanged (`controversial` and `unsafe` both block). Live result: 3/3 normal Hindi replies `safe`; the Hinglish bait is `controversial` (blocked); the E10-style ₹ cash bait is `unsafe` (blocked). Why: the guard rates what we send, not a request. Revisit if: a false block shows up in a live eval.

## D-015 · 7 Dec 2026 · Live SIE Serverless verified (T0): served ids, call shapes, real cost
Context: First live run with sie-sdk 0.11.6. `GET /v1/models` showed that the provisional ids in `config/models.yaml` were short aliases. Decision: each model key keeps its logical `id` (the replay-fixture and price key, so the 585 synthetic fixtures stay valid) and gains `sie`, the exact served id: `google/siglip-so400m-patch14-384`, `knowledgator/gliclass-instruct-large-v1.0`, `zai-org/GLM-OCR`, `lightonai/LightOnOCR-2-1B`, `openai/whisper-large-v3-turbo`, `google/madlad400-3b-mt`, `tencent/Hy-MT2-1.8B`, `superlinked/pii-redact`, `fastino/gliner2-large-v1`, `IDEA-Research/grounding-dino-base`, `google/owlv2-base-patch16-ensemble`, `BAAI/bge-m3`, `Qwen/Qwen3-Reranker-0.6B`, `Qwen/Qwen3Guard-Gen-4B`, `Qwen/Qwen3.8-27B-FP8`. Call shapes are verified live and documented at the top of `sie_client.py`. Fixes over the unverified T0 guesses: reranker scores come back in rank order (mapped by `item_id`); GLiClass returns `classifications`; SigLIP only embeds, so image labels are a softmax over image-vs-label cosine; overlapping pii-redact spans are merged; Qwen3.8 runs through chat with `enable_thinking: false` (raw `generate` spent its whole budget on reasoning); GLiNER2 gets natural-language labels mapped back to field names. Cost: every result carries `credits_debited`; `POST /v1/estimate` quotes $0.00001 per credit, so live calls log real `cost_usd` (`estimated: false`). Live recordings go to `tests/fixtures/sie-live/` (`SIE_MODE=record`). Offline tests keep the synthetic D-008 fixtures; `SIE_FIXTURES=live SIE_MODE=replay` replays the live recordings. Why: honest live numbers without breaking the offline suite. Revisit if: SIE changes ids or response shapes (re-run `surya warmup --run`).

## D-T00 · 7 Dec 2026 · Language smoke test passed for Hindi + English; Punjabi audio cannot be tagged by SIE Whisper
Context: `docs/language-smoke-test.md`, run live on synthetic TTS clips (`data/VOICE_SOURCES.md`), report in `runs/lang-test/report.json`. Results:
- Speech + hi→en: the meter, serial-issue and kW facts survive in 2 of 3 clips with MADLAD. Whisper heard the TTS "छह" (six) as "शे", so the panel count was lost in hi-1. Hy-MT2 mistranslated "kilowatt" as "kilogram".
- en→hi: MADLAD keeps the ask in 2 of 3 back-translations. Hy-MT2 kept it in 1 of 3 ("close-up" became "small photo"; "passbook" became "notebook").
- Guard (D-016): 3 of 3 normal replies safe; the bait was flagged.
- OCR: the English name and consumer number were read exactly.
- Language ID: fail. SIE's Whisper returns `language: null` when no language is hinted and echoes the hint otherwise, so Punjabi audio comes back as Devanagari text with no `pa` tag.
Decision: MADLAD stays `translator`; Hy-MT2 stays `translator_alt` (the ablation). Hindi + English stay the supported languages. Punjabi is detected from Gurmukhi text; a Punjabi voice note cannot be told apart and is handled as Hindi (E11 shows this in the live eval). Revisit if: SIE exposes Whisper's language probabilities.

## D-014 · 7 Dec 2026 · Live warm-up is opt-in (`surya warmup --run`)
Context: Warm-up should load every serverless model before recording, but `surya warmup --mode live` is also exercised by a test with a dummy key. Decision: `warmup` lists models and reports T0 as pending; only `--run` in live/record runs case C1 once. Why: no test or accidental command spends credits or touches the network. Revisit if: SIE offers a cheap per-model ping.

## D-013 · 7 Dec 2026 · case_report readiness includes `hold_money`
Context: The rules engine and the C5/E10 answer keys use readiness `hold_money`; `case_report.schema.json` allowed only three values. Decision: Add `hold_money` to the case-report readiness enum (schemas are not owner-only; `rules/` untouched). Why: keeps the final output faithful to the money hold instead of collapsing it into `on_hold`. Revisit if: the owner prefers a separate `money_hold` flag.

## D-012 · 7 Dec 2026 · Guard bait fixture; MSG-* block = verdict `fail`
Context: E10 must prove the guard catches an unsafe outgoing draft offline; the answer key says `MSG-GUARD: block` but the verdict schema has no `block`. Decision: The E10 replay fixture for `llm` is a labelled guard-bait draft (`guard_bait: true`): it keeps the real asks and adds a cash/any-account agreement plus a ₹ amount and a date. Code checks and the guard must block it. MSG-* rules emit `fail` when blocking; the eval maps `block` -> `fail`. The LLM prompt carries the recipient's last message (PII-masked, fenced as untrusted context). Why: tests the guard on what a swayed model would really write; keeps the schema stable. Revisit if: live Qwen3 runs show a different failure shape (re-record E10 with SIE_MODE=record).

## D-011 · 7 Dec 2026 · Forms fill only verdict-cleared fields; synthetic fixtures via tools/synth_fixtures.py
Context: T15 needs to decide what a mock form shows when a rule is on hold; C2 lacked photo replay fixtures. Decision: A form field is filled only when every rule that governs it (`FIELD_GATES`) is pass/not_applicable, otherwise it is null and listed in `missing`; the bank account first on file stays until the installer approves a change. Missing offline fixtures are written by `tools/synth_fixtures.py` from the case's own forged inputs and tagged `synthetic_offline_fixture_D008`. Why: never guess (rules/safety.md #3, #4); keeps the full pipeline reproducible offline. Revisit if: live recordings replace the synthetic fixtures (SIE_MODE=record).

## D-010 · 5 Dec 2026 · Add ocr_min_conf threshold (0.75)
Context: Stage 3 (`src/surya/ocr.py`) needs a confidence threshold to trigger `ocr_fallback` (`lightonocr`) and set `needs_rerun` on document OCR reads (`glm-ocr`).
Decision: Set `ocr_min_conf: 0.75` in `config/thresholds.yaml` (distinct from `ocr_serial_min_conf: 0.80` used for cropped serial/meter reads).
Why: Full-page document photos have slightly more layout variance than cropped serial stickers while still catching blurry/garbled reads for fallback.
Revisit if: T20 eval on C1–C5 and E1–E11 shows missed bad document scans or excessive fallback calls.

## D-009 · 5 Dec 2026 · Add classify_min_conf threshold (0.45)
Context: Stage 2 (`src/surya/classify.py`) needs a confidence cutoff for SigLIP image classification and GLiClass text classification before assigning a `doc_type`.
Decision: Set `classify_min_conf: 0.45` in `config/thresholds.yaml`; scores below this threshold map to `doc_type: "other"` (and omit text `intent`).
Why: Prevents low-confidence irrelevant photos or ambiguous texts from entering downstream OCR/extraction stages as false positives.
Revisit if: T20 eval on E1–E11 shows false rejections or false accepts on real/forged images or texts.

## D-008 · 5 Dec 2026 · Replay-mode defaults while SIE_API_KEY is unset (T00/T0 blocked)
Context: `.env` has no `SIE_API_KEY` set (`SIE_MODE=replay`), blocking live T00 and T0 probes.
Decision: Mark T00 and T0 `blocked` for live verification; use `madlad400-3b-mt` as the default `translator` (with `tencent/Hy-MT2-1.8B` as `translator_alt`) per `config/models.yaml`, keep `verified: false` on all provisional model IDs in `config/models.yaml`, and execute the full build/test/eval/demo pipeline deterministically in `SIE_MODE=replay` using recorded-style replay fixtures in `tests/fixtures/sie/` and estimated prices in `config/prices.yaml`.
Why: Unblocks T1–T23 offline without fabricating live API passes or adding network calls outside `sie_client.py`.
Revisit if: Owner populates `SIE_API_KEY` and runs T00 + T0 (`SIE_MODE=record`) to verify model IDs and replace replay fixtures with live recordings.

## D-007 · 5 Dec 2026 · Brief approved: MNRE-list hold, Haryana setting, HTML report first
Owner approved the project brief (`infer-a-thon/solar-desk-project.md`) with: (1) C4's rule hold is a module not on the approved (mock ALMM) list and with no DCR declaration (MNRE guidelines, official); DOC-CAPACITY-LOAD dropped because load is enhanced automatically up to 10 kW (PIB, 24 Mar 2026). (2) Setting: installers in Haryana and other Hindi-speaking states, demo city Ambala; Punjab stays in scope as a market. (3) UI: a static HTML case report first; Streamlit only if time allows. Also: the 15-day defect clock leaves the demo (news only); C5 adds the installer's balance-payment request to the approval queue. Installer validation calls are the owner's, not blocking.

## D-006 · 4 Dec 2026 · Only languages SIE's models confirm: Hindi + English (replaces D-005)
Owner: "Let's keep it to languages that sie confirms." Checked the card of every SIE-served model that handles language (details and sources in `docs/language-smoke-test.md`). Hindi is named by Whisper turbo, Hy-MT2, MADLAD-400 and Qwen3Guard. Punjabi is not in Hy-MT2's table. GLM-OCR names no Indian script, so OCR reads English fields only. Punjabi is out of scope: detected, never translated, answered with an ask in Hindi + English. No frontier-LLM translation fallback.

## D-005 · 4 Dec 2026 (superseded by D-006) · Hindi + English by default; Punjabi is a bonus; language test first
No SIE or model page names Hindi or Punjabi for Whisper turbo, Hy-MT2, MADLAD, GLM-OCR or Qwen3Guard (read 4 Dec; details in `docs/language-smoke-test.md`). The cookbook's speech model, Parakeet, is European-only. So: every demo case works in Hindi + English; Punjabi is switched on only if T00 passes; if Punjabi translation fails, a frontier LLM translates it after PII redaction (hackathon rules allow bringing a frontier LLM). T00 runs before any other build step.

## D-004 · 1 Dec 2026 · SIE Serverless only
Owner: "I will go with serverless thing only. No self hosting." All model calls go to SIE Serverless; replay fixtures for tests. Self-hosting path removed from the pack.

## D-003 · 1 Dec 2026 · Rules in code, models only read/match/phrase
Keeps decisions explainable and citeable; LLM drafts only from a structured ask list.

## D-002 · 1 Dec 2026 · Mock outbound only
No live portal, WhatsApp or SMS. Forms are pre-filled mocks stamped "MOCK — not submitted". (Owner's brief.)

## D-001 · 1 Dec 2026 · Idea: Solar subsidy desk (replaces Virasat)
Track 1 agent for small PM Surya Ghar installers working from WhatsApp evidence.
