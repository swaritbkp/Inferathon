---
name: reply-and-guard
description: Drafting outgoing messages in the recipient's language and guarding them. Use for T16–T17.
---
- Input is a list of asks built from verdicts (rule_id + ask_en). The LLM may only phrase these asks politely in the target language; it may not add requirements, amounts or dates.
- Prompt: role (installer's office), recipient role, language, asks, tone (short WhatsApp style, respectful "ji"). Max 3 asks per message.
- Back-translate with the translator D-T00 picked; if the back-translation drops an ask, regenerate once, then fall back to a template sentence per ask.
- Guard: Qwen3Guard on the message and on the back-translation; plus MSG-* rule checks in code. Any block → `sendable=false` with reasons. Mock send writes to `runs/outbox/`.
