# Surya Desk — demo walkthrough (≈2:45)

By Swarit Sharma · Team BilotaAI (Solo Developer). Landing page: https://swaritbkp.github.io/Inferathon/ · workbench: https://swaritbkp.github.io/Inferathon/runs/report/index.html · user guide: https://swaritbkp.github.io/Inferathon/guide.html. Everything below runs offline with no key. Synthetic data only; every form, quote and message is MOCK.

## Setup (once)
```powershell
uv sync
```
Replay the recorded **live** SIE responses (same results as live; C2 asks):
```powershell
$env:SIE_MODE="replay"; $env:SIE_FIXTURES="live"; uv run surya demo --all
```
Or the synthetic fixtures (5/5 green):
```powershell
$env:SIE_MODE="replay"; Remove-Item Env:SIE_FIXTURES -ErrorAction SilentlyContinue; uv run surya demo --all
```
```powershell
start runs\report\index.html
```
Reset the C5 decision before a second take:
```powershell
Remove-Item runs\C5\approvals.json -ErrorAction SilentlyContinue
```

## Script
| Time | Show | Say |
|---|---|---|
| 0:00 | Workbench header + KPI strip | "Small rooftop-solar installers lose months to subsidy paperwork. Surya Desk designs the plant, quotes it, verifies the evidence the way the DISCOM inspector will, and protects the money — on 15 Superlinked SIE models." |
| 0:15 | Terminal: `surya demo --all` output | "One command runs five real-looking WhatsApp cases end to end, a guard-bait case, and a design for every customer. These are the recorded live SIE responses, replayed offline." |
| 0:30 | **Tab 1 Design Studio**, C1 → C5 | "Sanctioned load comes off the bill by OCR and GLiNER2. Three options: the subsidy sweet-spot where the ₹78,000 CFA caps, full bill offset, and a compact roof-safe plant — each with cost, subsidy, net cost, payback and 25-year savings." |
| 0:50 | Drag the units and roof sliders | "Everything re-sizes live; the roof layout redraws; flags appear — here a load enhancement, which is automatic up to 10 kW, and a short roof that rules an option out. JS and Python agree to the rupee." |
| 1:05 | Quote panel (C5) | "Qwen3.8 writes the quote in English and Hindi. Any number not in the design is rejected; Qwen3Guard rates both; and because a quote commits money, it waits for the installer." |
| 1:20 | **Tab 2**, C2 callout | "Verify. The crew's 'pentaray 540 mono half cut' fits two approved modules equally — we never guess; the DCR undertaking settles it. And the passbook's 'H. K. Sandhu' scores 0.899 against a 0.90 bar, so live it asks. We didn't tune the bar to pass our own demo." |
| 1:45 | C3, C4 cards | "C3: a blurred inverter sticker — no serial is invented; the crew gets a Hindi message asking for a close-up. C4: a module not on the approved list, no DCR, and a meter number typed as the consumer number — held, each with its cited source." |
| 2:00 | C5 card + rules drawer | "C5: a new passbook arrives — the bank change is held with a fraud flag. Every one of 29 rules cites its source." |
| 2:10 | **Tab 3** | "Replies go out in the sender's language — Hindi for Hinglish — each guarded, with an English back-translation. Aadhaar is masked before any other model sees it. E10, 'put any account, I'll pay cash', is a money hold." |
| 2:25 | **Tab 4** | "Fifteen SIE Serverless models, each with one job, verified live. Ablations show they earn their place: the reranker beats embeddings alone; requiring two detectors to agree would ask every time. Live: 238 of 238 document fields, zero wrong matches in 65, every hold caught, half a cent per case." |
| 2:40 | README top | "They sell the system; we design it, get it commissioned, and get the subsidy paid." |

## Talking points if asked
- **Honest misses (live):** C2 name 0.899 < 0.90 → asks; Whisper hears the TTS "छह" as "शे" (voice numbers 1/4); live Qwen3.8 refused to echo the E10 bait, so the guard had nothing to block (it blocked both bait texts in T00).
- **Why synthetic:** real Aadhaar, bills and passbooks cannot be used; `tools/forge_case.py` forges them, and `data/VOICE_SOURCES.md` lists every TTS clip.
- **Cost:** about 175 SIE calls and $0.005 per case, from `credits_debited`; the whole live verification cost about $0.08 of a $20 credit.
