---
name: synthetic-data
description: Building synthetic cases and answer keys safely. Use for T1, T8, T13.
---
Follow `docs/test-data-plan.md` and `rules/data-privacy.md`. Every document carries SPECIMEN; Aadhaar-like numbers start with 0/1; names invented; no faces, house numbers or plates in photos; log image sources. Each case has a `case.yaml` answer key before rendering. Run `tools/scan_pii.py` after generating.
