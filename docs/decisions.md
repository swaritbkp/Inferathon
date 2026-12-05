# Decisions log (newest first). Format in templates/decision-entry.md.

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
