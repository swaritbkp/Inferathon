"""Probe which Gemini TTS models answer on GEMINI_API_KEY. Never prints the key.

  uv run --no-project --with google-genai python video/scripts/probe_gemini_tts.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def load_key() -> str:
    for line in (REPO / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return os.environ.get("GEMINI_API_KEY", "")


MODELS = [
    "gemini-3.8-flash-tts", "gemini-2.5-pro-preview-tts", "gemini-2.5-pro-tts",
    "gemini-2.5-flash-preview-tts", "gemini-2.5-flash-tts",
]


def main() -> None:
    from google import genai
    from google.genai import types

    key = load_key()
    if not key:
        sys.exit("GEMINI_API_KEY missing")
    client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta"))  # v1 rejects speechConfig
    try:
        names = [m.name for m in client.models.list() if "tts" in (m.name or "").lower()]
        print("listed tts models:", names)
    except Exception as e:  # noqa: BLE001  (listing is advisory)
        print("list failed:", type(e).__name__, str(e)[:200])
    for m in MODELS:
        try:
            r = client.models.generate_content(
                model=m, contents="Namaste. This is a short test.",
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Sulafat"))),
                ),
            )
            data = r.candidates[0].content.parts[0].inline_data
            print(f"OK   {m}: {len(data.data)} bytes {data.mime_type}")
        except Exception as e:  # noqa: BLE001
            print(f"FAIL {m}: {type(e).__name__}: {str(e)[:300]}")


if __name__ == "__main__":
    main()
