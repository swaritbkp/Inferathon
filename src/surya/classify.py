"""Classify ingested WhatsApp items (image doc_type, text intent, audio voice_note)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE

IMAGE_LABEL_MAP: dict[str, str] = {
    "electricity bill": "bill",
    "aadhaar card": "aadhaar",
    "bank passbook": "bank_passbook",
    "cancelled cheque": "cancelled_cheque",
    "dcr undertaking": "dcr_undertaking",
    "roof photo": "roof_photo",
    "solar array photo": "array_photo",
    "inverter nameplate": "inverter_label",
    "net meter": "net_meter",
    "selfie with solar plant": "selfie_with_plant",
    "photo of a screen": "screenshot",
}
IMAGE_LABELS: list[str] = list(IMAGE_LABEL_MAP.keys())

TEXT_INTENT_LABELS: list[str] = [
    "status_update",
    "document_sent",
    "question",
    "complaint",
    "payment_talk",
]


def _load_thresholds(root: Path) -> dict[str, Any]:
    path = root / "config" / "thresholds.yaml"
    if not path.is_file():
        path = DEFAULT_ROOT / "config" / "thresholds.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _top_prediction(scores: dict[str, float]) -> tuple[str, float]:
    if not scores:
        return "", 0.0
    label, score = max(scores.items(), key=lambda kv: float(kv[1]))
    return str(label), float(score)


def _classify_image_item(
    item: dict[str, Any],
    wa_dir: Path,
    sie: SIE,
    min_conf: float,
) -> dict[str, Any]:
    raw_path = item.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError(f"Image item {item.get('item_id')!r} is missing a valid 'path'.")
    rel_path = Path(raw_path)
    if rel_path.is_absolute() or bool(rel_path.drive):
        raise ValueError(f"Image path must be relative to whatsapp_dir: {raw_path!r}")
    media_path = (wa_dir / rel_path).resolve()
    if not media_path.is_relative_to(wa_dir.resolve()):
        raise ValueError(f"Image path escapes whatsapp_dir: {raw_path!r}")
    if not media_path.is_file():
        raise FileNotFoundError(f"Missing image for classification: {media_path}")
    scores = sie.classify_image("image_classifier", str(media_path), IMAGE_LABELS)
    top_label, top_score = _top_prediction(scores)
    doc_type = IMAGE_LABEL_MAP.get(top_label, "other") if top_score >= min_conf else "other"
    return {**item, "doc_type": doc_type, "doc_type_conf": round(top_score, 4)}


def _classify_text_item(item: dict[str, Any], sie: SIE, min_conf: float) -> dict[str, Any]:
    text = str(item.get("text", "")).strip()
    if not text:
        return {**item, "doc_type": "other", "doc_type_conf": 0.0}
    scores = sie.classify_text("text_classifier", text, TEXT_INTENT_LABELS)
    top_intent, top_score = _top_prediction(scores)
    doc_type = "text" if top_score >= min_conf else "other"
    out = {**item, "doc_type": doc_type, "doc_type_conf": round(top_score, 4)}
    if top_intent and top_score >= min_conf:
        out["intent"] = top_intent
        out["intent_conf"] = round(top_score, 4)
    return out


def _classify_pdf_item(item: dict[str, Any]) -> dict[str, Any]:
    name = str(item.get("path", "")).lower()
    if "dcr" in name:
        return {**item, "doc_type": "dcr_undertaking", "doc_type_conf": 0.85}
    if "bill" in name:
        return {**item, "doc_type": "bill", "doc_type_conf": 0.85}
    return {**item, "doc_type": "other", "doc_type_conf": 0.5}


def _classify_one(item: dict[str, Any], wa_dir: Path, sie: SIE, min_conf: float) -> dict[str, Any]:
    kind = item.get("kind")
    if kind == "image":
        return _classify_image_item(item, wa_dir, sie, min_conf)
    if kind == "audio":
        return {**item, "doc_type": "voice_note", "doc_type_conf": 1.0}
    if kind == "text":
        return _classify_text_item(item, sie, min_conf)
    if kind == "pdf":
        return _classify_pdf_item(item)
    return {**item, "doc_type": "other", "doc_type_conf": 0.0}


def _validate_classified(items: list[dict[str, Any]], root: Path) -> None:
    schema_path = root / "schemas" / "item.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "item.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    for item in items:
        validator.validate(item)


def classify_case(
    case_id: str,
    whatsapp_dir: Path | None = None,
    items_path: Path | None = None,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Classify items in runs/<case_id>/items.json and write runs/<case_id>/classified.json."""
    base_root = root or DEFAULT_ROOT
    src_items = items_path or (base_root / "runs" / case_id / "items.json")
    if not src_items.is_file():
        raise FileNotFoundError(f"Missing ingested items file: {src_items}")

    wa_dir = whatsapp_dir or (base_root / "data" / "cases" / case_id / "whatsapp")
    min_conf = float(_load_thresholds(base_root).get("classify_min_conf", 0.45))
    items = json.loads(src_items.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        raise TypeError(f"Expected JSON list of items in {src_items}")

    sie = SIE(case_id=case_id, stage="classify")
    classified = [_classify_one(item, wa_dir, sie, min_conf) for item in items]
    _validate_classified(classified, base_root)

    target = out_path or (base_root / "runs" / case_id / "classified.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(classified, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return classified
