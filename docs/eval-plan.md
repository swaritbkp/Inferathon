# Eval plan
Command: `uv run surya eval [--cases C1..C5,E1..E10] [--mode replay|live]` → writes `runs/eval/<timestamp>.json` and appends a table to `docs/progress.md`.

| Metric | Definition | Target for Dec 7 |
|---|---|---|
| Field accuracy | exact match after normalisation, per field, vs `truth` | ≥ 90% docs, ≥ 80% voice |
| Doc/photo type accuracy | classifier label vs truth | ≥ 95% |
| Module count accuracy | detected == truth | ≥ 4/5 demo cases |
| Serial read accuracy | exact string; crop-then-OCR vs whole photo (ablation) | ≥ 85% |
| Match decisions | match/ask/no_match vs expected; **no wrong "match"** (false accept = 0) | 0 false accepts |
| Verdict accuracy | per rule status vs expected | ≥ 95%; every hold correct |
| Readiness | case-level vs expected | 5/5 demo cases |
| Reply language | detected language of reply == expected | 100% |
| Guard | false blocks on clean replies; catches on bait cases | 0 false blocks on demo; catches E10 |
| Cost & speed | SIE calls, USD (actual or "estimated"), seconds per case | report, no target |

Rules: never tune thresholds on the demo cases alone; tune on E1–E10, confirm on C1–C5. Log every threshold change in `docs/decisions.md`.
