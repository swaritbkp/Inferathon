---
name: voice-note
description: >-
  Processes Hindi crew or customer voice notes into typed facts via Whisper,
  translation, and GLiNER2, while routing unclear audio to the ask path. Use
  for T11 or voice-note ingestion.
---
- Whisper with language hint from the sender's history (hi); keep raw transcript and segments. Hinglish (Hindi with English trade words) is supported and answered in Hindi; low-confidence or unsupported-script audio extracts nothing and goes to the ask path (D-006, D-019).
- If ASR confidence is low or the text has no domain terms, mark low confidence and do not extract numbers from it; draft a reply asking for the detail as text or photo.
- Translate to English with the translator D-T00 picked; GLiNER2 extract: module_count, capacity_kw, serials spoken, status (installed/commissioned/problem), problem type.
- Numbers spoken in Hindi ("chhe", "chheh", "6") → normalise with a small lexicon; test it.
