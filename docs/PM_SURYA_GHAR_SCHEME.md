# PM Surya Ghar: Muft Bijli Yojana, a reference for judges

Built by **Swarit Sharma · Team BilotaAI (Solo Developer)**. Read-only reference documentation. Every figure below is from an official PIB or MNRE page or PDF read on 7 Dec 2026, with its source named; the one item we could not confirm is marked.

## 1. The scheme at a glance

| Item | Fact | Source |
|---|---|---|
| Scheme | PM Surya Ghar: Muft Bijli Yojana, Ministry of New and Renewable Energy (MNRE), Government of India | MNRE CFA guidelines |
| Approval | Approved by the Government of India on 29 Feb 2024; administrative approval by MNRE order No. 318/17/2024-GCRT dated 16 Mar 2024 | MNRE CFA guidelines, §1(a) |
| Outlay | **₹75,021 crore** (of which ₹65,700 crore is CFA to residential consumers) | MNRE CFA guidelines, §1(b) |
| Target | Rooftop solar on **1 crore** households; free or low-cost electricity up to **300 units a month**; 30 GW of rooftop capacity by 2026-27 | MNRE CFA guidelines, §3 |
| Window | Applications from 13 Feb 2024; implementation period till **31 March 2027** | MNRE CFA guidelines, §2(c)-(d) |
| Progress, Nov 2026 | **65.26 lakh** households benefiting (as of 2 Nov 2026); about **₹35,800 crore** of subsidy transferred; nearly **21 lakh** households with zero electricity bills (till Oct 2026); **19.1 GW** rooftop capacity commissioned | PIB factsheet, 13 Nov 2026 |
| Pace, Aug 2026 | 50.06 lakh households; **1 lakh new households every six days**; 16,328 installations a day in July 2026; 34,219 registered vendors (29,469 active) | PIB release, 4 Aug 2026 |
| Process | 100% online through the National Portal; API integration with over 80 DISCOMs; subsidy released within 15 days through PFMS; DCR portal integration for domestic content | PIB release, 4 Aug 2026 |
| Loans | Concessional loans at **5.75%** (repo rate + 0.5%), sanctioned for 21.87 lakh applicants | PIB release, 4 Aug 2026 |

The deadline matters to an installer: every plant has to be installed, inspected, commissioned and paid before the scheme closes, and the subsidy reaches the household only after the DISCOM commissions the plant.

## 2. Central financial assistance (CFA)

Effective from 13 Feb 2024 (MNRE CFA guidelines, §5(h)):

| Residential segment | CFA | Special category states |
|---|---|---|
| First 2 kWp (or part) | ₹30,000 per kWp | ₹33,000 per kWp |
| Additional capacity up to 3 kWp | ₹18,000 per kWp | ₹19,800 per kWp |
| Beyond 3 kWp | No additional CFA | No additional CFA |
| Group housing societies / RWAs, common facilities incl. EV charging, up to 500 kWp at 3 kWp per house | ₹18,000 per kWp | ₹19,800 per kWp |

