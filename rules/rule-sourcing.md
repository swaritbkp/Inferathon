# Rule sourcing
Every check in `rules/claims/*.yaml` has: `id`, `what`, `source_url`, `source_title`, `read_on`, `official: true|false`, and `confidence: confirmed|vendor_claim|assumption`.
- `official: true` only for government/DISCOM/regulator pages (mnre.gov.in, pmsuryaghar.gov.in, pib.gov.in, myscheme.gov.in, peda.gov.in, pserc.punjab.gov.in, pspcl.in, other DISCOMs' official sites).
- A vendor or news source may seed a check but it is marked `vendor_claim` and the UI shows it as "commonly reported" rather than "rule".
- An uncited check is a bug (reviewer blocker).
- When a source changes, update `read_on` and note it in `docs/decisions.md`.
