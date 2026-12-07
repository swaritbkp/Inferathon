"""Make the SYNTHETIC voice clips (text-to-speech, no human speaker) used by the language test and demo cases.

Run (needs network for gTTS + local ffmpeg; not a project dependency):
    uv run --with gtts python tools/make_synthetic_voices.py [only-these-paths...]

Writes 16 kHz mono Opus (.opus, Ogg container) files:
  data/lang-test/hi-1.opus hi-2.opus hi-3.opus             (docs/language-smoke-test.md, T00)
  data/cases/{C1,C3,E9,E11}/whatsapp/PTT-0001.opus         (scripts in data/scripts/<case>.md)
  data/voices/<case>-PTT-0001.opus                          (same bytes; tools/forge_case.py copies these)
E9 gets street-like background noise mixed in (its script is about traffic noise).
Provenance: data/VOICE_SOURCES.md. Not imported by src/surya (tests/test_no_network.py).
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (output path, gTTS language, text). Hindi in Devanagari so the TTS pronounces it as Hindi.
CLIPS: list[tuple[str, str, str]] = [
    ("data/lang-test/hi-1.opus", "hi", "छह पैनल लग गए हैं, इन्वर्टर चालू है, मीटर अभी नहीं लगा।"),
    ("data/lang-test/hi-2.opus", "hi", "इन्वर्टर का सीरियल साफ़ नहीं दिख रहा, कल फोटो भेजता हूँ।"),
    ("data/lang-test/hi-3.opus", "hi", "तीन किलोवाट का सिस्टम है, दो दिन में कमीशनिंग हो जाएगी।"),
    ("data/cases/C1/whatsapp/PTT-0001.opus", "hi", "छह पैनल लग गए, इन्वर्टर चालू हो गया, सीरियल की फोटो भेज दी।"),
    ("data/cases/C3/whatsapp/PTT-0001.opus", "hi",
     "छह पैनल छत पे लग गए हैं, इन्वर्टर भी लगा दिया है, सीरियल नंबर स्टिकर से देख लेना।"),
    ("data/cases/E9/whatsapp/PTT-0001.opus", "hi", "छह पैनल लग गए पर ट्रैफिक का शोर ज़्यादा है।"),
    # Hinglish: Hindi with English trade words, as crews actually speak (D-019).
    ("data/cases/E11/whatsapp/PTT-0001.opus", "hi", "छह panel लग गए हैं, inverter चालू है, net meter कल लगेगा।"),
]
NOISY = {"data/cases/E9/whatsapp/PTT-0001.opus"}


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def main(only: list[str] | None = None) -> int:
    from gtts import gTTS  # lazy: only this tool needs it

    with tempfile.TemporaryDirectory() as tmp:
        for rel, lang, text in CLIPS:
            if only and rel not in only:
                continue
            mp3 = Path(tmp) / "clip.mp3"
            gTTS(text=text, lang=lang).save(str(mp3))
            out = ROOT / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            enc = ["-ac", "1", "-ar", "16000", "-c:a", "libopus", "-b:a", "24k", "-map_metadata", "-1",
                   "-fflags", "+bitexact", "-flags:a", "+bitexact", str(out)]
            if rel in NOISY:
                _ffmpeg(["-i", str(mp3), "-f", "lavfi", "-i", "anoisesrc=color=brown:amplitude=0.25:seed=7",
                         "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:weights=1 0.6", *enc])
            else:
                _ffmpeg(["-i", str(mp3), *enc])
            if rel.startswith("data/cases/"):
                case_id = rel.split("/")[2]
                voice = ROOT / "data" / "voices" / f"{case_id}-{out.name}"
                voice.parent.mkdir(parents=True, exist_ok=True)
                voice.write_bytes(out.read_bytes())
            print(f"wrote {rel} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
