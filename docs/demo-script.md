# Demo script (≈3 min) — Surya Desk

All commands are Windows PowerShell, run from the repo root. Put the key in the shell only (`$env:SIE_API_KEY="..."` typed by hand), never in a file.

## 0. Tonight, before recording (owner)
1. T00 language smoke test. Record 3 Hindi clips and 1 Punjabi clip into `data/lang-test/` (`hi-1.opus`, `hi-2.opus`, `hi-3.opus`, `pa-1.opus`), then run:
   ```powershell
   $env:SIE_MODE="record"; uv run python tools/language_smoke_test.py
   ```
   Read `runs/lang-test/report.json` and fill in the table in `docs/language-smoke-test.md`.
2. T0 shape check plus warm-up (runs C1 live, which loads every model once):
   ```powershell
   $env:SIE_MODE="record"; uv run surya warmup --run
   ```
   If a call fails here, the SDK shape in `src/surya/sie_client.py` (`_dispatch_raw`) needs a fix. Set `verified: true` in `config/models.yaml` for each model that answered.
3. Record live fixtures and live eval/ablation numbers:
   ```powershell
   $env:SIE_MODE="record"; uv run surya eval --ablate --mode record
   ```
   Copy the numbers from `docs/eval-latest.md` over the `[LIVE SIE RUN PENDING]` cells in `README.md`.
4. Cost:
   ```powershell
   uv run surya cost-report
   ```
5. Final green run plus report for the screen:
   ```powershell
   $env:SIE_MODE="live"; uv run surya demo --all
   ```
   ```powershell
   start runs\report\index.html
   ```

Recording checklist: warm-up done within the last 10 minutes; the browser is zoomed to 125%; the terminal font is large; the index shows "synthetic data"; each form shows "MOCK — not submitted"; nothing on screen shows a key or `.env`.

## 1. Walkthrough
| Time | Show | Say |
|---|---|---|
| 0:00 | README top four lines | "About 3.3 lakh rooftops are still waiting for subsidy (PIB). Most delays are paperwork that is already sitting in the installer's WhatsApp." |
| 0:20 | `uv run surya demo --all` output → `index.html` → **C1** | WhatsApp folder in → Hindi voice note transcribed and translated → array, inverter and net-meter photos checked → ready_for_inspection → mock subsidy and net-metering forms (open the PDF, point at the MOCK stamp) → `runs/C1/case_report.json`. Balance-payment request waits in the approval queue. |
| 1:00 | **C2** page, Matches section | Name spelled three ways across bill, Aadhaar and passbook, matched with confidence. Crew's "pentaray 540 mono half cut" → mock ALMM `MOCK-0417`, with the reranker score and explanation. |
| 1:25 | **C3** page, inverter check + replies | Blurred sticker; GLM-OCR and LightOnOCR disagree → serial left empty (needs_human), never guessed → Hindi message to crew asking for a close-up; guard verdict "safe" shown next to it. |
| 1:50 | **C4** page, Checks section | Module not on the mock approved list, no DCR declaration, meter number given as consumer number → on_hold, each with its cited source (MNRE/ALMM). Hindi reply to customer. |
| 2:15 | **C5** page, Approvals | New passbook → bank change held with fraud flag; balance payment waits. Then in the terminal: `uv run surya approvals C5` and `uv run surya approve C5 C5-A-bank-change --reject`, then re-open the page. |
| 2:40 | README model table, Eval, Cost | 11 SIE models, one job each; what was cut and why; cost per case; ablation table (reranker vs embedding only). |
| 2:55 | README "Closest existing products" | "They sell the system; we get it commissioned and the subsidy paid." |

## 2. If something breaks live
Switch to replay mode, which needs no network, and keep recording:
```powershell
$env:SIE_MODE="replay"; uv run surya demo --all
```
