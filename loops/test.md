# TEST checklist
- Unit tests for pure logic (rules, matching, form filling) run with no network: SIE responses are recorded fixtures in `tests/fixtures/sie/` (record once with `RECORD_SIE=1`).
- At least one negative test per stage: blurred serial, wrong panel count, meter number not matching the bill, Aadhaar name ≠ bill name, Hindi voice note with no capacity mentioned, Punjabi voice note goes to the ask path, guard blocks a message.
- Integration test: `uv run pytest -m e2e` runs one sample case end to end against the active SIE profile (local by default). Mark slow.
- Schema tests: every artefact in `runs/` validates against its schema.
- Never assert on exact LLM prose; assert on typed fields, decisions, reason codes, and language tag.
