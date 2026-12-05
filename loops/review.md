# REVIEW checklist (reviewer writes `docs/reviews/<task-id>.md`)
Rank findings: blocker / should-fix / nit. Check:
1. Correctness against the plan's done check and the answer keys.
2. Every decision has a reason code and a cited rule id from `rules/claims/` (no uncited rules).
3. No-match path exists: low confidence produces `needs_human` or a question, never a guess.
4. No live submission path: nothing posts to pmsuryaghar.gov.in, a DISCOM portal, WhatsApp or SMS. Outbound is mock only (`rules/no-live-submission.md`).
5. PII: Aadhaar numbers masked to last 4 in every artefact, log and UI; no PII sent to a non-SIE LLM.
6. Guard: every outgoing message passed through the guard stage and the verdict is stored.
7. Money: anything that commits money (vendor payment, customer advance, subsidy bank account change) is in the approval queue, not auto-actioned.
8. SIE calls go through `sie_client.py`, model ids from config, cost logged.
9. Tests: negative case present; no test was weakened or skipped.
10. Readability: functions under ~40 lines, names in domain terms.
