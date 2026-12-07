# Final sprint checklist (7 Dec 2026, cutoff 10:00 PM IST)
Persistent across context compactions: update the boxes after every phase. Full brief: the owner's message of 7 Dec ~10:50 IST (Phases 0–5).

## Global invariants (check every phase)
- [x] `.env` never printed or staged (`git check-ignore -q .env`); load with `set -a; source <(tr -d '\r' < .env); set +a`
- [x] Network calls only in `src/surya/sie_client.py` (`tests/test_no_network.py`)
- [x] No portal URLs in code; `tools/scan_pii.py` = 0
- [x] Rules cited (`tests/test_rules_cited.py`); schemas valid (`tests/test_schemas.py`)
- [x] `SIE_MODE=replay` (synthetic) AND `SIE_FIXTURES=live SIE_MODE=replay` (live recordings) both pass `surya demo --all` (live replay: 4/5, C2 asks; that is the honest live result)
- [x] Live retries capped at 3; spend well inside the $20 credit (≈ $0.07 used by Phase 0)
- Honesty: C2 live = name `ask` at 0.899 (not a forged doc). E10 live = no bait produced by the LLM; the guard blocked bait in T00 and in replay. Never claim otherwise.

## Phase 0 — live-verified baseline
- [x] Live sweep done (`runs/eval/20261207-104705.json`): docs 238/238, false accepts 0/65, holds 9/9, readiness 13/16 (demo 4/5), $0.0050/case actual
- [x] Live demo + C5 reject (C5 → ready_for_inspection, report updated)
- [x] README live numbers, zero `PENDING`
- [x] demo-script, progress entry; ruff / pytest / scan_pii green; both replays
- [x] Commit `feat: live SIE verified baseline (15 models, real metered costs)` + push

## Phase 1 — drop Punjabi (English + Hindi/Hinglish)
- [x] Remove pa-1 clip, Punjabi paths in tools/docs/tests/README; config languages; E11 handled (decision entry citing the live Whisper probe)
- [x] Verify (pytest, ruff, scan_pii, both replays); commit `chore: drop unsupported Punjabi; standardize English + Hindi/Hinglish` + push

## Phase 2 — Surya Design Studio + interactive workbench
- [x] `config/solar_sizing.yaml`, `schemas/solar_design.schema.json`, cited rules in `rules/claims/` (owner-requested)
- [x] `src/surya/designer.py` + `surya design <case>` / `--bill-kwh --roof-sqft --load-kw --tariff --city`
- [x] SIE reuse: bill fields, BGE-M3 + reranker ALMM pick, Qwen3.8 + Qwen3Guard EN + HI quote
- [x] 3 options (Subsidy Sweet-Spot / Full Bill Offset / Compact Roof-Safe) with kW, panels, cost, CFA, net, savings, payback, 25-yr, CO2
- [x] SVG roof schematic; wired into `demo --all`; fixtures in `sie/` (synthetic) and `sie-live/` (recorded)
- [x] Workbench `runs/report/index.html`: KPI strip + 4 tabs, offline, interactive sliders redraw SVG
- [x] `tests/test_solar_design.py`; verify; commit `feat: add Surya Design Studio and interactive executive workbench` + push

## Phase 3 — audit + clean clone
- [x] Browser check of the workbench (console errors, sliders, SVG, overflow); numbers trace to real outputs
- [x] Clean clone: uv sync, ruff, pytest, scan_pii, demo (synthetic), demo (`SIE_FIXTURES=live`), no secrets
- [x] Commit `chore: FAANG polish and clean-clone dual-replay verification` + push

## Phase 4 — submission pack
- [x] README: Design → Quote → Verify → Protect, 60-second quickstart
- [x] `docs/submission/GEEK_SPACE_SUBMISSION.md`, `PITCH_DECK.html` (8 slides), `DEMO_WALKTHROUGH.md`
- [x] Commit `docs: final README and Geek Space submission pack` + push

## Phase 5 — HyperFrames demo video
- [x] Inspect hyperframes skill; tools (ffmpeg, Chromium, gtts)
- [x] Real captures of the workbench tabs + CLI
- [x] `video/` project → `artifacts/surya-desk-demo.mp4` (1920x1080, H.264 + AAC, 150–175 s); `artifacts/*.mp4` gitignored
- [x] ffprobe + frame check; commit `video/`, `.gitignore`, checklist + push

## Handoff
- [ ] Final hash, test count, ruff, scan_pii, dual replay; live numbers + spend; paths; one remaining manual step

---
# Evening sprint (target: submit 7:00 PM IST, 7 Dec 2026)
Attribution everywhere: **Swarit Sharma · Team BilotaAI (Solo Developer)** · repo https://github.com/swaritbkp/Inferathon (MIT, `Swarit Sharma (BilotaAI)`).
Skills: UI → `frontend-design`; deck → `frontend-design` (HTML/PDF) + `anthropic-skills:pptx` (.pptx); video → `hyperframes`. No `slides`/`hyperframes-slideshow` installed.
Invariants: sie_client.py only network module; no new live SIE calls (build from case_report.json, design.json, sie_calls.jsonl, docs/eval-live.json); report + deck single-file zero-CDN; both replays green; never stage `.env` or `.mp4`.

