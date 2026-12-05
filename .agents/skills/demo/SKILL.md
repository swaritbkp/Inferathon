---
name: demo
description: >-
  Refreshes demo docs, runs uv run surya demo --all, and checks demo readiness
  using the demo-director subagent. Use for /demo.
---
Read `.agents/agents/demo-director.md` (and register it via `define_subagent` if not already registered), then call `invoke_subagent` for `demo-director` to refresh `docs/demo-and-submission.md` and `docs/demo-script.md`, run `uv run surya demo --all`, and list anything that would embarrass us on video.
