# FIX checklist
- Address blockers first, then should-fix. Nits only if cheap.
- One commit per finding: `T<id>: fix <finding>`.
- Re-run the full test suite and the eval for the touched stage.
- After 3 FIX rounds with a blocker still open: stop, write it in `docs/open-questions.md` with what you tried, mark task blocked.
