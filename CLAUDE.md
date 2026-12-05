@AGENTS.md

# Claude Code specifics
- Sub-agents: `.claude/agents/` (planner, builder, tester, reviewer, fixer, eval-runner, demo-director).
- Commands: `/plan`, `/build-next`, `/test`, `/review`, `/fix`, `/eval`, `/ship-check`, `/demo`.
- Skills: `.claude/skills/` (sie-call, photo-check, doc-match, voice-note, reply-and-guard, rule-authoring, synthetic-data, eval).
- Default flow: `/build-next` repeatedly. Orchestrated unattended run: paste `loops/autonomous-run.md` as the orchestrator prompt.
- Before any commit: `uv run ruff check . && uv run pytest -q`.
