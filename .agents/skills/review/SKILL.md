---
name: review
description: >-
  Reviews the current diff (git diff main...HEAD) or a user-specified path/task
  ID using the reviewer subagent. Use for /review.
---
Read `.agents/agents/reviewer.md` (and register it via `define_subagent` if not already registered), then call `invoke_subagent` for `reviewer` on the current diff (`git diff main...HEAD`), or on the specific path or task ID the user provided.
