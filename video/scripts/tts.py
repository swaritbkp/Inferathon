"""Gemini TTS for the demo film: short per-beat clips, one voice, one style string.

The key is read from .env into memory only and never printed. Uses the v1beta endpoint
(the SDK default rejects speechConfig on this key).

  uv run --no-project --with google-genai python video/scripts/tts.py audition
  uv run --no-project --with google-genai python video/scripts/tts.py beats <voice> [beat_id ...]
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
VIDEO = REPO / "video"
RAW = VIDEO / "assets" / "voice3" / "raw"
OUT = VIDEO / "assets" / "voice3"
MODEL = "gemini-3.8-flash-tts"
FALLBACK = ["gemini-2.5-pro-preview-tts", "gemini-2.5-flash-preview-tts"]
STYLE = "warm, soothing, articulate Indian woman documentary narrator, calm steady pace"
CANDIDATES = ["Sulafat", "Vindemiatrix", "Achernar"]
AUDITION = ("Welcome to Surya Desk, built by Swarit Sharma of Team Bilota AI. Under PM Surya Ghar Muft Bijli "
            "Yojana, forty-two paise protects seventy-eight thousand rupees in subsidy, from Ludhiana to Hisar. "
            "Live, it read two hundred thirty-eight fields, and checked Harpreet Kaur Sandhu's passbook using "
            "Qwen and BGE-M3.")


def key() -> str:
    for line in (REPO / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("GEMINI_API_KEY missing")


def client():
    from google import genai
    from google.genai import types
    return genai.Client(api_key=key(), http_options=types.HttpOptions(api_version="v1beta"))


def to_wav(data: bytes, mime: str) -> bytes:
    if data[:4] == b"RIFF":
        return data
    rate = 24000
    if "rate=" in mime:
        rate = int(mime.split("rate=")[1].split(";")[0])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data)
    return buf.getvalue()


def synth(c, text: str, voice: str, model: str = MODEL) -> tuple[bytes, str]:
    """Text is the verbatim transcript; style goes in speech metadata where supported, else a
    one-line direction prefix (2.5 models only)."""
    from google.genai import types
    sc = types.SpeechConfig(voice_config=types.VoiceConfig(
        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)), language_code="en-IN")
    # One model for every clip (no silent fallback: mixing TTS models changes the voice).
    # The text is the verbatim transcript; style travels as speech metadata, or not at all.
    m = model
    part = types.Part(text=text, speech_metadata=types.SpeechMetadata(style=STYLE))
    contents: object = [types.Content(role="user", parts=[part])]
    styled = True
    last = None
    for attempt in range(10):
        try:
            r = c.models.generate_content(model=m, contents=contents, config=types.GenerateContentConfig(
                response_modalities=["AUDIO"], speech_config=sc))
            d = r.candidates[0].content.parts[0].inline_data
            return to_wav(d.data, d.mime_type or ""), f"{m}{'+style' if styled else ''}"
        except Exception as e:  # noqa: BLE001
            last = e
            msg = str(e)
            if "speechMetadata" in msg:
                contents, styled = text, False  # endpoint has no speech metadata: transcript alone
                continue
            time.sleep(min(60, 8 * (attempt + 1)))  # 503 high demand, 429, or an empty candidate
    raise RuntimeError(f"TTS failed after retries on {m}: {str(last)[:300]}")


def audit(c, wav: Path, words: list[str]) -> dict:
    from google.genai import types
    prompt = (
        "You are a strict pronunciation and voice-quality auditor for an Indian English documentary voiceover. "
        "Listen to the audio. Return JSON only with keys: voice_gender, accent, warmth_1to10, calm_1to10, "
        "naturalness_1to10, prosody_issues (list), and terms: an object mapping each of these terms to "
        "{\"ok\": bool, \"heard\": \"how it sounded\"}: " + json.dumps(words) +
        ". Specific checks: 'Bilota' must have a soft dental t (not a d); 'paise' must sound like pai-say (not 'pays'); "
        "past-tense 'read' must sound like 'red' (not 'reed'); 'Qwen' should sound like 'chwen' or 'kwen'; "
        "'Swarit' is swa-rit. Be honest; flag anything doubtful as ok=false.")
    last = None
    for m in ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash"]:
        try:
            r = c.models.generate_content(model=m, contents=[types.Content(role="user", parts=[
                types.Part.from_bytes(data=wav.read_bytes(), mime_type="audio/wav"), types.Part(text=prompt)])],
                config=types.GenerateContentConfig(response_mime_type="application/json"))
            out = json.loads(r.text)
            out["_auditor"] = m
            return out
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(5)
    raise RuntimeError(f"audit failed: {str(last)[:200]}")


TERMS = ["Surya Desk", "Swarit Sharma", "Bilota AI", "PM Surya Ghar Muft Bijli Yojana", "forty-two paise",
         "Ludhiana", "Hisar", "read (past tense)", "Harpreet Kaur Sandhu", "Qwen", "BGE-M3"]


def normalize(src: Path, dst: Path) -> None:
    """Trim leading/trailing silence, apply the storyboard's uniform tempo, loudness-normalise, 48 kHz mono."""
    tempo = json.loads((VIDEO / "storyboard.json").read_text(encoding="utf-8")).get("tempo", 1.0)
    af = (f"atempo={tempo},"
          "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,areverse,"
          "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.12,areverse,"
          "loudnorm=I=-16:TP=-1.5:LRA=9")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af", af, "-ar", "48000", "-ac", "1",
                    str(dst)], check=True)


