# Autonomous run (orchestrator prompt)

Use this when one orchestrator agent drives sub-agents unattended (Claude Code, OpenCode, Gemini CLI or another).

You are the orchestrator for Surya Desk. Read `AGENTS.md`, then loop:
1. Take the first unchecked, unblocked item in `docs/backlog.md`.
2. Run `loops/sdlc-loop.md` for it, delegating PLAN, BUILD, TEST, REVIEW, FIX, EVAL to the sub-agents in `.claude/agents/` (or their equivalents in your tool).
3. After LOG, check the time budget in `docs/backlog.md` → "Milestones". If a milestone date has passed with items open, run `loops/ship-gate.md`, then cut the lowest-priority open items into "Cut" with a line in `docs/decisions.md`.
4. Stop and write a summary to `docs/progress.md` when: the backlog is done, everything left is blocked, or you hit 3 consecutive failed loops.

Never during an autonomous run:
- install anything not in `pyproject.toml` without a line in `docs/decisions.md`;
- put a key, token or real personal data in any file;
- send anything to a real portal, WhatsApp number, email or SMS;
- disable, skip or weaken a test, the guard, or a rule;
- change `rules/` (only the owner changes rules).
