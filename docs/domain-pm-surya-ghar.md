# Domain: PM Surya Ghar rooftop solar, as an installer lives it (Punjab sources; demo set in Haryana, D-007)
Read 1 Dec 2026. Each fact carries its source and whether the source is official. Re-check before the demo; schemes change. Facts marked **(verify)** are not confirmed by an official page we could read.

## Who does what
- **Consumer** (household): registers on the National Portal with their own mobile and email, consumer number from the electricity bill; picks a registered vendor; raises the subsidy (CFA) claim with bank details. Source: DISCOM step-wise procedure on jbvnl.co.in (official DISCOM) [S3]; MNRE/PIB release 13 Mar 2025 (official) [S2].
- **Vendor / installer** (our user): installs, then uploads installation details, the photo of the applicant with the plant, DCR undertaking, module and inverter serial numbers; fixes defects found in inspections. [S3][S5][S7]
- **DISCOM** (PSPCL in Punjab): feasibility approval, inspection, net meter installation, commissioning on the portal. [S3]
- **Crew**: on the roof; sends photos and voice notes to the installer over WhatsApp (this is our product insight, from the owner's brief; not from a source).

## Step sequence (national)
1. Register on National Portal → 2. Apply with consumer number → 3. DISCOM technical feasibility (approve / return for correction) → 4. Agreement with registered vendor, install → 5. Installation details + photo of applicant with plant uploaded → 6. DISCOM inspection against MNRE technical criteria; net meter installed → 7. Commissioning certificate generated on portal → 8. Consumer raises CFA claim with bank details and legible cancelled cheque or passbook → 9. Subsidy to consumer's bank account. [S3][S2]
- Applicant's own mobile/email only; vendor's contact on the application leads to rejection and vendor blacklisting. [S3]
- Electricity connection and bank account must both be in the applicant's name. [S3]
- Subsidy release: "within 30 days" [S3]; PIB says around 15 days on average and 30 days at step 9 [S2] — conflicting; show "up to 30 days".
- Portal domain: S3 names solarrooftop.gov.in (older), the scheme's portal is pmsuryaghar.gov.in (verify).

## Subsidy (CFA) bands — PIB, March 2025 [S2] (verify current figures on the portal)
| Avg monthly consumption | Suitable capacity | CFA |
|---|---|---|
| 0–150 units | 1–2 kW | ₹30,000–60,000 |
| 150–300 units | 2–3 kW | ₹60,000–78,000 |
| >300 units | above 3 kW | ₹78,000 |
Punjab state top-up: only a vendor blog claims one (ecozaar.in, internally inconsistent) — treat as unknown, do not show in the demo.

## What gets checked at inspection / commissioning
From DISCOM templates on ekiran.kseb.in (official DISCOM, Kerala) [S5] and REC notice via energetica-india.net (trade news) [S6]:
- **Geo-tagged photo**: location, lat/long and timestamp visible, **all modules visible**. [S6]
- **DCR undertaking** in prescribed format: sanction no. and date, DISCOM, module capacity, count, **serial number of each module**, make, PO no./date, cell manufacturer, cell GST invoice no. [S5] Must be verified before inspection approval (applications with installation details after 23 Aug 2024). [S6]
- **ALMM declaration**: make, capacity, quantity, serial of each module. Modules must be on the ALMM list. [S5]
- **Joint inspection report**: consumer name, address with PIN, consumer number, DC kWp, AC kW, commissioning and inspection dates, metering type, "working satisfactorily". [S5]
- **Bill of materials**: ALMM modules, net and solar meters as per DISCOM, minimum performance test. [S5]
- **Inverter**: serial number; warranty documents must show the correct serials. [S5][S7]
- **Consumer category** must be residential (e.g. domestic tariff) — read from the bill. [S6]

## Common rejection reasons (Tata Power blog, Aug 2026 — vendor source, not official) [S8]
1 installer not empanelled for that DISCOM · 2 module not on ALMM / wrong model entered · 3 **name mismatch across Aadhaar, bill, bank** · 4 **meter number entered instead of consumer number** · 5 pending dues · 6 bank account not Aadhaar-seeded · 7 wrong IFSC · 8 category not residential · 9 **capacity above sanctioned load** · 10 **blurry or incomplete photos/documents** · 11 joint property without co-owner NOC · 12 commissioning report mismatched · 13 multiple connections at one address.
Bold = the ones our agent can catch from documents and photos alone. These seed `rules/claims/*.yaml` as `vendor_claim` unless an official source confirms.

## 2026 changes
- **Defect rectification within 15 days** of a third-party (quality) inspection, evidence uploaded in the vendor login's defect section: geo-tagged, timestamped photos; for inverters without a cumulative-generation display, a geo-tagged screenshot from the inverter app with cumulative generation and inverter serial; a portal-generated declaration on vendor letterhead signed and consumer-acknowledged; single-PDF uploads, no special characters or double extensions in file names. Source: solarquarter.com, 6 Oct 2026, citing MNRE (trade news) [S7]. **(verify against the MNRE notice)** — this is a strong demo hook: "the 15-day clock".
- **Punjab**: PSERC approved **digital net-metering agreements** through the online portal (order 19 Aug 2026), replacing physical agreements. Source: solarquarter.com, 7 Sep 2026 (news) [S9]. PEDA's official page confirms net metering cap of 500 kWp and that the PSERC 2021 regulations with amendments of 11 Apr 2026 govern [S10].
- PSPCL proposed sealing the net meter and commissioning within 15 days of the installation certificate (proposal, July 2026; not confirmed) [S11].

## Not found (open questions)
PSPCL's own application form fields, load-sanction and transformer-capacity rules, net-meter testing steps and day counts: the PSERC regulation PDF could not be fetched. Whether any form is in Punjabi.

## Sources
- [S2] https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/mar/doc2025313520001.pdf — MNRE via PIB, official
- [S3] https://jbvnl.co.in/SOLAR/stepwise_procedure%20for%20RT%20installation.pdf — DISCOM, official
- [S5] https://ekiran.kseb.in/documents/Documents_required_for_inspection_approval.pdf — DISCOM, official
- [S6] https://energetica-india.net/news/verification-of-dcr-undertaking-must-for-inspection-approval-by-discoms-in-pm-surya-ghar-yojana-rec — trade news
- [S7] https://solarquarter.com/2026/10/06/mnre-sets-15-day-defect-rectification-deadline-for-pm-surya-ghar-vendors/ — trade news
- [S8] https://www.tatapower.com/blogs/pm-surya-ghar-application-rejected-13-reasons-and-fixes — vendor blog
- [S9] https://solarquarter.com/2026/09/07/punjab-regulator-approves-digital-net-metering-agreements-for-rooftop-solar-connections/ — news
- [S10] https://www.peda.gov.in/roof-top-solar-power-projects.php — PEDA, official
- [S11] https://solarquarter.com/2026/07/31/pspcl-seeks-pserc-approval-to-replace-physical-net-metering-agreements-with-digital-contracts-in-punjab/ — news
- Not readable from our tools: https://myscheme.gov.in/schemes/pmsgmb (page error), the PSERC notification PDF (fetch refused), MNRE operational guidelines (found at https://mahadiscom.in/ismart/media/PMSMBY_GUIDELINES_22603.pdf — read this first in T0).
