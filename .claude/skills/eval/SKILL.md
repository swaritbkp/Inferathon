---
name: eval
description: Running and reading the eval; ablations. Use for T20–T21 and after every loop.
---
`uv run surya eval --mode replay` for the loop; `--mode live` before demo. Metrics and targets in `docs/eval-plan.md`. Append the table to `docs/progress.md`. Ablations: run with `--ablate <name>` (crop_ocr, dual_detector, rerank, asr_translate, frontier_polish) and record both numbers.
