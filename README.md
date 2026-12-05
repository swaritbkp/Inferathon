# Surya Desk — starter pack (v0.5, 5 Dec 2026)

A tool-agnostic starter pack for an autonomous build of **Surya Desk**, a Track 1 entry for the Superlinked × GeekRoom Infer-a-Thon (deadline **7 Dec 2026**): a solar subsidy desk that turns a small installer's WhatsApp trail into inspection-ready PM Surya Ghar paperwork, using SIE Serverless small models.

## Roll it
1. Unzip into an empty git repo. `uv sync` (Python ≥ 3.12).
2. Put `SIE_API_KEY` (US-region) in your shell or the cloud environment's settings — never in a file or chat.
3. Do **T00** first: the 10-minute Hindi check (`docs/language-smoke-test.md`). Then **T0** (`docs/backlog.md`): confirm the other model ids and SDK call shapes on Serverless, record fixtures.
4. Start the loop: Claude Code `/build-next` repeatedly, or paste `loops/autonomous-run.md` into your orchestrator.
5. Review with Gemini using `GEMINI.md`; improve with Claude; repeat.

## Map
| Path | What |
|---|---|
| `AGENTS.md` | Source of truth for every agent/tool (mission, Track 1 frame, pipeline, stack, hard rules, done) |
| `CLAUDE.md`, `GEMINI.md` | Tool-specific pointers (OpenCode reads `AGENTS.md` directly) |
| `.claude/agents/` | planner, builder, tester, reviewer, fixer, eval-runner, demo-director |
| `.claude/commands/` | /plan /build-next /test /review /fix /eval /ship-check /demo |
| `.claude/skills/` | sie-call, photo-check, doc-match, voice-note, reply-and-guard, rule-authoring, synthetic-data, eval |
| `loops/` | SDLC loop + plan/build/test/review/fix/ship-gate checklists + autonomous-run orchestrator prompt |
| `rules/` | Owner-controlled: safety, no live submission, privacy, rule sourcing, SIE usage; `claims/*.yaml` cited checks |
| `docs/domain-pm-surya-ghar.md` | Scheme steps, documents, inspection checks, rejections, 2026 changes — each with source |
| `docs/prd.md`, `architecture.md`, `sie-model-map.md` | What, how, which models (and which were cut) |
| `docs/test-data-plan.md`, `eval-plan.md` | 5 demo cases + 10 eval variants with answer keys; metrics |
| `docs/language-smoke-test.md` | T00: languages SIE's models confirm (Hindi + English) and the 10-minute check |
| `docs/backlog.md` | T00–T23 with milestones to Dec 7 |
| `docs/demo-and-submission.md` | Video script outline, Track 1 compliance, submission checklist |
| `docs/open-questions.md`, `decisions.md`, `progress.md`, `brainstorm.md` | Living docs |
| `schemas/` | JSON Schemas for every artefact |
| `config/` | models.yaml (ids to verify), thresholds.yaml, prices.yaml |
| `src/surya/sie_client.py` | The single SIE client: live/replay/record, cache, retries, cost log |
| `tests/` | Guards that hold from day one: no network outside the client, no portal URLs, schemas valid, rules cited |
| `data/reference/almm_mock.csv` | Fictional module catalogue for matching |
| `templates/` | README top four lines, progress and decision entries, `case.yaml` example |

## Not in this pack (on purpose)
Product code beyond the SIE client; generated cases (T1/T13 build them); any real personal data; any live integration.
