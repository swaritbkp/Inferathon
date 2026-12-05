# The SDLC loop (every agent, every task)

One task at a time, from `docs/backlog.md`, top to bottom unless blocked.

```
PLAN → BUILD → TEST → REVIEW → FIX (≤3 rounds) → EVAL → LOG → next task
```

| Step | Owner (sub-agent) | Input | Output | Exit when |
|---|---|---|---|---|
| PLAN | planner | backlog item, AGENTS.md, relevant docs | `docs/plans/<task-id>.md`: goal, files, schema changes, tests to add, risks | plan names a failing test and a done check |
| BUILD | builder | plan | code + schema + the failing test now passing | `uv run pytest -q` green for touched modules |
| TEST | tester | diff | new/extended tests incl. one negative case (bad photo, no-match, wrong language) | coverage of the new branch, all green |
| REVIEW | reviewer | diff + `loops/review.md` checklist | `docs/reviews/<task-id>.md` with findings ranked | no blocker left |
| FIX | fixer | review findings | commits addressing each | reviewer re-check passes; max 3 rounds, then escalate in `docs/open-questions.md` |
| EVAL | eval-runner | `data/cases/` + answer keys | numbers appended to `docs/progress.md` | numbers did not regress (or regression is explained in `docs/decisions.md`) |
| LOG | whoever finished | — | one entry in `docs/progress.md` (template in `templates/progress-entry.md`), backlog item ticked | — |

## Rules of the loop
- Never skip TEST or EVAL to save time. A task without a passing test and an eval line is not done.
- Never weaken, skip or delete a test to get green. Fix the code or record why the test was wrong in `docs/decisions.md`.
- If a step is blocked by something only the owner can supply (SIE key, a model that won't load, a rule with no source), write it in `docs/open-questions.md`, mark the task `blocked`, take the next unblocked task.
- Commit after each green step with a message `T<id>: <what>`.
- Every 5 tasks run `loops/ship-gate.md` even if not shipping, to catch drift early.

Detailed checklists: `loops/plan.md`, `loops/build.md`, `loops/test.md`, `loops/review.md`, `loops/fix.md`, `loops/ship-gate.md`. Unattended runs: `loops/autonomous-run.md`.
