---
name: fix
description: >-
  Fixes findings from the latest docs/reviews/ file (or a user-specified review
  file) using the fixer subagent. Use for /fix.
---
Read `.agents/agents/fixer.md` (and register it via `define_subagent` if not already registered), then call `invoke_subagent` for `fixer` on the latest `docs/reviews/` file (or on the specific review file or task ID the user provided).