def run_audition(text: str, voices: list[str], tag: str = "") -> None:
    c = client()
    RAW.mkdir(parents=True, exist_ok=True)
    results = {}
    for v in voices:
        wav, used = synth(c, text, v)
        p = RAW / f"audition-{v}{tag}.wav"
        p.write_bytes(wav)
        a = audit(c, p, TERMS)
        results[v] = {"model": used, "audit": a}
        print(v, used, json.dumps(a, ensure_ascii=False), flush=True)
    (RAW / f"audition{tag}.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")


def run_beats(voice: str, only: list[str]) -> None:
    c = client()
    sb = json.loads((VIDEO / "storyboard.json").read_text(encoding="utf-8"))
    RAW.mkdir(parents=True, exist_ok=True)
    log = {}
    for b in sb["beats"]:
        if only and b["beat_id"] not in only:
            continue
        wav, used = synth(c, b.get("tts_text") or b["text"], voice)
        raw = RAW / f"{b['beat_id']}.wav"
        raw.write_bytes(wav)
        normalize(raw, OUT / f"{b['beat_id']}.wav")
        log[b["beat_id"]] = used
        print(b["beat_id"], used, flush=True)
    meta = OUT / "voice.json"
    prev = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
    prev.update({"voice": voice, "style": STYLE, "models": {**prev.get("models", {}), **log}})
    meta.write_text(json.dumps(prev, indent=1), encoding="utf-8")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "audition":
        run_audition(AUDITION, sys.argv[2:] or CANDIDATES)
    elif cmd == "beats":
        run_beats(sys.argv[2], sys.argv[3:])
    elif cmd == "finalaudit":  # finalaudit <mp4> <outdir>: sample Acts 1/3/5/7 from the render and audit them
        mp4, outdir = Path(sys.argv[2]), Path(sys.argv[3])
        outdir.mkdir(parents=True, exist_ok=True)
        sb = json.loads((VIDEO / "storyboard.json").read_text(encoding="utf-8"))
        tl = json.loads((VIDEO / "data" / "film_timeline.json").read_text(encoding="utf-8"))
        span = {b["beat"]: (b["start"], b["start"] + b["dur"]) for b in tl["beats"]}
        act_of = {b["beat_id"]: b.get("act") for b in sb["beats"]}
        c, report = client(), {}
        for act in (1, 3, 5, 7):
            ids = [k for k, a in act_of.items() if a == act]
            t0, t1 = span[ids[0]][0], min(span[ids[-1]][1], span[ids[0]][0] + 40)
            seg = outdir / f"act{act}.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", str(mp4),
                            "-vn", "-ac", "1", "-ar", "24000", str(seg)], check=True)
            words = [w for w in TERMS if any(w.split()[0].lower() in (b["text"].lower()) for b in sb["beats"]
                                             if b["beat_id"] in ids)] or TERMS[:3]
            report[f"act{act}"] = {"t": [round(t0, 2), round(t1, 2)], "audit": audit(c, seg, words)}
            print(f"act{act}", json.dumps(report[f"act{act}"], ensure_ascii=False), flush=True)
        (outdir / "final_audit.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    elif cmd == "renorm":  # re-apply trim/tempo/loudness to existing raw clips (no API calls)
        for bid in sys.argv[2:]:
            normalize(RAW / f"{bid}.wav", OUT / f"{bid}.wav")
