"""Stage-3/4/6 voice-note pipeline: Hindi ASR -> language gate -> translate -> extract."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from surya.extract import DOC_SCHEMAS, _build_fields_map, _parse_extractor_response
from surya.extract import _validate_records as _validate_fields
from surya.redact import _apply_safety_net
from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, model_id
from surya.translate import (
    VALID_LANGUAGES,
    _extract_translated_text,
    _load_json_list,
    _load_yaml,
    _validate_items,
    detect_language,
)

_LATIN_DOMAIN_RE = re.compile(
    r"\b(?:"
    r"panel\w*|module\w*|solar\w*|inverter\w*|inv|meter\w*|serial\w*|"
    r"kw|kwh|watt\w*|wp|roof\w*|chhat|bill\w*|aadhaar|aadhar|passbook|"
    r"cheque|bank|ifsc|subsidy|dcr|almm|consumer|load|capacity|array|"
    r"install\w*|commission\w*|chalu|earthing|wiring|discom|pspcl|"
    r"uhbvn|dhbvn|surya|bijli|dikkat|kharab"
    r")\b",
    re.IGNORECASE,
)

_DEVANAGARI_DOMAIN_TERMS = (
    "पैनल",
    "मॉड्यूल",
    "सोलर",
    "सौर",
    "इन्वर्टर",
    "इनवर्टर",
    "मीटर",
    "सीरियल",
    "किलोवाट",
    "वाट",
    "छत",
    "बिल",
    "आधार",
    "पासबुक",
    "चेक",
    "बैंक",
    "सब्सिडी",
    "बिजली",
    "चालू",
    "दिक्कत",
    "समस्या",
    "खराब",
)


def _has_domain_terms(text: str) -> bool:
    if not text.strip():
        return False
    if _LATIN_DOMAIN_RE.search(text):
        return True
    return any(term in text for term in _DEVANAGARI_DOMAIN_TERMS)


def _resolve_audio_path(wa_dir: Path, raw_path: Any) -> Path:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("Audio item is missing a valid 'path'.")
    rel_path = Path(raw_path)
    if rel_path.is_absolute() or bool(rel_path.drive):
        raise ValueError(f"Audio path must be relative to whatsapp_dir: {raw_path!r}")
    base = wa_dir.resolve()
    target = (base / rel_path).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f"Audio path escapes whatsapp_dir: {raw_path!r}")
    if not target.is_file():
        raise FileNotFoundError(f"Missing audio file for ASR: {target}")
    return target


def _infer_language_hint(item: dict[str, Any], classified: list[dict[str, Any]]) -> str:
    sender = str(item.get("sender") or "").strip()
    if not sender:
        return "hi"
    item_id = str(item.get("item_id"))
    hint = "hi"
    for prev in classified:
        if str(prev.get("item_id")) == item_id:
            break
        if str(prev.get("sender") or "").strip() != sender:
            continue
        prev_lang = str(prev.get("language") or "").strip()
        if prev_lang == "mixed":
            hint = "hi"
        elif prev_lang in ("hi", "en", "pa"):
            hint = prev_lang
    return hint


def _resolve_language(
    asr_lang: str,
    asr_lang_conf: float,
    transcript: str,
    detect_only: set[str],
) -> tuple[str, float]:
    script_lang, script_conf = detect_language(transcript)
    if asr_lang in detect_only or script_lang in detect_only:
        pa_confs = [
            c
            for flag, c in ((asr_lang in detect_only, asr_lang_conf), (script_lang in detect_only, script_conf))
            if flag and c > 0
        ]
        matched_lang = asr_lang if asr_lang in detect_only else script_lang
        return matched_lang, round(max(pa_confs) if pa_confs else 0.9, 4)

    if not transcript.strip():
        return "unknown", 0.0

    if script_lang == "mixed":
        conf = min(asr_lang_conf, script_conf) if asr_lang_conf > 0 else script_conf
        return "mixed", round(conf, 4)

    if script_lang == "hi":
        conf = min(asr_lang_conf, script_conf) if (asr_lang == "hi" and asr_lang_conf > 0) else script_conf
        return "hi", round(conf, 4)

    if script_lang == "en":
        if asr_lang not in ("en", "hi", "mixed", "unknown"):
            return "unknown", 0.0
        conf = min(asr_lang_conf, script_conf) if asr_lang_conf > 0 else script_conf
        return "en", round(conf, 4)

    norm_asr = asr_lang if asr_lang in VALID_LANGUAGES else "unknown"
    return norm_asr, round(asr_lang_conf if norm_asr != "unknown" else 0.0, 4)


def _validate_voice_notes(records: list[dict[str, Any]], root: Path) -> None:
    schema_path = root / "schemas" / "voice_note.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "voice_note.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in records:
        validator.validate(rec)


def _upsert_by_item_id(
    existing: list[dict[str, Any]],
    updates: list[dict[str, Any]],
    remove_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    rm = remove_ids or set()
    by_id: dict[str, dict[str, Any]] = {str(rec["item_id"]): rec for rec in updates}
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for rec in existing:
        iid = str(rec["item_id"])
        if iid in rm and iid not in by_id:
            continue
        if iid in by_id:
            out.append(by_id[iid])
            seen.add(iid)
        else:
            out.append(rec)
    for rec in updates:
        iid = str(rec["item_id"])
        if iid not in seen:
            out.append(rec)
            seen.add(iid)
    return out


def _mask_text(text: str) -> str:
    masked, _, _ = _apply_safety_net(text)
    return masked


def _mask_segments(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**seg, "text": _mask_text(str(seg.get("text") or ""))} for seg in segments]


def _ask_record(
    base: dict[str, Any],
    *,
    low_confidence: bool,
    needs_rerun: bool,
    ask_reason: str,
) -> dict[str, Any]:
    return {
        **base,
        "low_confidence": low_confidence,
        "needs_rerun": needs_rerun,
        "route": "ask_path",
        "ask_reason": ask_reason,
        "english_text": None,
        "fields": {},
    }


def _translate_and_extract(
    base: dict[str, Any],
    sie: SIE,
    extractor_model: str,
) -> dict[str, Any]:
    lang = base["language"]
    transcript = base["transcript"]
    if lang in ("hi", "mixed"):
        raw_en = _extract_translated_text(sie.translate("translator", transcript, target="en")).strip()
        if not raw_en:
            return _ask_record(base, low_confidence=True, needs_rerun=True, ask_reason="empty_translation")
        english_text = _mask_text(raw_en)
        route = "translate"
    else:
        english_text = transcript
        route = "passthrough"

    raw_extract = sie.extract("extractor", english_text, schema=DOC_SCHEMAS["voice_note"])
    fields_map = _build_fields_map(_parse_extractor_response(raw_extract), base["item_id"], extractor_model, english_text)
    return {
        **base,
        "low_confidence": False,
        "needs_rerun": False,
        "route": route,
        "ask_reason": None,
        "english_text": english_text,
        "fields": fields_map,
    }


def _to_reading_entry(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "item_id": rec["item_id"],
        "doc_type": "voice_note",
        "model": rec["model"],
        "fallback_used": False,
        "text": rec["transcript"],
        "markdown": rec["transcript"],
        "confidence": rec["asr_confidence"],
        "ocr_language": rec["language"],
        "low_confidence": rec["low_confidence"],
        "needs_rerun": rec["needs_rerun"],
        "segments": rec["segments"],
    }


def _to_translation_entry(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "item_id": rec["item_id"],
        "original_text": rec["transcript"],
        "english_text": rec["english_text"],
        "language": rec["language"],
        "language_conf": rec["language_conf"],
        "route": rec["route"],
        "low_confidence": rec["low_confidence"],
        "ask_reason": rec["ask_reason"],
    }


def _process_voice_item(
    item: dict[str, Any],
    classified: list[dict[str, Any]],
    wa_dir: Path,
    sie: SIE,
    models: tuple[str, str],
    detect_only: set[str],
    min_lang_conf: float,
) -> dict[str, Any]:
    raw_path = str(item.get("path") or "")
    audio_path = _resolve_audio_path(wa_dir, raw_path)
    hint = _infer_language_hint(item, classified)
    asr = sie.transcribe("asr", str(audio_path), language=hint)
    raw_transcript = str(asr.get("text") or "").strip()
    asr_conf = round(float(asr.get("confidence", 0.0)), 4)
    lang, lang_conf = _resolve_language(
        str(asr.get("language") or "unknown"), float(asr.get("language_conf", 0.0)), raw_transcript, detect_only
    )
    domain_ok = _has_domain_terms(raw_transcript)
    item["language"], item["language_conf"] = lang, lang_conf
    asr_model, extractor_model = models
    base = {
        "item_id": str(item["item_id"]),
        "path": raw_path,
        "model": asr_model,
        "language_hint": hint,
        "transcript": _mask_text(raw_transcript),
        "segments": _mask_segments(list(asr.get("segments") or [])),
        "language": lang,
        "language_conf": lang_conf,
        "asr_confidence": asr_conf,
        "has_domain_terms": domain_ok,
    }
    low_conf = (not raw_transcript) or (asr_conf < min_lang_conf) or (lang_conf < min_lang_conf) or (lang == "unknown")
    if lang in detect_only:
        return _ask_record(base, low_confidence=low_conf, needs_rerun=False, ask_reason="unsupported_language")
    if low_conf or not domain_ok:
        return _ask_record(base, low_confidence=True, needs_rerun=True, ask_reason="low_confidence" if low_conf else "no_domain_terms")
    return _translate_and_extract(base, sie, extractor_model)


def _build_downstream_updates(
    voice_records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], set[str]]:
    reading_updates = [_to_reading_entry(rec) for rec in voice_records]
    translation_updates = [_to_translation_entry(rec) for rec in voice_records]
    field_updates = [
        {"item_id": rec["item_id"], "doc_type": "voice_note", "fields": rec["fields"]}
        for rec in voice_records
        if rec["fields"]
    ]
    voice_ids = {rec["item_id"] for rec in voice_records}
    return reading_updates, translation_updates, field_updates, voice_ids


def _write_json_list(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _sync_downstream_artefacts(
    voice_records: list[dict[str, Any]],
    readings_path: Path,
    translations_path: Path,
    fields_path: Path,
    root: Path,
) -> None:
    reading_updates, translation_updates, field_updates, voice_ids = _build_downstream_updates(voice_records)

    existing_readings = _load_json_list(readings_path) if readings_path.is_file() else []
    stale_reading_ids = {str(r["item_id"]) for r in existing_readings if r.get("doc_type") == "voice_note"}
    if voice_records or stale_reading_ids:
        _write_json_list(readings_path, _upsert_by_item_id(existing_readings, reading_updates, remove_ids=stale_reading_ids))

    existing_fields = _load_json_list(fields_path) if fields_path.is_file() else []
    stale_field_ids = {str(f["item_id"]) for f in existing_fields if f.get("doc_type") == "voice_note"}
    if voice_records or stale_field_ids:
        merged_fields = _upsert_by_item_id(existing_fields, field_updates, remove_ids=stale_field_ids | voice_ids)
        _validate_fields(merged_fields, root)
        _write_json_list(fields_path, merged_fields)

    existing_translations = _load_json_list(translations_path) if translations_path.is_file() else []
    stale_tr_ids = stale_reading_ids | stale_field_ids | voice_ids
    if voice_records or any(str(t["item_id"]) in stale_tr_ids for t in existing_translations):
        _write_json_list(
            translations_path,
            _upsert_by_item_id(existing_translations, translation_updates, remove_ids=stale_tr_ids),
        )


def voice_case(
    case_id: str,
    whatsapp_dir: Path | None = None,
    classified_path: Path | None = None,
    readings_path: Path | None = None,
    translations_path: Path | None = None,
    fields_path: Path | None = None,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Transcribe, gate, translate, and extract fields from voice notes into runs/<case_id>/voice_notes.json."""
    base_root = root or DEFAULT_ROOT
    c_path = classified_path or (base_root / "runs" / case_id / "classified.json")
    if not c_path.is_file():
        raise FileNotFoundError(f"Missing classified items file: {c_path}")

    classified = _load_json_list(c_path)
    wa_dir = whatsapp_dir or (base_root / "data" / "cases" / case_id / "whatsapp")
    min_lang_conf = float(_load_yaml(base_root, "config/thresholds.yaml").get("language_min_conf", 0.70))
    detect_only = set(_load_yaml(base_root, "config/models.yaml").get("languages", {}).get("detect_only", ["pa"]))
    audio_items = [it for it in classified if it.get("kind") == "audio" or it.get("doc_type") == "voice_note"]

    sie = SIE(case_id=case_id, stage="voice")
    models = (model_id("asr"), model_id("extractor"))
    voice_records = [_process_voice_item(it, classified, wa_dir, sie, models, detect_only, min_lang_conf) for it in audio_items]
    _validate_voice_notes(voice_records, base_root)
    _validate_items(classified, base_root)
    _write_json_list(c_path, classified)

    case_runs = base_root / "runs" / case_id
    r_p = readings_path or (case_runs / "readings.json")
    t_p = translations_path or (case_runs / "translations.json")
    f_p = fields_path or (case_runs / "fields.json")
    _sync_downstream_artefacts(voice_records, r_p, t_p, f_p, base_root)
    _write_json_list(out_path or (case_runs / "voice_notes.json"), voice_records)
    return voice_records
