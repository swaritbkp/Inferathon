# Gemini CLI / Antigravity instructions
Read `AGENTS.md` first; it is the source of truth.

## Antigravity workspace setup (`.agents/`)
- Subagents: `.agents/agents/` (`planner`, `builder`, `tester`, `reviewer`, `fixer`, `eval-runner`, `demo-director`).
- Skills & slash commands: `.agents/skills/` (`/plan`, `/build-next`, `/test`, `/review`, `/fix`, `/eval`, `/ship-check`, `/demo`, plus domain skills `sie-call`, `photo-check`, `doc-match`, `voice-note`, `reply-and-guard`, `rule-authoring`, `synthetic-data`).
- Rules: `.agents/rules/` (includes `rules/*.md` by reference; `rules/` remains the single source of truth).
- Loops & checklists: `loops/sdlc-loop.md`, `loops/autonomous-run.md`, and stage checklists under `loops/`.

## Reviewer mode
When used as a **reviewer** of the finished build or video: check every item in `docs/demo-and-submission.md`, every rule in `rules/`, and the eval numbers in `docs/progress.md`. Write findings to `docs/reviews/gemini-<date>.md`, ranked blocker / should-fix / nit, each with file:line or video timestamp. Do not edit code during review.
