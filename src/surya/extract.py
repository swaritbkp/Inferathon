"""Stage-6 typed field extraction, normalization, and provenance tracking."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, model_id

DOC_SCHEMAS: dict[str, dict[str, list[str]]] = {
    "bill": {
        "fields": [
            "name",
            "consumer_no",
            "meter_no",
            "category",
            "sanctioned_load_kw",
            "avg_monthly_units",
            "address_pin",
        ]
    },
    "aadhaar": {"fields": ["name", "name_native", "aadhaar_last4", "address_pin"]},
    "bank_passbook": {"fields": ["holder_name", "account_last4", "ifsc"]},
    "cancelled_cheque": {"fields": ["holder_name", "account_last4", "ifsc"]},
    "dcr_undertaking": {
        "fields": [
            "name",
            "consumer_no",
            "module_make",
            "module_model",
            "module_wp",
            "module_count",
            "module_serials",
            "capacity_kw",
            "install_date",
        ]
    },
    "text": {
        "fields": [
            "name",
            "consumer_no",
            "meter_no",
            "module_make",
            "module_model",
            "module_count",
            "module_serials",
            "inverter_serial",
            "inverter_kw",
            "capacity_kw",
            "ifsc",
            "account_last4",
        ]
    },
    "voice_note": {
        "fields": [
            "module_count",
            "module_serials",
            "inverter_serial",
            "capacity_kw",
            "status",
            "problem_type",
        ]
    },
}

_FLOAT_FIELDS = {"sanctioned_load_kw", "avg_monthly_units", "capacity_kw", "inverter_kw"}
_INT_FIELDS = {"module_wp", "module_count"}
_DOMESTIC_LABELS = {"DS", "DOMESTIC", "DOMESTIC SUPPLY", "RESIDENTIAL", "DOM"}
_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

HINDI_NUMBER_LEXICON: dict[str, int | float] = {
    "shunya": 0,
    "zero": 0,
    "शून्य": 0,
    "one": 1,
    "ek": 1,
    "एक": 1,
    "two": 2,
    "do": 2,
    "दो": 2,
    "three": 3,
    "teen": 3,
    "tin": 3,
    "तीन": 3,
    "four": 4,
    "char": 4,
    "chaar": 4,
    "चार": 4,
    "five": 5,
    "paanch": 5,
    "panch": 5,
    "पांच": 5,
    "पाँच": 5,
    "six": 6,
    "chhe": 6,
    "chheh": 6,
    "che": 6,
    "cheh": 6,
    "छह": 6,
    "छे": 6,
    "seven": 7,
    "saat": 7,
    "sat": 7,
    "सात": 7,
    "eight": 8,
    "aath": 8,
    "ath": 8,
    "आठ": 8,
    "nine": 9,
    "nau": 9,
    "नौ": 9,
    "ten": 10,
    "das": 10,
    "दस": 10,
    "eleven": 11,
    "gyarah": 11,
    "ग्यारह": 11,
    "twelve": 12,
    "barah": 12,
    "बारह": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "pandrah": 15,
    "पंद्रह": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "bees": 20,
    "bis": 20,
    "बीस": 20,
    "dedh": 1.5,
    "डेढ़": 1.5,
    "dhai": 2.5,
    "ढाई": 2.5,
}

_STATUS_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("problem", ("problem", "issue", "fault", "error", "broken", "damaged", "dikkat", "kharab", "समस्या", "दिक्कत", "खराब")),
    ("commissioned", ("commissioned", "chalu", "turned on", "started", "live", "चालू")),
    ("installed", ("installed", "lag gaye", "lagaya", "mounted", "fixed", "लग गए", "लगाया")),
)
_STATUS_BOUNDARY_L = r"(?<![A-Za-z0-9\u0900-\u097F])(?<!\bno )(?<!\bwithout )"
_STATUS_BOUNDARY_R = r"(?![A-Za-z0-9\u0900-\u097F])"
_STATUS_PATTERNS: tuple[tuple[str, tuple[re.Pattern[str], ...]], ...] = tuple(
    (
        canonical,
        tuple(re.compile(f"{_STATUS_BOUNDARY_L}{re.escape(kw)}{_STATUS_BOUNDARY_R}") for kw in keywords),
    )
    for canonical, keywords in _STATUS_KEYWORDS
)


def normalize_hindi_number(raw_val: Any) -> int | float | None:
    """Parse Arabic/Devanagari digits or spoken Hindi number words into a number."""
    text = str(raw_val or "").translate(_DEVANAGARI_DIGITS).strip().lower()
    if not text:
        return None
    m = re.search(r"\b(\d+(?:\.\d+)?)\b", text)
    if m:
        num_s = m.group(1)
        return float(num_s) if "." in num_s else int(num_s)
    for tok in re.split(r"[\s,.;:/!?-]+", text):
        if tok in HINDI_NUMBER_LEXICON:
            return HINDI_NUMBER_LEXICON[tok]
    return None


def _load_json_list(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TypeError(f"Expected JSON list in {path}, got {type(data).__name__}")
    for idx, entry in enumerate(data):
        if not isinstance(entry, dict) or not entry.get("item_id"):
            raise ValueError(f"Invalid entry at index {idx} in {path}: expected dict with 'item_id'")
    return data


def _coerce_span(raw_span: Any) -> list[int] | None:
    if not isinstance(raw_span, (list, tuple)) or len(raw_span) != 2:
        return None
    start, end = raw_span[0], raw_span[1]
    if start is None or end is None or isinstance(start, bool) or isinstance(end, bool):
        return None
    try:
        return [int(start), int(end)]
    except (TypeError, ValueError):
        return None


def _clamp_conf(raw_conf: Any, default: float = 0.85) -> float:
    if isinstance(raw_conf, (int, float)) and not isinstance(raw_conf, bool):
        return round(max(0.0, min(1.0, float(raw_conf))), 4)
    return default


def _find_span(text: str, needle: Any) -> list[int] | None:
    if isinstance(needle, list):
        needle = needle[0] if needle else ""
    s = str(needle or "").strip()
    if not s or not text:
        return None
    idx = text.find(s)
    if idx < 0:
        idx = text.lower().find(s.lower())
    return [idx, idx + len(s)] if idx >= 0 else None


def _normalize_last4(raw_val: Any, aadhaar_style: bool) -> tuple[str, str | None]:
    digits = "".join(ch for ch in str(raw_val or "") if ch.isdigit())
    if len(digits) < 4:
        return str(raw_val or ""), None
    last4 = digits[-4:]
    safe_val = f"XXXX XXXX {last4}" if aadhaar_style else f"XXXX{last4}"
    return safe_val, last4


def _normalize_serials(raw_val: Any) -> tuple[list[str], list[str]]:
    items = raw_val if isinstance(raw_val, list) else [raw_val]
    cleaned: list[str] = []
    for item in items:
        parts = re.split(r"[,\s;]+", str(item or "").strip())
        # A serial always carries digits: live GLiNER2 tagged the words "serial number" themselves (D-017).
        cleaned.extend(p.upper() for p in parts if p and any(ch.isdigit() for ch in p))
    return cleaned, cleaned


def _normalize_status(text_val: str) -> tuple[str, str]:
    lowered = text_val.lower()
    for canonical, patterns in _STATUS_PATTERNS:
        if any(pat.search(lowered) for pat in patterns):
            return text_val, canonical
    return text_val, lowered


def _normalize_number_field(text_val: str, is_float: bool) -> tuple[str, int | float | None]:
    translated = text_val.translate(_DEVANAGARI_DIGITS)
    if is_float:
        m = re.search(r"(\d+(?:\.\d+)?)", translated)
        if m:
            return text_val, float(m.group(1))
        lex = normalize_hindi_number(translated)
        return text_val, float(lex) if lex is not None else None
    m = re.search(r"(?<![\d.])(\d+)(?![\d.])", translated)
    if m:
        return text_val, int(m.group(1))
    lex = normalize_hindi_number(translated)
    if lex is None or (isinstance(lex, float) and not lex.is_integer()):
        return text_val, None
    return text_val, int(lex)


def _normalize_identifier(name: str, text_val: str) -> tuple[str, str | None]:
    if name == "consumer_no":
        norm = re.sub(r"[^A-Z0-9]", "", text_val.upper())
        return text_val, norm or None
    if name in ("meter_no", "inverter_serial"):
        norm = re.sub(r"[^A-Z0-9-]", "", text_val.upper())
        if name == "inverter_serial" and not any(ch.isdigit() for ch in norm):
            return "", None  # a serial carries digits: live GLiNER2 tagged the word "sticker" (D-017)
        return text_val, norm or None
    code = re.sub(r"\s+", "", text_val.upper())
    return text_val, code if _IFSC_RE.fullmatch(code) else None


# Forms of address in Hindi/Hinglish chats ("Namaste bhaiya", "haan ji"): never a person's name (D-019).
_HONORIFICS = {
    "bhaiya", "bhaiyya", "bhai", "bhaisahab", "bhaisaab", "ji", "jee", "sir", "madam", "mam", "maam", "didi",
    "behenji", "bhabhi", "uncle", "aunty", "auntie", "beta", "sahab", "saab", "namaste", "namaskar",
    "भैया", "भाई", "जी", "दीदी", "भाभी", "साहब", "बेटा", "नमस्ते",
}


def _is_honorific_only(text_val: str) -> bool:
    toks = [t for t in re.split(r"[\s,.!?]+", text_val.lower()) if t]
    return bool(toks) and all(t in _HONORIFICS for t in toks)


def _normalize_field(name: str, raw_val: Any) -> tuple[Any, Any]:
    if name == "aadhaar_last4":
        return _normalize_last4(raw_val, aadhaar_style=True)
    if name == "account_last4":
        return _normalize_last4(raw_val, aadhaar_style=False)
    if name == "module_serials":
        return _normalize_serials(raw_val)
    text_val = " ".join(str(raw_val or "").split())
    if not text_val:
        return "", None
    if name in ("consumer_no", "meter_no", "inverter_serial", "ifsc"):
        return _normalize_identifier(name, text_val)
    if name in ("name", "holder_name") and _is_honorific_only(text_val):
        return "", None
    if name == "category":
        upper = text_val.upper()
        if upper in _DOMESTIC_LABELS or (("DOMESTIC" in upper or "RESIDENTIAL" in upper) and "NON" not in upper):
            return text_val, "DS"
        return text_val, upper
    if name == "status":
        return _normalize_status(text_val)
    if name == "problem_type":
        return text_val, text_val.lower()
    if name in _FLOAT_FIELDS or name in _INT_FIELDS:
        return _normalize_number_field(text_val, is_float=name in _FLOAT_FIELDS)
    return text_val, text_val


def _parse_entities_list(entities: list[Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for ent in entities:
        if not isinstance(ent, dict):
            continue
        label = str(ent.get("label") or ent.get("field") or "").strip()
        val = ent.get("value", ent.get("text"))
        if not label or val is None:
            continue
        if isinstance(val, str) and "\n" in val.strip():  # live GLiNER2 spans can run onto the next line (D-017)
            val = val.strip().split("\n", 1)[0].strip()
        conf = _clamp_conf(ent.get("confidence", ent.get("score")))
        span = _coerce_span([ent.get("start"), ent.get("end")])
        if label == "module_serials":
            prev = out.setdefault(label, {"value": [], "confidence": conf, "span": span})
            prev["value"].append(val)
            prev["confidence"] = min(prev["confidence"], conf)
        else:
            out[label] = {"value": val, "confidence": conf, "span": span}
    return out


def _parse_extractor_response(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        return {}
    if isinstance(raw.get("entities"), list):
        return _parse_entities_list(raw["entities"])
    source = raw["fields"] if isinstance(raw.get("fields"), dict) else raw
    parsed: dict[str, dict[str, Any]] = {}
    for name, entry in source.items():
        if isinstance(entry, dict):
            val = entry.get("value", entry.get("text"))
            if val is None:
                continue
            valid_span = _coerce_span(entry.get("span"))
            parsed[str(name)] = {
                "value": val,
                "confidence": _clamp_conf(entry.get("confidence", entry.get("score"))),
                "span": valid_span,
            }
        elif entry is not None:
            parsed[str(name)] = {"value": entry, "confidence": 0.85, "span": None}
    return parsed


def _build_fields_map(
    parsed: dict[str, dict[str, Any]],
    item_id: str,
    model: str,
    text: str,
) -> dict[str, dict[str, Any]]:
    fields_out: dict[str, dict[str, Any]] = {}
    for name, info in parsed.items():
        raw_val = info["value"]
        safe_val, norm_val = _normalize_field(name, raw_val)
        if safe_val == "" or safe_val == []:
            continue
        prov: dict[str, Any] = {
            "item_id": item_id,
            "model": model,
            "confidence": info["confidence"],
        }
        span = _coerce_span(info.get("span")) or _find_span(text, raw_val)
        if span is not None:
            prov["span"] = span
        fields_out[name] = {"value": safe_val, "normalized": norm_val, "provenance": prov}
    return fields_out


def _collect_sources(
    classified: list[dict[str, Any]],
    readings_by_id: dict[str, dict[str, Any]],
    translations_by_id: dict[str, dict[str, Any]],
) -> list[tuple[str, str, str]]:
    sources: list[tuple[str, str, str]] = []
    for item in classified:
        item_id = str(item["item_id"])
        doc_type = str(item.get("doc_type", "other"))
        if doc_type not in DOC_SCHEMAS:
            continue
        if item.get("low_confidence"):
            continue
        reading = readings_by_id.get(item_id)
        if reading and reading.get("low_confidence"):
            continue
        tr = translations_by_id.get(item_id)
        if tr is not None:
            if tr.get("low_confidence"):
                continue
            if tr.get("route") == "ask_path" or tr.get("language") == "pa" or tr.get("english_text") is None:
                continue
            text = str(tr["english_text"])
        elif reading is not None:
            text = str(reading.get("text") or "")
        elif item.get("kind") == "text" and item.get("language") in ("en", "hi", "mixed"):
            text = str(item.get("text") or "")
        else:
            continue
        if text.strip():
            sources.append((item_id, doc_type, text))
    return sources


def _validate_records(records: list[dict[str, Any]], root: Path) -> None:
    schema_path = root / "schemas" / "document_fields.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "document_fields.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in records:
        validator.validate(rec)


def extract_case(
    case_id: str,
    classified_path: Path | None = None,
    readings_path: Path | None = None,
    translations_path: Path | None = None,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Extract typed fields from case readings/translations into runs/<case_id>/fields.json."""
    base_root = root or DEFAULT_ROOT
    c_path = classified_path or (base_root / "runs" / case_id / "classified.json")
    r_path = readings_path or (base_root / "runs" / case_id / "readings.json")
    t_path = translations_path or (base_root / "runs" / case_id / "translations.json")
    if not c_path.is_file():
        raise FileNotFoundError(f"Missing classified items file: {c_path}")
    if not r_path.is_file() and not t_path.is_file():
        raise FileNotFoundError(f"Missing both {r_path} and {t_path}")

    classified = _load_json_list(c_path)
    readings_by_id = {str(r["item_id"]): r for r in _load_json_list(r_path)} if r_path.is_file() else {}
    translations_by_id = {str(t["item_id"]): t for t in _load_json_list(t_path)} if t_path.is_file() else {}

    sie = SIE(case_id=case_id, stage="extract")
    extractor_model = model_id("extractor")
    records: list[dict[str, Any]] = []
    for item_id, doc_type, text in _collect_sources(classified, readings_by_id, translations_by_id):
        raw = sie.extract("extractor", text, schema=DOC_SCHEMAS[doc_type])
        fields_map = _build_fields_map(_parse_extractor_response(raw), item_id, extractor_model, text)
        records.append({"item_id": item_id, "doc_type": doc_type, "fields": fields_map})

    _validate_records(records, base_root)
    target = out_path or (base_root / "runs" / case_id / "fields.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return records
