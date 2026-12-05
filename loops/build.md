# BUILD checklist
1. Write the failing test first. Run it, see it fail for the right reason.
2. Add or update the JSON schema; validate fixtures against it.
3. Implement the smallest code that passes. Every SIE call goes through `src/surya/sie_client.py` (never call the SDK directly elsewhere) so that profile switching, retries, caching and cost logging stay in one place.
4. Model ids come from `config/models.yaml`; thresholds from `config/thresholds.yaml`. No magic numbers in code.
5. Every stage writes its typed JSON artefact to `runs/<case-id>/<stage>.json`.
6. `uv run ruff check . && uv run pytest -q` green before handing to TEST.
7. Commit: `T<id>: build <what>`.
