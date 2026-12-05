---
name: test
description: >-
  Runs ruff lint and pytest unit tests (plus -m e2e if requested) and
  summarizes failures with file:line. Use for /test.
---
Run `uv run ruff check . ; if ($?) { uv run pytest -q }` via `run_command` (using PowerShell-compatible command chaining). If the user requested `e2e`, also run `uv run pytest -m e2e` against the active SIE profile. Summarise any failures with `file:line`.
