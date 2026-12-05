---
name: voice-note
description: Turning Hindi crew or customer voice notes into typed facts, and spotting Punjabi ones for the ask path. Use for T11.
---
- Whisper with language hint from the sender's history (hi); keep raw transcript and segments. If Whisper detects `pa`, extract nothing and send the item to the ask path (D-006).
- If ASR confidence is low or the text has no domain terms, mark low confidence and do not extract numbers from it; draft a reply asking for the detail as text or photo.
- Translate to English with the translator D-T00 picked; GLiNER2 extract: module_count, capacity_kw, serials spoken, status (installed/commissioned/problem), problem type.
- Numbers spoken in Hindi ("chhe", "chheh", "6") → normalise with a small lexicon; test it.
