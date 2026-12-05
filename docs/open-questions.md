# Open questions (owner answers; agents add, never delete)

| # | Question | Blocks | Owner action / how to settle |
|---|---|---|---|
| Q1 | Submission platform/form, required items (video length? deck?), scoring weights, time of day for the Dec 7 deadline. **Partly settled 4 Dec:** deadline Dec 7; repo must be public with Apache 2.0 or MIT licence and the republish line in README; judges compare via the 4 README lines; no weights, no form published on Luma or in the doc. | T22–T23 | Owner: check the event WhatsApp group for the submission form and the RSVP form (open till Dec 5) |
| Q2 | **Where does the build run with live SIE?** The Claude Duet cloud workspace cannot reach api.superlinked.com (blocked by its network policy, checked 1 Dec). | T0 and every live test | Run in your own Claude Code with `SIE_API_KEY` in your shell, or a Claude Code cloud environment that allows `api.superlinked.com` and holds `SIE_API_KEY` as an environment variable. Never paste the key in chat. |
| Q3 | Exact SDK call shapes and serverless ids for OCR, Whisper, MADLAD, SigLIP, Grounding DINO, Qwen3Guard, PII, reranker | T0 → T3–T17 | T0 probe with one live call each *(2026-12-05: T0 marked blocked while SIE_API_KEY is empty; offline build proceeds in `SIE_MODE=replay` per D-008)* |
| Q4 | Hindi quality for Whisper turbo, Hy-MT2 vs MADLAD, Qwen3Guard; English OCR on bills | T5, T11, T16, T17 | **T00** (`docs/language-smoke-test.md`). Languages settled 4 Dec: Hindi + English only (D-006) *(2026-12-05: T00 marked blocked while SIE_API_KEY is empty; defaulting to `madlad400-3b-mt` in replay mode per D-008)* |
| Q5 | Does the SIE response include per-call cost/usage? | cost report | T0; else fill `config/prices.yaml` from console |
| Q6 | US-region key confirmed? (EU keys can't run inference yet per quickstart) | T0 | Owner checks console |
| Q7 | PSPCL practice: is plant capacity limited by sanctioned load for net metering of domestic consumers? PSERC regulation PDF could not be fetched | — | **Settled 5 Dec:** rule dropped; load is enhanced automatically up to 10 kW (PIB, 24 Mar 2026), D-007 |
| Q8 | What meter/inverter evidence does the PSPCL inspector actually ask for? | PH-NET-METER, PH-INVERTER-SERIAL | Owner (installer contacts) |
| Q9 | Current CFA figures and portal domain (pmsuryaghar.gov.in vs solarrooftop.gov.in) | demo text only | Read MNRE operational guidelines (mahadiscom-hosted PDF) in T0 |
| Q10 | Closest products: confirm what OpenSolar, Arka360, Interakt/WATI do in 2026 | README | Quick check in T22 |
| Q11 | Who records the Hindi voice notes (and one Punjabi clip for language ID), and the site photos (no faces/house numbers)? | T13 | Owner |
| Q12 | Team: solo or with others? Same team name on every Luma registration | submission | Owner |
| Q13 | Is the 15-day defect rule confirmed in an MNRE notice (we only have trade news)? | S5 only | Out of the demo (D-007); still unconfirmed |
