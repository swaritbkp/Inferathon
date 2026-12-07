# Demo script (≈3 min) — Surya Desk

All commands are Windows PowerShell, run from the repo root. Put the key in the shell only (`$env:SIE_API_KEY="..."` typed by hand), never in a file.

## 0. Before recording
The live verification is done (7 Dec; D-015 to D-018, `docs/language-smoke-test.md`). To show live calls again, put the key in the shell (or `.env`) and warm the models; cold loads take about a minute:
```powershell
$env:SIE_MODE="live"; uv run surya warmup --run
```
Then run the demo live (responses already seen are served from `.cache/sie/`, so a re-run costs almost nothing):
```powershell
$env:SIE_MODE="live"; uv run surya demo --all
```
Without a key, replay the recorded **live** responses (same results as live: C2 asks about the passbook name):
```powershell
$env:SIE_MODE="replay"; $env:SIE_FIXTURES="live"; uv run surya demo --all
```
```powershell
start runs\report\index.html
```
Reset the C5 decision before each take (the rejection persists in `runs/C5/approvals.json`):
```powershell
Remove-Item runs\C5\approvals.json -ErrorAction SilentlyContinue
```

Recording checklist: warm-up done within the last 10 minutes; the browser is zoomed to 125%; the terminal font is large; the index shows "synthetic data"; each form shows "MOCK — not submitted"; nothing on screen shows a key or `.env`.

## 1. Walkthrough
| Time | Show | Say |
|---|---|---|
| 0:00 | README top four lines | "About 3.3 lakh rooftops are still waiting for subsidy (PIB). Most delays are paperwork that is already sitting in the installer's WhatsApp." |
| 0:20 | `uv run surya demo --all` output → `index.html` → **C1** | WhatsApp folder in → Hindi voice note transcribed and translated → array, inverter and net-meter photos checked → ready_for_inspection → mock subsidy and net-metering forms (open the PDF, point at the MOCK stamp) → `runs/C1/case_report.json`. Balance-payment request waits in the approval queue. |
| 1:00 | **C2** page, Matches section | Crew's "pentaray 540 mono half cut" fits two approved models equally (reranker 0.9999 vs 0.9999); instead of guessing, the tie is settled by the DCR undertaking, which names PR-M540-HC → `MOCK-0417`. Names spelled three ways: the passbook's initials-only "H. K. Sandhu" scores 0.899 against a 0.90 bar, so live it asks instead of passing. |
| 1:25 | **C3** page, inverter check + replies | Blurred sticker: the serial read is not trusted (`ask`), never guessed → Hindi message to crew asking for a close-up; guard verdict "safe" shown next to it. |
| 1:50 | **C4** page, Checks section | Module not on the mock approved list, no DCR declaration, meter number given as consumer number → on_hold, each with its cited source (MNRE/ALMM). Hindi reply to customer. |
| 2:15 | **C5** page, Approvals | New passbook → bank change held with fraud flag; balance payment waits. Then in the terminal: `uv run surya approvals C5` and `uv run surya approve C5 C5-A-bank-change --reject`, then re-open the page. |
| 2:40 | README model table, Eval, Cost | 15 SIE Serverless models verified live, one job each; what was cut and why; $0.005 per case in metered credits; ablations (reranker 16/16 vs 15/16). |
| 2:55 | README "Closest existing products" | "They sell the system; we get it commissioned and the subsidy paid." |

## 2. If something breaks live
Switch to replay (no network). Synthetic fixtures give 5/5; add `$env:SIE_FIXTURES="live"` for the recorded live responses:
```powershell
$env:SIE_MODE="replay"; uv run surya demo --all
```
