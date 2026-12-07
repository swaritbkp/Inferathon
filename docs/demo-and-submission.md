# Demo and submission checklist (deadline 7 Dec 2026)

## Before recording
- [ ] `uv run surya warmup` (no cold starts on video; serverless cold loads can take a minute)
- [ ] `uv run surya demo --all` green in live mode; replay mode green from a clean clone with no key
- [x] Eval table + cost per case in README, from the latest run (replay; live cells marked [LIVE SIE RUN PENDING])
- [ ] Every screen shows "MOCK" on forms and "synthetic data" on the case list

## Video (≈3 min; owner records; OpenCode + Nemotron narration per owner's workflow)
1. 0:00 Problem in one line: about 3.3 lakh installs still waiting for subsidy (PIB) (Workflow line of README)
2. 0:20 C1: WhatsApp folder in → Hindi voice note transcribed → photos checked → ready → mock forms (final output, JSON shown)
3. 1:00 C2: messy names + crew's model text → ALMM match with confidence and explanation
4. 1:25 C3: blurred inverter serial, two OCRs disagree → no guess → Hindi message to crew (guard verdict visible)
5. 1:50 C4: module not on the approved list, no DCR declaration → hold with the MNRE source → Hindi reply to customer
6. 2:15 C5: customer sends a new passbook → approval queue + fraud flag; balance-payment request waits for approval
7. 2:40 SIE: model table (11 models, what was cut and why), cost per case, ablation numbers
8. 2:55 Closest product and what we do differently

## README must open with (exactly these four labels)
- **Workflow:** …  **Input:** …  **Action:** …  **Proof:** …  (template in `templates/readme-top.md`)

## Track 1 compliance (tick with evidence link)
- [x] Uses SIE (Serverless) — model table + call log — README → SIE models; `runs/<case>/sie_calls.jsonl`
- [x] ≥3 input formats, ≥2 languages — photo, PDF (C4), voice (C1, C3), text; hi + en
- [x] Typed records (schemas/) — `schemas/`, validated on write
- [x] Messy match with confidence; explicit no-match — C2, C4; `src/surya/match.py`
- [x] Rule decisions with explanation + citation — `rules/claims/`, `src/surya/rules.py`
- [x] Reply in person's language — `src/surya/replies.py`; eval reply language 10/10
- [x] Guard checks every outgoing message — `src/surya/guard.py`; E10 caught
- [x] Money waits for approval — `src/surya/approvals.py`; C5
- [x] JSON output — `runs/<case>/case_report.json`
- [x] 5 demo cases incl. messy match, ask-instead-of-guess, rule hold, final output — `surya demo --all` 5/5 (replay)
- [x] Closest existing product named — README → Closest existing products

## Submission (owner does every step; we only prepare)
- [ ] Platform/form and required fields confirmed from the event WhatsApp group or Luma (open question Q1)
- [ ] Repo **public** (required); LICENSE file Apache 2.0 or MIT (required); README has the line "Superlinked has permission to republish this project as an example." (required)
- [ ] No secrets in the repo; no secrets (`tools/scan_pii.py` + `git log -p | grep -i sie_` clean)
- [ ] Video link, team name same as Luma registration
- [ ] RSVP form (opens after Dec 3, closes Dec 5) for Kiro credits — owner's choice
