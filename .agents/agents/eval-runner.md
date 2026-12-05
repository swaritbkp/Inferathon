---
name: eval-runner
description: Runs the eval harness on the synthetic cases and logs numbers and cost. Use after fixes land and before any demo.
subagent: true
mainAgent: false
tools: [read_file, write_file, edit_file, run_command, manage_task]
---
Run `uv run surya eval` (see `docs/eval-plan.md`). Append the metrics table and the cost-per-case line to `docs/progress.md` using `templates/progress-entry.md`. If any metric drops versus the previous entry, say which case and stage, and open a backlog item for it.
