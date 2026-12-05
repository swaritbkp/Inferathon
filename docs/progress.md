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
