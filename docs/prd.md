# PRD — Surya Desk

## User
**Primary:** owner or office person at a small MNRE-registered rooftop installer (2–15 staff), Haryana, Punjab and other Hindi-speaking states (demo city: Ambala), doing PM Surya Ghar homes. Works out of WhatsApp and the National Portal's vendor login. Speaks Punjabi/Hindi; reads English forms.
**Secondary (they only ever see drafted messages):** the household customer; the installation crew.

## Problem (user words)
"Paperwork bounces. Name doesn't match, wrong number in the consumer field, inverter photo blurred, two panels out of frame in the geo-tag photo. Each bounce is a week, and my last payment waits with it." *(Illustrative; not yet from a real installer.)*

## Job to be done
Before uploading to the portal or calling PSPCL for inspection, know **what the inspector will reject**, get the fix from the customer or crew in their language, and have the forms pre-filled.

## Scope for 7 Dec (must)
1. Ingest a case folder shaped like a WhatsApp chat export (`_chat.txt` + media) — 5 synthetic cases.
2. Classify each item: electricity bill, Aadhaar, bank passbook/cheque, roof photo (pre-install), array photo (geo-tagged), inverter nameplate, net meter, voice note, text.
3. Read: OCR for documents and nameplates; ASR for Hindi voice notes (Punjabi detected and sent to the ask path); translate to English for extraction, keep original.
4. Extract typed fields; redact PII before any non-SIE model.
5. Photo checks: module count vs declared count; geo-tag overlay present (lat/long, timestamp) and EXIF consistent; inverter serial legible and read; net meter present and its number read.
6. Matching with confidence + no-match: names across Aadhaar/bill/passbook (English name lines; Hindi transliteration where needed); consumer no. vs meter no.; module make/model → mock ALMM list; module serials in DCR undertaking vs serials read from photos/crew list.
7. Rules with reason codes and citations: module on the approved list and declared DCR; category domestic; names match; bank account in applicant's name; all modules visible; serial count = module count; inverter serial present.
8. Mock forms: subsidy application summary + net-metering application (JSON + PDF stamped MOCK).
9. Replies in sender's language; guard verdict stored; ask-instead-of-guess path.
10. Approval queue for money and bank-detail changes; fraud flag on bank account change.
11. Balance-payment request to the customer drafted when the case is ready, held for approval.
12. Static HTML case report + `surya demo --all` CLI + JSON output (Streamlit is a stretch).

## Should (if time)
- Defect-rectification evidence pack (declaration + photos into one PDF, file-name rules enforced).
- Cost-per-case and latency table in the UI.
- Re-check loop: a new photo arrives → only affected checks re-run.

## Won't (for Dec 7)
Live WhatsApp, live portal, real ALMM/DCR lookups, design/shading, quotes and invoicing, multi-installer accounts, mobile app, self-hosted SIE.

## Competition (verify before submitting)
- **National Portal vendor login**: where uploads happen; no pre-check of photos against the inspection checklist, no help chasing customers. (From the portal's role per DISCOM procedure; verify the 2026 vendor UI.)
- **Solar design/CRM tools** (e.g. OpenSolar, Arka360 — verify each): design, proposals, CRM; we found no claim that they pre-check PM Surya Ghar inspection evidence or work from Punjabi voice notes. Our line: "they sell the system; we get it commissioned and the subsidy paid."
- **Generic WhatsApp CRMs** (e.g. Interakt, WATI — verify): messaging, no document or photo understanding.

## Success measures (shown in README)
Per-check precision/recall on the 5 cases vs answer keys; field accuracy; serial-match accuracy; "would-be-rejected" issues caught; % messages in correct language; guard false-block rate; SIE calls and cost per case; end-to-end time per case.
