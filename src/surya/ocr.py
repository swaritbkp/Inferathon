"""Stage-3 document OCR with automatic fallback and English-anchor checking."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, model_id

DOCUMENT_TYPES = {
    "bill",
    "aadhaar",
    "bank_passbook",
    "cancelled_cheque",
    "dcr_undertaking",
}

DOC_ANCHORS: dict[str, tuple[str, ...]] = {
    "bill": ("consumer", "meter", "bill"),
    "aadhaar": ("aadhaar", "dob", "gender", "id no", "year of birth"),
    "bank_passbook": ("ifsc", "account"),
    "cancelled_cheque": ("ifsc", "account"),
    "dcr_undertaking": ("dcr", "serial", "module"),
}


def _load_yaml(root: Path, rel: str) -> dict[str, Any]:
    path = root / rel
    if not path.is_file():
        path = DEFAULT_ROOT / rel
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _validate_rel_path(wa_dir: Path, rel_path: str) -> Path:
    rel = Path(rel_path) if rel_path else None
    if not rel_path or rel is None or rel.is_absolute() or bool(rel.drive):
        raise ValueError(f"Invalid relative image path: {rel_path!r}")
    base = wa_dir.resolve()
    target = (base / rel).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f"Path traversal in image reference: {rel_path!r}")
    return target


def _resolve_media_path(wa_dir: Path, rel_path: str) -> Path:
    target = _validate_rel_path(wa_dir, rel_path)
    if not target.is_file():
        raise FileNotFoundError(f"Missing document image for OCR: {target}")
    return target


def _has_anchors(doc_type: str, text: str) -> bool:
    anchors = DOC_ANCHORS.get(doc_type, ())
    if not anchors:
        return True
    lowered = text.lower()
    return any(token in lowered for token in anchors)


def _should_fallback(doc_type: str, reading: dict[str, Any], min_conf: float) -> bool:
    text = str(reading.get("text", "")).strip()
    if not text:
        return True
    if float(reading.get("confidence", 0.0)) < min_conf:
        return True
    return not _has_anchors(doc_type, text)


def _pick_reading(
    doc_type: str,
    primary: dict[str, Any],
    fallback: dict[str, Any],
    min_conf: float,
) -> tuple[str, dict[str, Any]]:
    p_text = str(primary.get("text", "")).strip()
    f_text = str(fallback.get("text", "")).strip()
    if f_text and not p_text:
        return "ocr_fallback", fallback
    if p_text and not f_text:
        return "ocr", primary

    p_anch = _has_anchors(doc_type, p_text)
    f_anch = _has_anchors(doc_type, f_text)
    p_conf = float(primary.get("confidence", 0.0))
    f_conf = float(fallback.get("confidence", 0.0))
    if f_anch and not p_anch:
        return "ocr_fallback", fallback
    if p_anch and not f_anch:
        return "ocr", primary
    if f_conf > p_conf and f_text:
        return "ocr_fallback", fallback
    return "ocr", primary


def _ocr_one(
    item: dict[str, Any],
    wa_dir: Path,
    sie: SIE,
    min_conf: float,
    ocr_lang: str,
) -> dict[str, Any]:
    doc_type = str(item["doc_type"])
    media_path = _resolve_media_path(wa_dir, str(item.get("path", "")))
    primary = sie.ocr("ocr", str(media_path))

    chosen_key = "ocr"
    chosen = primary
    fallback_used = False
    if _should_fallback(doc_type, primary, min_conf):
        fallback_used = True
        fallback = sie.ocr("ocr_fallback", str(media_path))
        chosen_key, chosen = _pick_reading(doc_type, primary, fallback, min_conf)

    final_text = str(chosen.get("text", ""))
    final_md = str(chosen.get("markdown", final_text))
    final_conf = round(float(chosen.get("confidence", 0.0)), 4)
    needs_rerun = not final_text.strip() or final_conf < min_conf or not _has_anchors(doc_type, final_text)

    return {
        "item_id": item["item_id"],
        "doc_type": doc_type,
        "model": model_id(chosen_key),
        "fallback_used": fallback_used,
        "text": final_text,
        "markdown": final_md,
        "confidence": final_conf,
        "ocr_language": ocr_lang,
        "needs_rerun": needs_rerun,
    }


def _is_ocr_target(item: dict[str, Any], wa_dir: Path) -> bool:
    if item.get("doc_type") not in DOCUMENT_TYPES:
        return False
    kind = item.get("kind")
    if kind == "image":
        return True
    if kind == "pdf":
        # Escaping/invalid PDF paths fail loudly via _validate_rel_path; unbacked PDFs skip (legacy T4 compat).
        return _validate_rel_path(wa_dir, str(item.get("path") or "")).is_file()
    return False


def ocr_case(
    case_id: str,
    whatsapp_dir: Path | None = None,
    classified_path: Path | None = None,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Run OCR on classified document images and write runs/<case_id>/readings.json."""
    base_root = root or DEFAULT_ROOT
    src_classified = classified_path or (base_root / "runs" / case_id / "classified.json")
    if not src_classified.is_file():
        raise FileNotFoundError(f"Missing classified items file: {src_classified}")

    wa_dir = whatsapp_dir or (base_root / "data" / "cases" / case_id / "whatsapp")
    thresholds = _load_yaml(base_root, "config/thresholds.yaml")
    models_cfg = _load_yaml(base_root, "config/models.yaml")
    min_conf = float(thresholds.get("ocr_min_conf", 0.75))
    ocr_lang = str(models_cfg.get("languages", {}).get("ocr_language", "en"))

    classified = json.loads(src_classified.read_text(encoding="utf-8"))
    if not isinstance(classified, list):
        raise TypeError(f"Expected JSON list of classified items in {src_classified}")
    doc_items = [item for item in classified if _is_ocr_target(item, wa_dir)]

    sie = SIE(case_id=case_id, stage="ocr")
    readings = [_ocr_one(item, wa_dir, sie, min_conf, ocr_lang) for item in doc_items]

    target = out_path or (base_root / "runs" / case_id / "readings.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(readings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return readings