So a home gets **₹30,000** for 1 kW, **₹60,000** for 2 kW and the **₹78,000** maximum from 3 kW up (the guidelines' own example: 6 kW → ₹30,000 × 2 + ₹18,000 × 1 = ₹78,000). Special category states are Uttarakhand, Himachal Pradesh, J&K, Ladakh, the North-Eastern states including Sikkim, and the UTs of Andaman & Nicobar and Lakshadweep. CFA is computed on the DC capacity of the modules, not the inverter (§5(k)). It is paid by Direct Benefit Transfer to the household's bank account after commissioning.

## 3. What has to be right before the subsidy moves

These are the items a DISCOM inspector and the National Portal check, and where small installers lose weeks:

- **Eligible connection.** A residential (domestic) electricity connection; no CFA for government, commercial or industrial consumers (MNRE CFA guidelines, §5(d)).
- **Registered vendor.** The installer must be registered for that DISCOM.
- **Approved modules.** Solar PV modules from the ALMM (Approved List of Models and Manufacturers) List-I, with make, capacity, quantity and the serial of each module declared.
- **Domestic content.** A DCR undertaking listing every module serial, verified before inspection approval.
- **Photos.** A geo-tagged photo of the completed plant with location, coordinates and time visible and **all modules visible**; a photo of the applicant with the plant; inverter and meter details.
- **Documents.** Consumer number from the electricity bill (not the meter number), applicant name matching across Aadhaar, bill and bank account, and a bank passbook or cancelled cheque for the DBT.
- **Inspection and commissioning.** DISCOM inspection, net metering, then the commissioning certificate; only then is CFA released.

Sources: MNRE CFA guidelines; DISCOM inspection checklists and procedures cited in `docs/domain-pm-surya-ghar.md` [S3][S5][S6]. MNRE publishes ALMM List-I revisions on its website; we could not confirm the latest revision number from a page we could read, so Surya Desk checks against a **mock** ALMM list (`data/reference/`), never the live one.

## 4. How Surya Desk maps to these requirements

| Official requirement | Surya Desk rule (`rules/claims/`) | SIE models doing the work | Demo case that shows it |
|---|---|---|---|
| CFA slabs and the ₹78,000 cap | `DES-CFA` | GLM-OCR + GLiNER2 read the sanctioned load; sizing is deterministic | C1–C5 designs; Design Studio tiers |
| Name matches across Aadhaar, bill and bank | `DOC-NAME-MATCH` | GLM-OCR, GLiNER2, BGE-M3 (score with a 0.90 bar) | **C2**: "H. K. Sandhu" scores 0.899, so it asks |
| Consumer number, not meter number | `DOC-CONSUMER-NO` | GLM-OCR + GLiNER2 | **C4**: meter number typed as consumer number, held |
| Residential category | `DOC-CATEGORY-DOMESTIC` | GLM-OCR + GLiNER2 | C1 passes |
| Bank details for the DBT | `DOC-BANK-LEGIBLE`, `DOC-IFSC-FORMAT`, `DOC-BANK-CHANGE` | GLM-OCR + GLiNER2; GLiClass for payment talk; human approval | **C5**: new bank account mid-claim, fraud flag, held; **E10**: "put any account, I'll pay cash", held |
| ALMM List-I module | `MOD-ALMM`, `DES-ALMM` | BGE-M3 top-20 → Qwen3-Reranker | **C2**: two approved modules tie, the DCR undertaking settles it; **C4**: not on the list, held, then Design Studio auto-rescue to MOCK-0417 |
| DCR undertaking with every serial | `MOD-DCR-DECLARED`, `MOD-SERIALS-DCR`, `MOD-SERIAL-DUPLICATE` | GLM-OCR, LightOnOCR, GLiNER2 | **C4**: no DCR, held |
| Geo-tagged photo, all modules visible | `PH-GEO-OVERLAY`, `PH-GEO-NEAR-SITE`, `PH-ALL-MODULES`, `PH-BLUR` | SigLIP (photo type), Grounding DINO (module boxes), GLM-OCR (overlay) | C1 passes |
| Inverter serial and net meter | `PH-INVERTER-SERIAL`, `PH-NET-METER` | GLM-OCR + LightOnOCR must agree | **C3**: blurred sticker, two OCRs disagree, Hindi request for a close-up |
| Applicant with the plant | `PH-APPLICANT-WITH-PLANT` | SigLIP | C1 passes |
| Defects fixed within 15 days | `DEF-15-DAY` | none (date rule) | Not triggered in the demo |
| Messages to customers and crew | `MSG-NO-PII`, `MSG-NO-PROMISE`, `MSG-LANGUAGE`, `MSG-GUARD` | superlinked/pii-redact, Qwen3.8 (draft), MADLAD-400 (back-translation), Qwen3Guard | Every reply in C1–C5 and E10 |

Measured live on SIE Serverless: 238/238 document fields read correctly, 0 wrong matches in 65, 9/9 expected holds caught, 14 of 16 cases at the right readiness, about ₹0.42 ($0.00496) and 3.6 s per case (`docs/eval-live.json`).

## 5. Official sources (read-only)

| Source | Date | What it holds |
|---|---|---|
| PIB factsheet, "India's Renewable Energy Journey: Powering a Cleaner Future": https://www.pib.gov.in/FactsheetDetails.aspx?id=151184&NoteId=151184&ModuleId=16&reg=5&lang=1 | 13 Nov 2026 | 65.26 lakh households, ₹35,800 crore transferred, 21 lakh zero bills, 19.1 GW |
| PIB release 2294208, 50 lakh rooftop installations: https://www.pib.gov.in/PressReleasePage.aspx?PRID=2294208&reg=48&lang=1 | 4 Aug 2026 | 1 lakh homes every six days, loans at 5.75%, 34,219 vendors, digital process |
| PIB release 2092717, MNRE operational guidelines for RESCO and utility-led aggregation models: https://www.pib.gov.in/PressReleasePage.aspx?PRID=2092717&lang=2&reg=48 | 14 Jan 2025 | Alternative implementation models; ₹100 crore payment security fund |
| MNRE guidelines, CFA to residential consumers (PDF): https://mnre.gov.in/static/uploads/2025/08/b086cbe5091139b053fade407199b548.pdf | 7 Jun 2024 | Approval dates, outlay, CFA table, eligibility, implementation till 31 Mar 2027 |
| MNRE guidelines, incentives to DISCOMs (PDF): https://mnre.gov.in/static/uploads/2025/08/d57ff4ada00663c551331cd32f98513a.pdf | 18 Jul 2024 | DISCOM incentive component |
| MNRE guidelines, service charge component (PDF): https://mnre.gov.in/static/uploads/2025/08/f20f6d61628866e66b612810b49abd78.pdf | 8 Oct 2024 | Service charge component |
| MNRE "What's new": https://mnre.gov.in/whats-new | live page | Latest circulars and ALMM revisions |

The scheme's application site is referred to here only by name, "the National Portal".

Read-only reference documentation for hackathon evaluation. Surya Desk uses synthetic data only and never connects to, scrapes, or submits to any government portal. Every form it fills is stamped "MOCK — not submitted".
