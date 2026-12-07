# Decisions log (newest first). Format in templates/decision-entry.md.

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