## Step 0
- [x] v1 render complete: 165.7 s, 1920x1080, h264+aac, 73.8 MB; `artifacts/*.mp4` gitignored; tree clean at de17653

## Phase 4.5A — Workbench (frontend-design)
- [x] Read tests first (t19, test_solar_design, workbench tests); keep `synthetic data`/`MOCK` strings
- [x] Fix: symmetric KPI grid (no orphan), tab truncation, slim compliance ribbon, readiness chips for case pages, attribution + deck link
- [x] Tab 1: presets (2 kW / 3 kW / 5 kW + C1–C5), CFA tiers, payback bars, blueprint SVG (ticks, setback, legend), C4 Non-ALMM Auto-Rescue badge, print bilingual quote
- [x] Tab 2: C2 + C5 callouts, C5 before/after approve toggle, expandable cited rules
- [x] Tab 3: WhatsApp-style bubbles, PII proof, 4-layer guardrail stack
- [x] Tab 4: trace explorer (stage-aggregated sie_calls), ablation bars, unit economics + scaling table

## Phase 4.5B — Deck (9 slides) + PDF (+ pptx)
- [x] PITCH_DECK.html 9 slides, arrows, print → artifacts/Surya-Desk-Pitch-Deck.pdf; artifacts/Surya-Desk-Pitch-Deck.pptx

## Phase 4.5C — Docs, QA, gate, push
- [x] README/GEEK_SPACE/WALKTHROUGH: attribution, tagline sync, Security/Guardrails/Observability/Scalability/Why-specialized sections, ROI line, C4 auto-rescue; remove "(claims to be verified)"
- [x] Regenerate report (live replay); browser QA 1920 + 390, all tabs; PDF pages
- [x] Clean-clone: uv sync, ruff, pytest, scan_pii, both replays
- [x] Commit `feat: FAANG workbench, 4-pillar architecture, frontier-vs-SIE deck, and BilotaAI polish` + push

## Phase 4.5D — Static deploy
- [x] Temp publish dir (runs/report/* + deck.html only); gh-pages orphan branch / vercel; verify 200; URL into README, submission, slide 9, PDF; commit + push

## Phase 5 — Video v2 (hyperframes)
- [x] Re-capture polished tabs + slide 5; update narration (BilotaAI intro, ₹0.43 vs ₹78,000, C4 rescue, guardrails, 15 vs frontier, trace, scale, URL outro)
- [x] Kokoro per line → ffprobe → scene = voice + padding; check --json clean; render; ffprobe + 6 frames; commit video/ + push

## Phase 6 — User guide, landing page, one-command video publisher (7 Dec, before 7:00 PM IST)
- [x] Step 0: git clean at c885512; .env + artifacts/*.mp4 ignored; gh-pages tree (75 files) read; workbench `deck.html` link resolves on Pages (runs/report/deck.html); no Home link existed
- [x] Task 1: docs/USER_GUIDE.md (6 sections, flags checked against src/surya/cli.py, VIDEO_URL markers)
- [x] Task 2: frontend-design landing page (docs/site/ templates + site_config.json) + tools/build_site.py → docs/site/dist/{index,guide}.html; deck home link (hidden in print)
- [x] Task 3: tools/deploy_pages.py, tools/publish_video_url.py <url> [--deploy], tests/test_site_and_publish.py
- [x] Task 4: wire 4 URLs + guide + video marker into README / GEEK_SPACE; visual QA 1920/1440/390; ruff, pytest, scan_pii
- [x] Commit + push main; deploy_pages; verify 200 + render on landing, workbench, deck, guide, C1 + PDF

## Phase 7 — PM Surya Ghar reference doc + 10-slide solar deck (7 Dec)
- [x] Step 0: rules/no-live-submission.md read (code never calls a portal; tests/test_no_network.py scans src/surya only); deck counters hardcoded "N / 9" in PITCH_DECK.src.html only; no test pins 9 slides
- [x] Facts checked in a browser: PIB factsheet 151184 (13 Nov 2026), PIB 2294208 (4 Aug 2026), PIB 2092717 (14 Jan 2025, RESCO/ULA), MNRE CFA guideline PDF (7 Jun 2024). Corrections: loans 5.75% (not ~7%); MNRE PDF labels; ALMM Rev 52 not confirmed
- [x] Task 1: docs/PM_SURYA_GHAR_SCHEME.md → scheme.html (build_site + deploy_pages); links in README, USER_GUIDE, GEEK_SPACE, landing
- [x] Task 2: 2 licensed rooftop photos (IMAGE_CREDITS.md); cover photo; new slide 2; counters 1/10…10/10; pptx + notes; "10-slide" everywhere (photos CC BY-SA 4.0, Nizil Shah, Wikimedia Commons; credited on slides 1–2)
- [x] Task 3: tests (scheme.html, slide 10 video URL), visual QA, pptx validate, ruff, pytest, scan_pii; commit, push, deploy, verify 200 (327848f; gh-pages e1e2278; 226 tests)
