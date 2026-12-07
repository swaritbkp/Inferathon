# Surya Desk user guide

Built by **Swarit Sharma · Team BilotaAI (Solo Developer)** for the Superlinked × GeekRoom Infer-a-Thon, Track 1.
Landing page: https://swaritbkp.github.io/Inferathon/ · Repository: https://github.com/swaritbkp/Inferathon (MIT) · Scheme reference: https://swaritbkp.github.io/Inferathon/scheme.html (`docs/PM_SURYA_GHAR_SCHEME.md`)

<!-- VIDEO_URL_START -->Demo video (4:10): https://youtu.be/YcDigfrVUgY<!-- VIDEO_URL_END -->

The 4:10 film opens on a fresh live SIE Serverless run of C4 and C5 (7 Dec 2026: 350 calls across 11 models, $0.0102), separate from the 16-case live eval, then walks through all 15 models and the interactive workbench.

Everything in this repository is synthetic: every document, photo, name and number is forged, every voice note is synthetic text-to-speech, and every form, quote and message is a MOCK.

## 1. What Surya Desk does, and what it never does

Surya Desk is a subsidy desk for small PM Surya Ghar rooftop-solar installers. It runs the whole lifecycle of one customer:

| Stage | What happens |
|---|---|
| **Design** | Reads the sanctioned load and category off the electricity bill, then sizes three costed options (Subsidy Sweet-Spot, Full Bill Offset, Compact Roof-Safe) with the 3-tier central subsidy (CFA), payback, 25-year savings and a to-scale roof blueprint. The module comes from the mock ALMM list. |
| **Quote** | Drafts the customer quote in English and Hindi. Every number must come from the design; a guard model rates both languages; the quote waits for the installer. |
| **Verify** | Reads the installer's WhatsApp trail (bill, Aadhaar, passbook, site photos, Hindi/Hinglish voice notes) the way the DISCOM inspector will, matches messy names and numbers with a confidence score, applies 22 cited rules and fills MOCK subsidy and net-metering forms. |
| **Protect** | Replies go out in the sender's language and are guarded; PII is masked first; quotes, payments and bank-account changes wait for the installer, with a fraud flag where it fits. |

**Non-goals, enforced in code and tests:**
- It never submits anything to a government portal (there is no portal code; `tests/test_no_network.py` allows network access only in `src/surya/sie_client.py`).
- It never messages a real person: replies go to `runs/outbox/` stamped "MOCK — not sent".
- It never certifies electrical safety.
- It never guesses below a threshold: it asks, or marks the item for a person.

## 2. Two-minute judge evaluation

