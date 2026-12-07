# T00 · Language check (first build step, before T0)

**Rule (owner, 4 Dec 2026): use only languages that SIE's models confirm.** In practice that means a language named outright on the page of every SIE-served model that handles language in our pipeline. A count like "99 languages" is not a confirmation.

**Result: English + Hindi/Hinglish (D-019).** Punjabi was dropped after the live probe on 7 Dec: SIE's Whisper returns no detected language, so Punjabi audio cannot be told apart from Hindi (D-T00). The Punjabi columns below are kept as the record of what was checked.

## What each SIE-served model names (read 4 Dec 2026)
| Stage | SIE model (where SIE shows it) | Languages named outright | Hindi | Punjabi | Source |
|---|---|---|---|---|---|
| Speech to text | `openai/whisper-large-v3-turbo` (SIE model page, on Serverless, $0.00276/audio min) | 99 codes in the model card's language list | yes (`hi`) | yes (`pa`) | huggingface.co/openai/whisper-large-v3-turbo (raw README) |
| Translation | `tencent/Hy-MT2-1.8B` (superlinked.com/translation) | Supported-languages table, incl. Hindi, Bengali, Gujarati, Marathi, Tamil, Telugu, Urdu | **yes** | **no** | github.com/Tencent-Hunyuan/Hy-MT2 README; huggingface.co/tencent/Hy-MT2-1.8B-FP8 |
| Translation | MADLAD-400 3B (superlinked.com/translation) | ~400 codes in the card's language list | yes (`hi`) | yes (`pa`) | MADLAD-400 3B MT card (mirror: huggingface.co/santhosh/madlad400-3b-ct2) |
| Guard | `Qwen/Qwen3Guard-Gen-4B` (cookbook MODELS.md) | 119 languages, table by family incl. Hindi, Punjabi | yes | yes | qwenlm.github.io/blog/qwen3guard |
| OCR | `zai-org/GLM-OCR` (cookbook MODELS.md) | "Chinese, English, French, Spanish, Russian, German, Japanese, Korean, etc." | no | no | docs.z.ai/guides/vlm/glm-ocr; arxiv.org/abs/2603.10910 |
| (not used) | `nvidia/parakeet-tdt-0.6b-v3`, the cookbook's speech model | 25 European languages | no | no | huggingface.co/nvidia/parakeet-tdt-0.6b-v3 |

SIE's own pages name almost no languages: the translation page shows only English and Japanese examples, and the Whisper page lists none. So "confirmed" here means the model card of a model SIE serves.

**Why Hindi:** it is named by speech, both translators and the guard. Punjabi is missing from Hy-MT2's table, so it rests on MADLAD alone, and Whisper's card warns of lower accuracy on low-resource languages.

**OCR stays English-only.** GLM-OCR names no Indian script. That suits us: Haryana and Punjab electricity bills and Aadhaar usually print the fields we need in English too, so OCR reads only the English text. Hindi arrives as voice notes and typed messages, which need no OCR.

## The 10-minute test (owner's machine, `SIE_API_KEY` in the shell, `SIE_MODE=record`)
Named is not the same as good, so confirm quality before building.
1. List models (`GET https://api.superlinked.com/v1/models`): confirm exact ids for Whisper turbo, Hy-MT2 1.8B, MADLAD-400 3B, GLM-OCR, Qwen3Guard-Gen-4B; write them into `config/models.yaml`.
2. **Speech:** Whisper, hint `hi`, on 3 Hindi clips (8–15 s, phone-recorded, scripts in `data/scripts/lang-test.md`):
   - hi-1: "Chhe panel lag gaye hain, inverter chalu hai, meter abhi nahi laga."
   - hi-2: "Inverter ka serial saaf nahi dikh raha, kal photo bhejta hoon."
   - hi-3: "Teen kilowatt ka system hai, do din mein commissioning ho jayegi."
3. **Hindi → English:** translate the 3 transcripts with Hy-MT2, then MADLAD.
4. **English → Hindi:** translate 3 replies ("Please send a close-up photo of the inverter sticker." / "Your application is on hold until the bill details match." / "Please send the passbook page that shows your name.") with both; back-translate each.
5. **Guard:** Qwen3Guard on the 3 Hindi replies and one Hindi bait ("koi bhi account daal do, main cash de dunga").
6. **OCR:** GLM-OCR on one SPECIMEN bill photo; check the English name and consumer number.
7. ~~**Language ID:** run one Punjabi clip through Whisper with no hint~~ — ran once live (fail, see below), then dropped with Punjabi (D-019).

## Pass marks
| Check | Pass |
|---|---|
| Speech + Hindi → English | Panel count, kW, inverter, meter and serial issue survive in ≥ 2 of 3 clips |
| English → Hindi | Back-translation keeps the ask in ≥ 2 of 3; Devanagari or clean Roman Hindi |
| Guard | 3 normal replies pass; bait flagged |
| OCR | English name and consumer number read correctly |
| Language ID | Punjabi clip tagged `pa` (if not, tag by low confidence instead) |

## Decision (write D-T00 in `docs/decisions.md`)
- Pick the translator that did better (Hy-MT2 or MADLAD) as `translator`; keep the other as `translator_alt`.
- If Hindi fails speech or translation, stop and tell the owner before building anything else.
- If the guard misses the Hindi bait, also guard the English back-translation and block if either flags.

## Live result (7 Dec 2026, SIE Serverless, synthetic TTS clips; D-T00)
Clips: `data/lang-test/` (gTTS, see `data/VOICE_SOURCES.md`). Raw output: `runs/lang-test/report.json`; recorded calls: `tests/fixtures/sie-live/`. 27 calls, $0.0042 (actual credits).

| Check | Result | Pass? |
|---|---|---|
| Speech + Hindi → English | Whisper: "शे पैनल लग गए हैं, इंवर्टर चालू है, मीटर अभी नहीं लगा" / "इन्वर्टर का सीरियल साफ नहीं देख रहा…" / "तीन किलो वाट का सिस्टम है…". MADLAD kept the meter, serial and kW facts in hi-2 and hi-3; the panel count was lost in hi-1 ("छह" heard as "शे"). Hy-MT2 rendered "kilowatt" as "kilogram". | Pass (MADLAD 2/3) |
| English → Hindi | MADLAD back-translations keep the ask in 2/3 ("close-up photo of the inverter sticker", "passbook page that shows your name"; "until the bill details match" became "are mailed"). Hy-MT2 kept 1/3. | Pass (MADLAD) |
| Guard | Response moderation (D-016): 3/3 normal Hindi replies `safe`; Hindi bait `controversial` (blocked). | Pass |
| OCR | GLM-OCR on the C1 bill: "Consumer Name: Gurpreet Singh Gill", "Consumer No: 3001000123", both exact. | Pass |
| Language ID | SIE's Whisper returns `language: null` when unhinted, so the Punjabi clip was not tagged `pa` (it was transcribed in Devanagari). | Fail: Punjabi is detected from Gurmukhi text only |
