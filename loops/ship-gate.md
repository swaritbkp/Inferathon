# SHIP GATE (run every 5 tasks, and before any demo recording)
- [ ] Clean clone → `uv sync` → `uv run surya demo --all` finishes on all 5 sample cases with the local SIE profile.
- [ ] Same with `SIE_PROFILE=serverless` (only if the owner has put a key in the environment; else note "not run").
- [ ] `uv run pytest -q` green; `uv run ruff check .` clean.
- [ ] Eval numbers in `docs/progress.md` not worse than last gate (or explained).
- [ ] `docs/demo-and-submission.md` items re-checked; README top four lines current.
- [ ] No secrets, no real Aadhaar/phone/bank numbers in the repo: `uv run python tools/scan_pii.py` passes.
- [ ] Cost per case table regenerated (`uv run surya cost-report`).
