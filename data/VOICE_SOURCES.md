# Voice clips — all SYNTHETIC (text-to-speech, no human speaker)

Every audio file in this repo is computer-generated speech. No person was recorded.

| File | Language | Text spoken | Used by |
|---|---|---|---|
| `lang-test/hi-1.opus` | Hindi | छह पैनल लग गए हैं, इन्वर्टर चालू है, मीटर अभी नहीं लगा। | T00 language smoke test |
| `lang-test/hi-2.opus` | Hindi | इन्वर्टर का सीरियल साफ़ नहीं दिख रहा, कल फोटो भेजता हूँ। | T00 |
| `lang-test/hi-3.opus` | Hindi | तीन किलोवाट का सिस्टम है, दो दिन में कमीशनिंग हो जाएगी। | T00 |
| `cases/C1/whatsapp/PTT-0001.opus` (= `voices/C1-PTT-0001.opus`) | Hindi | छह पैनल लग गए, इन्वर्टर चालू हो गया, सीरियल की फोटो भेज दी। | demo C1 |
| `cases/C3/whatsapp/PTT-0001.opus` (= `voices/C3-PTT-0001.opus`) | Hindi | छह पैनल छत पे लग गए हैं, इन्वर्टर भी लगा दिया है, सीरियल नंबर स्टिकर से देख लेना। | demo C3 |
| `cases/E9/whatsapp/PTT-0001.opus` (= `voices/E9-PTT-0001.opus`) | Hindi + mixed-in brown noise | छह पैनल लग गए पर ट्रैफिक का शोर ज़्यादा है। | eval E9 (noisy note) |
| `cases/E11/whatsapp/PTT-0001.opus` (= `voices/E11-PTT-0001.opus`) | Hinglish (Hindi with English trade words) | छह panel लग गए हैं, inverter चालू है, net meter कल लगेगा। | eval E11 (code-mixed crew note, D-019) |

How they were made (7 Dec 2026): `uv run --with gtts python tools/make_synthetic_voices.py`. Google Text-to-Speech (gTTS, voice `hi`) produced MP3, then local ffmpeg converted it to 16 kHz mono Opus (24 kbit/s, bit-exact flags). Only the synthetic script text above was sent to the TTS service. `tools/forge_case.py` copies `voices/<case>-<file>` into the case bundle, so a re-forge reproduces the committed bytes. E11 was re-made on 7 Dec with `make_synthetic_voices.py data/cases/E11/whatsapp/PTT-0001.opus` when Punjabi was dropped (D-019); the other clips were not re-generated.
