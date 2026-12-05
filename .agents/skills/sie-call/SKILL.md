---
name: sie-call
description: >-
  Documents how to call SIE Serverless models in this repository via
  src/surya/sie_client.py, including replay/record/live modes, fixtures, cost
  logging, and retries. Use whenever code needs a model call.
---
1. Import `from surya.sie_client import SIE`; create `SIE(case_id, stage)`. Never import `sie_sdk` elsewhere.
2. Use the typed helper (`embed`, `rerank`, `extract`, `generate`, `ocr`, `transcribe`, `translate`, `classify_image`, `detect`, `guard`) with a model **key** from `config/models.yaml`.
3. Tests run `SIE_MODE=replay`. To add a fixture: `SIE_MODE=record uv run pytest tests/<file> -k <test>` with `SIE_API_KEY` set in the environment. Commit the fixture; never commit the key.
4. A helper raising `NotImplementedError` means its SDK call shape isn't verified (Q3). Do T0 first; don't guess the API.
5. Check `runs/<case>/sie_calls.jsonl` after a run; `surya cost-report` must show your stage.
