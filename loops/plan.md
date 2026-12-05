# PLAN checklist
1. Read the backlog item, `AGENTS.md`, and the docs it names. Re-read `rules/` if the task touches messages, PII, decisions or the application form.
2. Write `docs/plans/<task-id>.md` with:
   - Goal in one sentence, in user terms ("installer sees which photo the inspector will reject and why").
   - Files to touch. Schemas to add or change (`schemas/*.schema.json`).
   - SIE models used, with model id from `config/models.yaml` (never hard-code an id in code).
   - The failing test(s) you will write first, including one negative case.
   - Done check: the exact command and the expected result.
   - Risks and the fallback if a model under-performs (see `docs/sie-model-map.md` → fallbacks).
3. Keep plans under 60 lines. If it needs more, split the task in the backlog.
