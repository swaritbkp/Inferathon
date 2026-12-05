# SIE usage (Serverless only — owner's decision, 1 Dec 2026)
- No self-hosting. Every model call goes to **SIE Serverless**. The SDK reads `SIE_API_KEY` from the environment and, with no base URL, connects to `https://api.superlinked.com` (per Superlinked's Serverless quickstart, read 1 Dec 2026). `SIE_BASE_URL` overrides only if Superlinked tells us to.
- Use a **US-region key**; the quickstart says EU keys cannot run inference yet.
- One client: `src/surya/sie_client.py`. Nothing else imports `sie_sdk`.
- Modes (`SIE_MODE`): `live` (real calls), `replay` (read recorded responses from `tests/fixtures/sie/`, no network, no credits), `record` (live + save responses). Tests and CI use `replay`. A missing fixture in replay mode is a test failure, not a silent live call.
- Every live call logs: stage, model, latency ms, input size, cache hit, HTTP status, retry count, and cost if the API returns it, to `runs/<case>/sie_calls.jsonl`. `surya cost-report` sums per case and per model. If per-call cost is not in the response, estimate from the console's price list (`config/prices.yaml`, filled by the owner from the console) and label it "estimated".
- Retries: honour `Retry-After` on 429 and 503 (cold model loads can take a minute or more; a brand-new key can return `503 KEY_STATE_UNAVAILABLE`, which SDK 0.11.1 does not retry). Max 5 attempts.
- Warm-up: `surya warmup` pings each configured model once before a demo so the video has no cold starts.
- Cache: content-hash cache in `.cache/sie/` so re-runs do not spend credits.
- The key is never written to any file in the repo or pasted into a chat. It lives in the shell environment or the cloud environment's settings.
