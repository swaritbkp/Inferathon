"""Stage-4 language identification and Hindi -> English translation."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE

VALID_LANGUAGES = {"pa", "hi", "en", "mixed", "unknown"}

_GURMUKHI_RE = re.compile(r"[\u0A00-\u0A7F]")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")

_ROMAN_PA_STRONG = {
    "tuhada",
    "tuhadi",
    "sadda",
    "saddi",
    "kiven",
    "kithe",
    "lagge",
    "chahida",
    "paaji",
    "veerji",
    "haiga",
    "haige",
    "tusi",
    "tusin",
}
_ROMAN_PA_PHRASES = ("theek aa", "lagge ne", "sat sri akal", "bhej do ji")
_ROMAN_PA_CONTEXT = {"ne", "aa", "punjab", "te"}

_HINGLISH_STRONG = {
    "mein",
    "hai",
    "hain",
    "karo",
    "bhejo",
    "daal",
    "chalu",
    "nahi",
    "kya",
    "gaye",
    "gaya",
    "bhej",
    "kardo",
    "chahiye",
}
_HINGLISH_WEAK = {"ji", "ka", "ki", "ke", "ko", "se", "lag", "di", "ho"}


def _load_yaml(root: Path, rel: str) -> dict[str, Any]:
    path = root / rel
    if not path.is_file():
        path = DEFAULT_ROOT / rel
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _load_json_list(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TypeError(f"Expected JSON list in {path}, got {type(data).__name__}")
    for idx, entry in enumerate(data):
        if not isinstance(entry, dict) or not entry.get("item_id"):
            raise ValueError(f"Invalid entry at index {idx} in {path}: expected dict with 'item_id'")
    return data


def _validate_items(items: list[dict[str, Any]], root: Path) -> None:
    schema_path = root / "schemas" / "item.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "item.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    for item in items:
        validator.validate(item)


def detect_language(text: str) -> tuple[str, float]:
    """Identify script/language tag ('pa'|'hi'|'en'|'mixed'|'unknown') with confidence."""
    cleaned = text.strip()
    if not cleaned or not any(ch.isalpha() for ch in cleaned):
        return "unknown", 0.0

    if _GURMUKHI_RE.search(cleaned):
        return "pa", 0.99

    dev_chars = len(_DEVANAGARI_RE.findall(cleaned))
    latin_words = _LATIN_WORD_RE.findall(cleaned)
    if dev_chars > 0:
        latin_chars = sum(len(w) for w in latin_words)
        if len(latin_words) >= 4 or (len(latin_words) >= 3 and latin_chars >= dev_chars * 0.4):
            return "mixed", 0.85
        return "hi", 0.98

    lowered = cleaned.lower()
    tokens = set(re.findall(r"[a-z]+", lowered))
    if not tokens:
        return "unknown", 0.0

    if tokens & _ROMAN_PA_STRONG or any(p in lowered for p in _ROMAN_PA_PHRASES):
        return "pa", 0.90
    if ("punjab" in tokens or "bhej" in tokens) and len(tokens & _ROMAN_PA_CONTEXT) >= 2:
        return "pa", 0.90

    if tokens & _HINGLISH_STRONG or "lag gaye" in lowered or len(tokens & _HINGLISH_WEAK) >= 2:
        return "hi", 0.88

    return "en", 0.95


def _extract_translated_text(resp: Any) -> str:
    if isinstance(resp, dict):
        return str(resp.get("text") or resp.get("translated_text") or resp.get("translation") or "")
    return str(resp or "")


def _translate_text(
    item_id: str,
    text: str,
    sie: SIE,
    detect_only: set[str],
    min_conf: float,
) -> dict[str, Any]:
    lang, conf = detect_language(text)
    if lang in detect_only or lang == "unknown" or conf < min_conf:
        return {
            "item_id": item_id,
            "original_text": text,
            "english_text": None,
            "language": lang,
            "language_conf": conf,
            "route": "ask_path",
        }
    if lang == "en":
        return {
            "item_id": item_id,
            "original_text": text,
            "english_text": text,
            "language": lang,
            "language_conf": conf,
            "route": "passthrough",
        }
    translated = _extract_translated_text(sie.translate("translator", text, target="en"))
    if not translated.strip():
        return {
            "item_id": item_id,
            "original_text": text,
            "english_text": None,
            "language": lang,
            "language_conf": conf,
            "route": "ask_path",
        }
    return {
        "item_id": item_id,
        "original_text": text,
        "english_text": translated,
        "language": lang,
        "language_conf": conf,
        "route": "translate",
    }


def _process_reading(
    item: dict[str, Any],
    reading: dict[str, Any],
    sie: SIE,
    detect_only: set[str],
    min_conf: float,
) -> dict[str, Any]:
    item_id = str(item["item_id"])
    ocr_text = str(reading["text"])
    raw_lang = str(reading.get("ocr_language", "en")).strip()
    ocr_lang = raw_lang if raw_lang in VALID_LANGUAGES else "unknown"
    ocr_conf = round(float(reading.get("confidence", 0.9)), 4)

    if ocr_lang in detect_only or ocr_lang == "unknown":
        item["language"], item["language_conf"] = ocr_lang, ocr_conf
        return {
            "item_id": item_id,
            "original_text": ocr_text,
            "english_text": None,
            "language": ocr_lang,
            "language_conf": ocr_conf,
            "route": "ask_path",
        }
    if ocr_lang == "en":
        item["language"], item["language_conf"] = ocr_lang, ocr_conf
        return {
            "item_id": item_id,
            "original_text": ocr_text,
            "english_text": ocr_text,
            "language": ocr_lang,
            "language_conf": ocr_conf,
            "route": "passthrough",
        }
    rec = _translate_text(item_id, ocr_text, sie, detect_only, min_conf)
    item["language"], item["language_conf"] = rec["language"], rec["language_conf"]
    return rec


def _process_item(
    item: dict[str, Any],
    readings_by_id: dict[str, dict[str, Any]],
    sie: SIE,
    detect_only: set[str],
    min_conf: float,
) -> dict[str, Any] | None:
    item_id = str(item["item_id"])
    reading = readings_by_id.get(item_id)
    if reading and str(reading.get("text", "")).strip():
        return _process_reading(item, reading, sie, detect_only, min_conf)

    raw_text = item.get("text")
    if isinstance(raw_text, str) and raw_text.strip():
        rec = _translate_text(item_id, raw_text, sie, detect_only, min_conf)
        item["language"] = rec["language"]
        item["language_conf"] = rec["language_conf"]
        return rec
    return None


def translate_case(
    case_id: str,
    classified_path: Path | None = None,
    readings_path: Path | None = None,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Detect item languages, translate hi/mixed to en, and write runs/<case_id>/translations.json."""
    base_root = root or DEFAULT_ROOT
    src_classified = classified_path or (base_root / "runs" / case_id / "classified.json")
    if not src_classified.is_file():
        raise FileNotFoundError(f"Missing classified items file: {src_classified}")

    classified = _load_json_list(src_classified)
    src_readings = readings_path or (base_root / "runs" / case_id / "readings.json")
    readings_by_id: dict[str, dict[str, Any]] = {}
    if src_readings.is_file():
        for rec in _load_json_list(src_readings):
            readings_by_id[str(rec["item_id"])] = rec

    thresholds = _load_yaml(base_root, "config/thresholds.yaml")
    models_cfg = _load_yaml(base_root, "config/models.yaml")
    min_conf = float(thresholds.get("language_min_conf", 0.70))
    detect_only = set(models_cfg.get("languages", {}).get("detect_only", ["pa"]))

    sie = SIE(case_id=case_id, stage="translate")
    translations: list[dict[str, Any]] = []
    for item in classified:
        rec = _process_item(item, readings_by_id, sie, detect_only, min_conf)
        if rec is not None:
            translations.append(rec)

    _validate_items(classified, base_root)
    src_classified.write_text(json.dumps(classified, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    target = out_path or (base_root / "runs" / case_id / "translations.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(translations, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return translations
