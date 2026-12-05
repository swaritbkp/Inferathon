"""Stage-5 PII redaction in memory with safe audit logging (no raw PII on disk)."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, model_id

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_LABELED_BANK_RE = re.compile(
    r"((?:account(?:_no|\s*(?:no\.?|number|#))|a/c(?:\s*no\.?)?|acct(?:\s*no\.?)?)\s*[:=#\"']?\s*)"
    r"(\d[\d\s-]{4,17}\d)\b",
    re.IGNORECASE,
)
_BARE_BANK_RE = re.compile(r"(?<![0-9A-Fa-f.-])\d{13,18}(?![0-9A-Fa-f.-])")
_AADHAAR_RE = re.compile(r"(?<![0-9A-Za-z-])\d{4}[\s-]?\d{4}[\s-]?\d{4}(?![0-9A-Za-z-])")
_PHONE_PLUS91_RE = re.compile(r"(?<![0-9A-Za-z])\+91[\s-]?(?:\d[\s-]?){9}\d(?![0-9])")
_PHONE_LABELED_RE = re.compile(
    r"((?:phone|mobile|mob|tel|whatsapp|contact)\s*[:=#]?\s*)(?:\+91[\s-]?)?([6-9](?:[\s-]?\d){9})\b",
    re.IGNORECASE,
)


def _digits_only(text: str) -> str:
    return "".join(ch for ch in text if ch.isdigit())


def _apply_pattern(
    text: str,
    pattern: re.Pattern[str],
    entity_type: str,
    replacer: Any,
    spans: list[dict[str, Any]],
) -> tuple[str, int]:
    hits = 0

    def _sub(match: re.Match[str]) -> str:
        nonlocal hits
        res = replacer(match)
        if res is None:
            return match.group(0)
        replacement, masked_val = res
        hits += 1
        spans.append(
            {
                "entity_type": entity_type,
                "start": match.start(),
                "end": match.end(),
                "masked": masked_val,
            }
        )
        return replacement

    return pattern.sub(_sub, text), hits


def _mask_labeled_bank(m: re.Match[str]) -> tuple[str, str] | None:
    digits = _digits_only(m.group(2))
    if len(digits) < 6:
        return None
    masked = f"XXXX XXXX {digits[-4:]}"
    return f"{m.group(1)}{masked}", masked


def _mask_last4(prefix: str, digits_src: str) -> tuple[str, str]:
    masked = f"{prefix}{_digits_only(digits_src)[-4:]}"
    return masked, masked


_SAFETY_RULES: tuple[tuple[re.Pattern[str], str, Any], ...] = (
    (_EMAIL_RE, "email", lambda _m: ("[REDACTED_EMAIL]", "[REDACTED_EMAIL]")),
    (_LABELED_BANK_RE, "bank_account", _mask_labeled_bank),
    (_BARE_BANK_RE, "bank_account", lambda m: _mask_last4("XXXX XXXX ", m.group(0))),
    (_AADHAAR_RE, "aadhaar", lambda m: _mask_last4("XXXX XXXX ", m.group(0))),
    (_PHONE_PLUS91_RE, "phone", lambda m: _mask_last4("XXXXXX", m.group(0))),
    (
        _PHONE_LABELED_RE,
        "phone",
        lambda m: (f"{m.group(1)}XXXXXX{_digits_only(m.group(2))[-4:]}", f"XXXXXX{_digits_only(m.group(2))[-4:]}"),
    ),
)


def _apply_safety_net(text: str) -> tuple[str, list[dict[str, Any]], int]:
    spans: list[dict[str, Any]] = []
    total_hits = 0
    for pattern, entity_type, replacer in _SAFETY_RULES:
        text, h = _apply_pattern(text, pattern, entity_type, replacer, spans)
        total_hits += h
    return text, spans, total_hits


def _sanitize_model_spans(entities: list[Any]) -> list[dict[str, Any]]:
    sanitized: list[dict[str, Any]] = []
    for ent in entities:
        if not isinstance(ent, dict):
            continue
        etype = str(ent.get("entity_type") or ent.get("label") or ent.get("type") or "pii").lower()
        raw_masked = str(ent.get("masked") or "").strip()
        raw_text = str(ent.get("text") or ent.get("value") or "").strip()
        if not raw_masked or (raw_text and raw_masked == raw_text):
            masked = "[REDACTED]"
        else:
            masked, _, _ = _apply_safety_net(raw_masked)
        sanitized.append(
            {
                "entity_type": etype,
                "start": int(ent.get("start") or 0),
                "end": int(ent.get("end") or 0),
                "masked": masked,
            }
        )
    return sanitized


def redact_text(text: str, sie: SIE | None = None) -> dict[str, Any]:
    """Redact PII from text via SIE PII model + deterministic regex safety net."""
    model_spans: list[dict[str, Any]] = []
    working = text
    if sie is not None and text.strip():
        res = sie.redact("pii", text)
        working = str(res.get("masked_text", text))
        model_spans = _sanitize_model_spans(res.get("entities", []))

    masked_text, safety_spans, safety_hits = _apply_safety_net(working)
    all_spans = model_spans + safety_spans
    counts = dict(sorted(Counter(s["entity_type"] for s in all_spans).items()))
    return {
        "masked_text": masked_text,
        "entity_types": sorted(counts.keys()),
        "entity_counts": counts,
        "spans": all_spans,
        "safety_net_hits": safety_hits,
    }


def _load_json_list(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TypeError(f"Expected JSON list in {path}, got {type(data).__name__}")
    for idx, entry in enumerate(data):
        if not isinstance(entry, dict) or not entry.get("item_id"):
            raise ValueError(f"Invalid entry at index {idx} in {path}: expected dict with 'item_id'")
    return data


def _collect_item_texts(readings_path: Path, translations_path: Path) -> dict[str, str]:
    texts: dict[str, str] = {}
    if readings_path.is_file():
        for rec in _load_json_list(readings_path):
            txt = str(rec.get("text") or "")
            if txt.strip():
                texts[str(rec["item_id"])] = txt
    if translations_path.is_file():
        for rec in _load_json_list(translations_path):
            txt = rec.get("english_text") or rec.get("original_text") or ""
            if isinstance(txt, str) and txt.strip():
                texts[str(rec["item_id"])] = txt
    return texts


def redact_case(
    case_id: str,
    readings_path: Path | None = None,
    translations_path: Path | None = None,
    out_path: Path | None = None,
    root: Path | None = None,
) -> dict[str, str]:
    """Redact PII in memory across readings/translations and write safe redaction_log.json."""
    base_root = root or DEFAULT_ROOT
    r_path = readings_path or (base_root / "runs" / case_id / "readings.json")
    t_path = translations_path or (base_root / "runs" / case_id / "translations.json")
    if not r_path.is_file() and not t_path.is_file():
        raise FileNotFoundError(f"Missing both {r_path} and {t_path}")

    item_texts = _collect_item_texts(r_path, t_path)
    sie = SIE(case_id=case_id, stage="redact")
    pii_model = model_id("pii")

    masked_by_item: dict[str, str] = {}
    logs: list[dict[str, Any]] = []
    for item_id, text in item_texts.items():
        res = redact_text(text, sie=sie)
        masked_by_item[item_id] = res["masked_text"]
        logs.append(
            {
                "item_id": item_id,
                "model": pii_model,
                "entity_types": res["entity_types"],
                "entity_counts": res["entity_counts"],
                "spans": res["spans"],
                "safety_net_hits": res["safety_net_hits"],
            }
        )

    target = out_path or (base_root / "runs" / case_id / "redaction_log.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(logs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return masked_by_item
