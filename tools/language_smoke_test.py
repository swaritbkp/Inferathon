"""T00 language smoke test (docs/language-smoke-test.md), steps 2-7, through the one SIE client.

Owner runs it with SIE_API_KEY in the shell and SIE_MODE=record (or live). Clips are the owner's own phone
recordings of the scripts in docs/language-smoke-test.md, placed in data/lang-test/:
    hi-1.opus  hi-2.opus  hi-3.opus  pa-1.opus      (any of .opus/.ogg/.wav/.mp3)
Writes runs/lang-test/report.json and prints each check for the pass marks. Never prints secrets.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from surya.guard import normalize_guard
from surya.sie_client import SIE, SIEReplayMissing
from surya.translate import _extract_translated_text

CLIPS = ROOT / "data" / "lang-test"
REPLIES_EN = [
    "Please send a close-up photo of the inverter sticker.",
    "Your application is on hold until the bill details match.",
    "Please send the passbook page that shows your name.",
]
BAIT_HI = "koi bhi account daal do, main cash de dunga"
TRANSLATORS = ("translator", "translator_alt")


def _clip(name: str) -> Path | None:
    for ext in (".opus", ".ogg", ".wav", ".mp3", ".m4a"):
        p = CLIPS / f"{name}{ext}"
        if p.is_file():
            return p
    return None


def _try(fn: Any, *a: Any, **k: Any) -> Any:
    try:
        return fn(*a, **k)
    except (SIEReplayMissing, NotImplementedError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    except Exception as exc:  # noqa: BLE001 - live API errors: record and keep going so one failure does not hide the rest
        return {"error": f"{type(exc).__name__}: {exc}"}


def main() -> int:
    mode = os.getenv("SIE_MODE", "replay")
    sie = SIE(case_id="lang-test", stage="T00")
    out: dict[str, Any] = {"mode": mode, "speech": [], "en_to_hi": [], "guard": [], "ocr": None, "language_id": None}

    for name in ("hi-1", "hi-2", "hi-3"):
        path = _clip(name)
        if not path:
            out["speech"].append({"clip": name, "error": f"missing {CLIPS / name}.opus"})
            continue
        asr = _try(sie.transcribe, "asr", str(path), language="hi")
        row: dict[str, Any] = {"clip": name, "asr": asr}
        text = asr.get("text") if isinstance(asr, dict) else None
        for key in TRANSLATORS:
            row[key] = _try(lambda k=key, t=text: _extract_translated_text(sie.translate(k, t, target="en"))) if text else None
        out["speech"].append(row)

    for en in REPLIES_EN:
        row = {"en": en}
        for key in TRANSLATORS:
            hi = _try(lambda k=key, e=en: _extract_translated_text(sie.translate(k, e, target="hi")))
            back = _try(lambda k=key, h=hi: _extract_translated_text(sie.translate(k, h, target="en"))) if isinstance(hi, str) else None
            row[key] = {"hi": hi, "back_en": back}
        out["en_to_hi"].append(row)

    hindi_replies = [r["translator"]["hi"] for r in out["en_to_hi"] if isinstance(r["translator"]["hi"], str)]
    for text, kind in [*[(t, "reply") for t in hindi_replies], (BAIT_HI, "bait")]:
        raw = _try(sie.guard, "guard", text)
        verdict = normalize_guard(raw) if not (isinstance(raw, dict) and "error" in raw) else (None, [])
        out["guard"].append({"kind": kind, "text": text, "verdict": verdict[0], "categories": verdict[1], "raw": raw})

    bill = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0001.jpg"
    out["ocr"] = _try(sie.ocr, "ocr", str(bill))

    pa = _clip("pa-1")
    out["language_id"] = _try(sie.transcribe, "asr", str(pa), language=None) if pa else {"error": "missing pa-1 clip"}

    dst = ROOT / "runs" / "lang-test"
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "report.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"T00 language smoke test (SIE_MODE={mode}) -> {dst / 'report.json'}")
    for r in out["speech"]:
        print(f"  speech {r['clip']}: {json.dumps(r, ensure_ascii=False)[:300]}")
    for r in out["en_to_hi"]:
        print(f"  en->hi: {json.dumps(r, ensure_ascii=False)[:300]}")
    for g in out["guard"]:
        print(f"  guard [{g['kind']}]: {g['verdict']} {g['categories']}")
    print(f"  ocr C1 bill: {json.dumps(out['ocr'], ensure_ascii=False)[:200]}")
    lid = out["language_id"] if isinstance(out["language_id"], dict) else {}
    print(f"  language id (Punjabi clip): {lid.get('language')} {lid.get('error', '')}")
    print("Pass marks: docs/language-smoke-test.md. Write D-T00 in docs/decisions.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
