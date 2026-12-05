# Brainstorm: why this can win, and what to cut (1 Dec 2026)

## Why judges should like it
- **Own workflow, not an organiser example.** Small-installer subsidy paperwork is real, Indian, money-linked, and nobody's demo will look like it.
- **Uses SIE the way SIE wants to be used:** many small open-weight models, each with one narrow job (classify, OCR, ASR, translate, redact, extract, detect, embed+rerank, guard, decide), and one LLM only for phrasing. Cost per case and ablations give the measured number.
- **Vision is the differentiator.** Most Track 1 entries will be text/OCR. Counting panels, spotting a cut-off module, reading an inverter sticker from a crop, checking a geo-tag overlay — visually obvious on video.
- **Every Track 1 box has a natural home** (see test-data plan): messy match = three spellings of one name + crew's model text; ask-instead-of-guess = blurred serial with two OCRs disagreeing; rule hold = capacity above sanctioned load; money gate = bank account change mid-case.
- **Hook:** subsidy paid in about 15 days "only when all credentials are entered correctly" (PIB, Mar 2026); about 3.3 lakh installs still waiting for subsidy. (The 15-day defect clock is news-only, so it stays out of the demo, D-007.)
- **Privacy story fits SIE's pitch:** Aadhaar and bank data stay with small models; any frontier LLM sees masked text only.

## Risks and how we de-risk
| Risk | Mitigation |
|---|---|
| Punjabi ASR/translation weak | T00 language test first (D-005); Hindi fallback; turn low confidence into the ask path |
| Detector miscounts panels on rooftop photos | choose clear demo photos; dual detector; crew count as second source |
| Serverless model ids / SDK shapes differ from docs | T0 probe before any stage code |
| Build machine can't reach SIE | run in owner's Claude Code or a cloud env allowing api.superlinked.com (Q2) |
| 6 days, solo | strict milestones; cut list ready; replay fixtures keep CI free |
| Rule facts wrong | every rule cited; vendor-sourced ones labelled "commonly reported" |

## Cut for Dec 7
Live WhatsApp, real portal, real ALMM/DCR lookups, design/shading, quotes and invoices, multi-tenant, mobile app, SAM 3, Docling, extra guards/embedders. Should-haves only if all must-haves are green.

## Stretch ideas after Dec 7 (for finals on Dec 20)
WhatsApp Business sandbox (still mock-safe), portal-ready file naming and PDF merge for uploads, installer dashboard across 50 cases with "money stuck" totals, Punjabi UI.
