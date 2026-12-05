---
name: rule-authoring
description: How a rule in rules/claims is structured and evaluated. Agents propose rules in docs/open-questions.md; only the owner edits rules/.
---
Fields: id, what, severity (pass/ask/hold/hold_money/block/clock), depends_on, source_url, source_title, read_on, official, confidence, note. Evaluation lives in `src/surya/rules.py`, one small function per rule id, returning a verdict per `schemas/verdict.schema.json` with reason_code (e.g. `NAME_MISMATCH_BANK`) and a one-line English explanation. The UI shows `official=false` rules as "commonly reported" not "rule".
