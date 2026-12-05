---
name: build-next
description: >-
  Executes one full SDLC loop from loops/sdlc-loop.md on the next unblocked
  backlog item (or a user-specified task ID). Use for /build-next.
---
Run one full loop from `loops/sdlc-loop.md` on the next unchecked, unblocked backlog item in `docs/backlog.md` (or apply this to the specific task ID the user provided), delegating each stage to the matching subagent defined under `.agents/agents/` (registering via `define_subagent` if needed before calling `invoke_subagent`):
`planner` → `builder` → `tester` → `reviewer` → `fixer` (≤3 rounds) → `eval-runner` → log in `docs/progress.md`.
Stop and report if blocked.
