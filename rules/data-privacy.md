# Data and privacy
- All customers, bills, Aadhaar cards, bank passbooks and photos in `data/` are synthetic. Aadhaar-like numbers use the reserved test pattern from `tools/forge_case.py` (they start with 0 or 1, which real Aadhaar numbers never do, and fail the Verhoeff check on purpose). No real person's name, address, phone, consumer number or account number.
- Roof/panel/inverter/meter photos: use stock or self-shot images with no faces, house numbers or number plates, or generated images. Record each image's source in `data/IMAGE_SOURCES.md`.
- Masking: Aadhaar shown and stored as `XXXX XXXX 1234`; bank account as last 4; phone as last 4. Raw values live only in memory during a run.
- PII redaction (SIE PII model) runs before any text goes to an optional non-SIE LLM. The pipeline must work with SIE models alone.
- Logs never contain raw documents or unmasked identifiers.