### Online, nothing to install
1. Open the landing page: https://swaritbkp.github.io/Inferathon/
2. Click **Open Interactive Workbench** (https://swaritbkp.github.io/Inferathon/runs/report/index.html). Tab 1 **Design Studio**: pick "C4" under "Or import a case" to see the **Non-ALMM Auto-Rescue** badge, then try the 2 / 3 / 5 kW presets and **Print or save the quote**.
3. Tab 2 **Verify & fraud**: the C2 callout shows the name score 0.899 against the 0.90 bar (it asks instead of passing); the C5 callout toggles **Before / After** `surya approve C5 C5-A-bank-change --reject`.
4. Tab 4 **SIE trace & scale**: per-stage SIE calls, cost and latency for C1–C5, the ablations, and the scale projection. Then open the **11-slide deck** (slide 6 lists all 15 models, their role and why each was selected): https://swaritbkp.github.io/Inferathon/deck.html

### Offline, about 60 seconds, no key
PowerShell:
```powershell
uv sync
```
```powershell
$env:SIE_MODE="replay"; $env:SIE_FIXTURES="live"; uv run surya demo --all
```
```powershell
start runs\report\index.html
```
Bash:
```bash
uv sync
SIE_MODE=replay SIE_FIXTURES=live uv run surya demo --all
start runs/report/index.html   # macOS: open, Linux: xdg-open
```
`SIE_FIXTURES=live` replays the recorded live SIE responses (C2 asks, exactly as it did live). Leave it out to replay the synthetic fixtures, where all 5 demo cases match their answer keys.

**Where each claim can be checked:**

| Claim | File |
|---|---|
| Live metrics (238/238 fields, 0/65 false accepts, 9/9 holds, 14/16 readiness, $0.00496 per case, 3.6 s per case) | `docs/eval-live.json` |
| Latest eval table | `docs/eval-latest.md` |
| Every SIE call with stage, model, latency, cost, cache hit | `runs/<case>/sie_calls.jsonl` |
| Every rule and its source | `rules/claims/*.yaml` |
| Only one module touches the network | `tests/test_no_network.py` |
| No model sees the full dossier: stateless per-call inference, `superlinked/pii-redact` first, no portal egress | `src/surya/sie_client.py`, `tools/scan_pii.py` (= 0) |
| Fresh live C4 + C5 capture shown in the demo video | `video/data/live_telemetry.json` |

## 3. Installer guide

### Design a plant and print the quote
For any household, without a case folder:
```powershell
$env:SIE_MODE="replay"; uv run surya design --bill-kwh 400 --roof-sqft 450 --load-kw 5 --tariff 7.5 --city Hisar
```
For a case whose bill has been read: `uv run surya design C1` (writes `runs/C1/design.json`).

In the workbench, Tab 1 has presets (2 kW compact, 3 kW subsidy sweet-spot, 5 kW AC-heavy home, which are illustrative), sliders for monthly units, roof area, sanctioned load and tariff, and **Print or save the quote**, which prints a one-page English + Hindi quote with the roof blueprint, stamped MOCK. Sizing figures marked as assumptions are planning figures, not official numbers.

### Run a WhatsApp export
1. Export the chat from WhatsApp with media. Put it in `data/cases/<CASE_ID>/whatsapp/`: `_chat.txt`, the photos, PDFs and voice notes (`.opus`) next to it.
2. Add `contacts.yaml` in the same folder, naming each sender's role:
   ```yaml
   case_id: C9
   contacts:
     Customer Name: customer
     Crew Name: crew
     Office: office
   ```
   A `data/cases/<CASE_ID>/case.yaml` with `case_id`, `synthetic: true` and the same contacts is recommended; the bundled cases also keep their answer key there.
3. Run it: `uv run surya run <CASE_ID>`. A new case needs `SIE_MODE=live` and `SIE_API_KEY` in the shell: replay mode only has recorded responses for the bundled cases.

Use synthetic or consented, masked data only. Aadhaar is always masked to the last 4 digits in every output.

### The four readiness states

| Readiness | Meaning | What to do |
|---|---|---|
| `ready_for_inspection` | Every check passes (C1). | Book the inspection; the balance payment still waits for your approval. |
| `needs_fixes` | Something must be resent or clarified (C2: name match below the bar; C3: inverter serial unreadable). | Send the drafted reply in `runs/outbox/<case>/` yourself after reading it. |
| `on_hold` | A rule blocks the claim (C4: module not on ALMM, no DCR, meter number typed as consumer number). | Fix the cause; for a non-ALMM module, Design Studio proposes an approved one (C4 auto-rescue: SOLARX SX-M550-MONO → MOCK-0417 PENTARAY PR-M540-HC). |
| `hold_money` | Money or a bank change waits for a person (C5, E10). | Phone the customer on a number you already have, then approve or reject. |

### Approvals
```powershell
uv run surya approvals C5
```
```powershell
uv run surya approve C5 C5-A-bank-change --reject
```
```powershell
uv run surya approve C1 C1-A-balance-payment --amount 25000
```
Approval IDs come from `runs/<case>/approvals.json`. A fraud-flagged money item cannot be approved. Rejecting the C5 bank change keeps the account first on file; the balance payment still waits. To reset the demo, delete `runs/C5/approvals.json` and run the demo again.

## 4. CLI reference

All commands are `uv run surya <command>`; `--help` on any command prints the same flags as below (from `src/surya/cli.py`).

| Command | Arguments and flags | What it does |
|---|---|---|
| `demo` | `--all` | C1 (or C1–C5 + E10 guard bait and their designs with `--all`), checked against the answer keys; writes the report. |
| `run` | `CASE_ID` | Full pipeline for one case. |
| `design` | `[CASE_ID]` `--bill-kwh` `--roof-sqft` `--load-kw` `--tariff` `--city` | Design Studio: a case, or a standalone household. |
| `approvals` | `CASE_ID` | List approvals and their status. |
| `approve` | `CASE_ID APPROVAL_ID` `--reject` `--amount N` | Approve or reject one held item. |
| `report` | `[CASE_ID]` | Rebuild `case_report.json` and the HTML report from existing artefacts. |
| `eval` | `--ablate` `--cases C1,C2` `--mode replay\|live\|record` `--no-log` | Score C1–C5 + E1–E11 against the answer keys; `--ablate` adds the model ablations. |
| `cost-report` | `[CASE_ID]` `--json` | Totals from `runs/*/sie_calls.jsonl`. |
| `warmup` | `--mode` `--run` | With `--run` in live/record mode, runs C1 once to load every model (spends credits). |
| `ingest`, `classify`, `ocr`, `translate`, `redact`, `extract`, `photo-check`, `voice`, `match`, `decide`, `forms` | `CASE_ID` plus `--out` and input overrides; `photo-check` adds `--declared-count`, `--site-latlon`; `decide` adds `--changed` | One pipeline stage each. |

**SIE modes:**

| Mode | PowerShell | Bash |
|---|---|---|
| Replay synthetic fixtures (default, no key) | `$env:SIE_MODE="replay"` | `export SIE_MODE=replay` |
| Replay recorded live responses (no key) | `$env:SIE_MODE="replay"; $env:SIE_FIXTURES="live"` | `export SIE_MODE=replay SIE_FIXTURES=live` |
| Live SIE Serverless (spends credits) | `$env:SIE_MODE="live"` plus `SIE_API_KEY` | `export SIE_MODE=live` plus `SIE_API_KEY` |
| Record live responses as fixtures | `$env:SIE_MODE="record"` plus `SIE_API_KEY` | `export SIE_MODE=record` plus `SIE_API_KEY` |

To clear the live-fixture switch in PowerShell: `Remove-Item Env:SIE_FIXTURES`.

## 5. Output map

| Path | Contents |
|---|---|
| `runs/<case>/case_report.json` | The structured result: readiness, every verdict with its reason code and citation, matches, approvals (`schemas/case_report.schema.json`). |
| `runs/<case>/design.json` | Three sized options, the recommendation, the module pick, the bilingual quote and its guard verdicts. |
| `runs/<case>/sie_calls.jsonl` | One line per SIE call: stage, model, latency, metered cost, cache hit, retries. |
| `runs/<case>/forms/*.pdf` (+ `.json`) | MOCK subsidy and net-metering applications, stamped "MOCK — not submitted". |
| `runs/<case>/approvals.json` | Held items and decisions. |
| `runs/outbox/<case>/` | Drafted replies, stamped "MOCK — not sent". |
| `runs/report/index.html` | The four-tab workbench; one page per case next to it. |

## 6. FAQ and troubleshooting

**Why does C2 ask instead of passing?** The passbook says "H. K. Sandhu". Live, BGE-M3 scores the name 0.899 against a 0.90 bar, so the desk asks the customer for the passbook page with the full name. The bar was not lowered to make the demo pass (D-018). That is why live readiness is 14/16 and 4 of 5 demo cases match.

**Why was Punjabi dropped?** The live language smoke test (D-T00) showed SIE's Whisper returns no language tag without a hint and echoes the hint otherwise, so a Punjabi voice note cannot be told apart from Hindi; the translator does not list Punjabi either. Supported languages are English and Hindi/Hinglish (D-019). Text in any other script is never translated; it gets the ask path.

**Synthetic fixtures or live recordings?** `tests/fixtures/sie/` holds synthetic replay responses (all 5 demo cases match). `tests/fixtures/sie-live/` holds the responses recorded from the live SIE Serverless run, selected with `SIE_FIXTURES=live`. Neither needs a key or the network.

**Hindi shows as boxes or question marks in Windows PowerShell.** The CLI switches its own output to UTF-8. If your terminal font still cannot draw Devanagari, use Windows Terminal, or run `chcp 65001` first. The HTML report always renders Hindi correctly.

**Live mode and the key.** Put `SIE_API_KEY` in your shell or in a git-ignored `.env` (copy `.env.example`); never commit it. In Git Bash: `set -a; source <(tr -d '\r' < .env); set +a`. The key is read only by `src/surya/sie_client.py` and is never logged. Live calls cost credits: the whole live verification was 722 paid calls, about $0.08 of a $20 credit.

**Cost and speed.** Measured live: $0.00496 per case (about ₹0.42 at ₹85/$) over about 175 SIE calls, 3.6 s per case on average. Monthly figures for more installers are projections from that measured cost, not a load test.
