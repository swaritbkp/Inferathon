---
name: plan
description: >-
  Creates a short implementation plan for the next unchecked, unblocked backlog
  item (or a user-specified task ID) using the planner subagent. Use for /plan.
---
Read `.agents/agents/planner.md` (and register it via `define_subagent` if not already registered), then call `invoke_subagent` for `planner` on the first unchecked, unblocked item in `docs/backlog.md` (or apply this to the specific task ID the user provided). Show the resulting plan path when done.
