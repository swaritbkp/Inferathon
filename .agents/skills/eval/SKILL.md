---
name: eval
description: >-
  Runs the evaluation harness via the eval-runner subagent, runs ablations
  (--ablate), and prints or logs metrics in docs/progress.md. Use for /eval,
  T20–T21, and after every SDLC loop.
---
When invoked via `/eval`:
1. Delegate evaluation to the `eval-runner` subagent defined in `.agents/agents/eval-runner.md` (if not already registered in this session, read `.agents/agents/eval-runner.md` and register it with `define_subagent`, then call `invoke_subagent`).
2. Print the latest metrics table from `docs/progress.md`.

Eval execution & ablation reference:
- Run `uv run surya eval --mode replay` for the SDLC loop; run `--mode live` before the demo.
- Metrics and targets are defined in `docs/eval-plan.md`.
- Append the metrics table to `docs/progress.md` using `templates/progress-entry.md`.
- Ablations: run with `--ablate <name>` (`crop_ocr`, `dual_detector`, `rerank`, `asr_translate`, `frontier_polish`) and record both numbers.
