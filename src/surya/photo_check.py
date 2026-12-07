"""Stage-7 site photo verification (array panel count, edge cut, blur, geo overlay, EXIF)."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import piexif
import yaml
from jsonschema import Draft202012Validator
from PIL import Image, ImageFilter, ImageStat

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE

SITE_PHOTO_TYPES = {"array_photo", "roof_photo", "inverter_label", "net_meter", "selfie_with_plant"}
SELFIE_LABELS = ["person standing next to solar panels", "person alone", "empty roof"]
_SERIAL_LABELED_RE = re.compile(
    r"(?:S/?N|SERIAL(?:\s*(?:NO\.?|NUMBER|#))?)\s*[:=#]?\s*(?=[A-Z0-9-]*\d)([A-Z0-9][A-Z0-9-]{4,})",
    re.IGNORECASE,
)
_METER_LABELED_RE = re.compile(
    r"(?:MTR\s*NO|METER\s*(?:NO\.?|NUMBER|#)?)\s*[:=#]?\s*(?=[A-Z0-9-]*\d)([A-Z0-9][A-Z0-9-]{4,})", re.IGNORECASE
)
_TOKEN_ID_RE = re.compile(r"\b(?=[A-Z0-9-]*\d)[A-Z0-9]{2,}[A-Z0-9-]{4,}\b")
_SKIP_FALLBACK_LINE_RE = re.compile(r"^\s*(?:MODEL|RATING|EXPORT)\b", re.IGNORECASE)
_LAP_KERNEL = ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128)
_LAT_LON_RE = re.compile(
    r"Lat\s*[:=]?\s*([-+]?\d+(?:\.\d+)?)\s*(?:deg|°)?[^0-9A-Za-z+-]+(?:Long?|Lng)\s*[:=]?\s*([-+]?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_TS_RE = re.compile(r"\b\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}(?::\d{2})?(?:\s*IST)?\b")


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


def _resolve_photo_path(wa_dir: Path, rel_path: str) -> Path:
    if not rel_path or Path(rel_path).is_absolute():
        raise ValueError(f"Invalid relative photo path: {rel_path!r}")
    base = wa_dir.resolve()
    target = (base / rel_path).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f"Path traversal in photo reference: {rel_path!r}")
    if not target.is_file():
        raise FileNotFoundError(f"Missing photo file: {target}")
    return target


def _load_case_context(
    case_id: str,
    base_root: Path,
    declared_count: int | None,
    site_latlon: tuple[float, float] | None,
) -> tuple[int | None, tuple[float, float] | None]:
    case_path = base_root / "data" / "cases" / case_id / "case.yaml"
    if not case_path.is_file():
        return declared_count, site_latlon
    case_data = yaml.safe_load(case_path.read_text(encoding="utf-8")) or {}
    truth = case_data.get("truth", {}) if isinstance(case_data, dict) else {}
    if declared_count is None:
        cnt = truth.get("plant", {}).get("module_count")
        if cnt is not None:
            declared_count = int(cnt)
    if site_latlon is None:
        site = truth.get("site", {})
        if "lat" in site and "lon" in site:
            site_latlon = (float(site["lat"]), float(site["lon"]))
    return declared_count, site_latlon


def _blur_score(img: Image.Image) -> float:
    gray = img.convert("L")
    lap = gray.filter(_LAP_KERNEL)
    return round(float(ImageStat.Stat(lap).var[0]), 2)


def _dms_to_deg(dms: Any, ref: Any) -> float | None:
    if not isinstance(dms, (list, tuple)) or len(dms) != 3:
        return None
    parts: list[float] = []
    for num, den in dms:
        if not den:
            return None
        parts.append(float(num) / float(den))
    deg = parts[0] + parts[1] / 60.0 + parts[2] / 3600.0
    ref_str = ref.decode("ascii", errors="ignore") if isinstance(ref, bytes) else str(ref or "")
    if ref_str.upper() in ("S", "W"):
        deg = -deg
    return round(deg, 6)


def _read_exif(img_path: Path) -> dict[str, Any]:
    try:
        data = piexif.load(str(img_path))
    except (piexif.InvalidImageDataError, ValueError, OSError):
        return {}
    out: dict[str, Any] = {}
    gps = data.get("GPS", {})
    lat = _dms_to_deg(gps.get(piexif.GPSIFD.GPSLatitude), gps.get(piexif.GPSIFD.GPSLatitudeRef))
    lon = _dms_to_deg(gps.get(piexif.GPSIFD.GPSLongitude), gps.get(piexif.GPSIFD.GPSLongitudeRef))
    if lat is not None and lon is not None:
        out["lat"] = lat
        out["lon"] = lon
    raw_dt = data.get("Exif", {}).get(piexif.ExifIFD.DateTimeOriginal) or data.get("0th", {}).get(
        piexif.ImageIFD.DateTime
    )
    if isinstance(raw_dt, bytes):
        dt_str = raw_dt.decode("ascii", errors="ignore").strip("\x00 ")
        if dt_str:
            out["time"] = dt_str
    return out


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = min(1.0, max(0.0, math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _is_finite_num(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val))


def _scored_boxes(raw_dets: Any, min_score: float) -> list[tuple[float, list[float]]]:
    if not isinstance(raw_dets, list):
        return []
    scored: list[tuple[float, list[float]]] = []
    for det in raw_dets:
        if not isinstance(det, dict):
            continue
        raw_score = det.get("score") if det.get("score") is not None else det.get("confidence", 1.0)
        if not _is_finite_num(raw_score):
            continue
        score = float(raw_score)
        box = det.get("box", det.get("bbox"))
        if score >= min_score and isinstance(box, list) and len(box) == 4 and all(_is_finite_num(v) for v in box):
            coords = [float(v) for v in box]
            if coords[2] > coords[0] and coords[3] > coords[1]:
                scored.append((score, coords))
    return scored


_BOX_FLOOR = 0.20  # absolute minimum detector score (D-017)
_BOX_REL = 0.60    # a box counts if it scores >= 60% of the best single-panel box (D-017)


def _filter_boxes(raw_dets: Any, min_score: float) -> list[list[float]]:
    """Keep panel boxes scoring >= min(min_score, 0.6 x best non-group box), floor 0.2. Live Grounding DINO scores
    single panels 0.28-0.38 on our photos while synthetic fixtures score ~0.9, so a fixed cut drops a whole row."""
    scored = _scored_boxes(raw_dets, min(_BOX_FLOOR, min_score))
    boxes = [b for _, b in scored]
    singles = [(s, b) for s, b in scored if sum(_contains(b, o) for o in boxes) < 2]
    if not singles:
        return []
    thr = min(min_score, _BOX_REL * max(s for s, _ in singles))
    return _drop_group_and_odd_boxes([b for s, b in scored if s >= thr])


def _contains(outer: list[float], inner: list[float], slack: float = 4.0) -> bool:
    return (outer[0] - slack <= inner[0] and outer[1] - slack <= inner[1]
            and outer[2] + slack >= inner[2] and outer[3] + slack >= inner[3] and outer != inner)


def _drop_group_and_odd_boxes(boxes: list[list[float]]) -> list[list[float]]:
    """Live Grounding DINO also returns one box around the whole array and stray strips (e.g. the geo overlay band).
    Drop any box that encloses 2+ other boxes, then any box whose aspect ratio is > 2.5x off the median (D-017)."""
    if len(boxes) < 3:
        return boxes
    kept = [b for b in boxes if sum(_contains(b, o) for o in boxes) < 2]
    if len(kept) < 3:
        return kept
    aspects = sorted((b[2] - b[0]) / (b[3] - b[1]) for b in kept)
    med = aspects[len(aspects) // 2]
    return [b for b in kept if med / 2.5 <= (b[2] - b[0]) / (b[3] - b[1]) <= med * 2.5]


def _has_edge_cut(boxes: list[list[float]], width: int, height: int, margin: float) -> bool:
    for x1, y1, x2, y2 in boxes:
        if x1 <= margin or y1 <= margin or x2 >= width - margin or y2 >= height - margin:
            return True
    return False


def _read_geo_overlay(
    img: Image.Image,
    item_id: str,
    crops_dir: Path,
    sie: SIE,
) -> dict[str, Any]:
    w, h = img.size
    crops_dir.mkdir(parents=True, exist_ok=True)
    crop_path = crops_dir / f"{item_id}_geo.jpg"
    img.crop((0, int(h * 0.66), w, h)).convert("RGB").save(crop_path, format="JPEG", quality=95)
    text = str(sie.ocr("ocr", str(crop_path)).get("text") or "")
    out: dict[str, Any] = {"present": False}
    m_latlon = _LAT_LON_RE.search(text)
    if m_latlon:
        out["lat"] = float(m_latlon.group(1))
        out["lon"] = float(m_latlon.group(2))
        out["present"] = True
    elif "gps map camera" in text.lower():
        out["present"] = True
    m_ts = _TS_RE.search(text)
    if m_ts:
        out["timestamp"] = m_ts.group(0)
    return out


def _detect_array_panels(
    img_path: Path,
    width: int,
    height: int,
    sie: SIE,
    thresholds: dict[str, Any],
    declared_count: int | None,
) -> tuple[list[list[float]], bool, list[str]]:
    issues: list[str] = []
    box_min = float(thresholds.get("detector_box_min", 0.35))
    margin = float(thresholds.get("module_edge_margin_px", 8))
    boxes = _filter_boxes(sie.detect("detector", str(img_path), ["solar panel"]), box_min)
    edge_cut = _has_edge_cut(boxes, width, height, margin)
    if edge_cut:
        issues.append("edge_cut")

    if (declared_count is not None and len(boxes) != declared_count) or not boxes:
        alt_boxes = _filter_boxes(sie.detect("detector_alt", str(img_path), ["solar panel"]), box_min)
        if len(alt_boxes) != len(boxes):
            issues.append("detector_disagreement")
        if not boxes:
            issues.append("no_panels_detected")
        if declared_count is not None and len(boxes) != declared_count:
            issues.append("module_count_mismatch")
    return boxes, edge_cut, issues


def _check_geo_evidence(
    item_id: str,
    img_path: Path,
    img: Image.Image,
    crops_dir: Path,
    sie: SIE,
    thresholds: dict[str, Any],
    site_latlon: tuple[float, float] | None,
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    issues: list[str] = []
    geo_overlay = _read_geo_overlay(img, item_id, crops_dir, sie)
    exif = _read_exif(img_path)
    overlay_coords = (geo_overlay["lat"], geo_overlay["lon"]) if "lat" in geo_overlay and "lon" in geo_overlay else None
    exif_coords = (exif["lat"], exif["lon"]) if "lat" in exif and "lon" in exif else None
    if overlay_coords is None and exif_coords is None:
        issues.append("missing_geo_overlay")

    max_dist = float(thresholds.get("geo_max_distance_m", 300))
    if site_latlon is not None:
        for coords in (exif_coords, overlay_coords):
            if coords is not None and _haversine_m(coords[0], coords[1], site_latlon[0], site_latlon[1]) > max_dist:
                issues.append("geo_far_from_site")
                break
    if (
        exif_coords is not None
        and overlay_coords is not None
        and _haversine_m(exif_coords[0], exif_coords[1], overlay_coords[0], overlay_coords[1]) > max_dist
    ):
        issues.append("geo_mismatch")
    return geo_overlay, exif, issues


def _check_array_photo(
    item_id: str,
    img_path: Path,
    img: Image.Image,
    crops_dir: Path,
    sie: SIE,
    thresholds: dict[str, Any],
    declared_count: int | None,
    site_latlon: tuple[float, float] | None,
) -> dict[str, Any]:
    issues: list[str] = []
    blur = _blur_score(img)
    if blur < float(thresholds.get("blur_laplacian_min", 80)):
        issues.append("blurry_photo")
    boxes, edge_cut, det_issues = _detect_array_panels(
        img_path, img.width, img.height, sie, thresholds, declared_count
    )
    geo_overlay, exif, geo_issues = _check_geo_evidence(
        item_id, img_path, img, crops_dir, sie, thresholds, site_latlon
    )
    issues.extend(det_issues)
    issues.extend(geo_issues)
    return {
        "item_id": item_id,
        "photo_type": "array_photo",
        "module_boxes": boxes,
        "module_count": len(boxes),
        "edge_cut": edge_cut,
        "blur": blur,
        "geo_overlay": geo_overlay,
        "exif": exif,
        "issues": issues,
    }


def _check_roof_photo(item_id: str, img_path: Path, img: Image.Image, thresholds: dict[str, Any]) -> dict[str, Any]:
    issues: list[str] = []
    blur = _blur_score(img)
    if blur < float(thresholds.get("blur_laplacian_min", 80)):
        issues.append("blurry_photo")
    return {
        "item_id": item_id,
        "photo_type": "roof_photo",
        "blur": blur,
        "exif": _read_exif(img_path),
        "issues": issues,
    }


def _detect_top_box(
    img_path: Path,
    width: int,
    height: int,
    prompt: str,
    sie: SIE,
    box_min: float,
) -> list[float]:
    candidates = [
        (score, box)
        for score, box in _scored_boxes(sie.detect("detector", str(img_path), [prompt]), box_min)
        if box[2] > 0.0 and box[3] > 0.0 and box[0] < width and box[1] < height
    ]
    if not candidates:
        return [0.0, 0.0, float(width), float(height)]
    return max(candidates, key=lambda pair: pair[0])[1]


def _crop_pad_upscale(img: Image.Image, box: list[float], out_path: Path) -> list[float]:
    x1, y1, x2, y2 = box
    bw, bh = max(1.0, x2 - x1), max(1.0, y2 - y1)
    px1 = max(0, int(x1 - 0.10 * bw))
    py1 = max(0, int(y1 - 0.10 * bh))
    px2 = min(img.width, int(x2 + 0.10 * bw))
    py2 = min(img.height, int(y2 + 0.10 * bh))
    if px2 <= px1 or py2 <= py1:
        px1, py1, px2, py2 = 0, 0, img.width, img.height
    out_path.parent.mkdir(parents=True, exist_ok=True)
    crop = img.crop((px1, py1, px2, py2)).convert("RGB")
    upscaled = crop.resize((max(1, crop.width * 2), max(1, crop.height * 2)), Image.Resampling.BICUBIC)
    upscaled.save(out_path, format="JPEG", quality=95)
    return [float(px1), float(py1), float(px2), float(py2)]


def _extract_token(text: str, labeled_re: re.Pattern[str]) -> str:
    m = labeled_re.search(text)
    if m:
        return m.group(1).strip().upper()
    filtered = "\n".join(line for line in text.splitlines() if not _SKIP_FALLBACK_LINE_RE.match(line))
    m_tok = _TOKEN_ID_RE.search(filtered.upper())
    return m_tok.group(0).strip().upper() if m_tok else ""


def _safe_score(val: Any) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return 0.0
    return float(val)


def _dual_ocr_token(
    crop_path: Path,
    labeled_re: re.Pattern[str],
    sie: SIE,
    min_conf: float,
) -> tuple[str, float, bool]:
    primary = sie.ocr("ocr", str(crop_path))
    p_val = _extract_token(str(primary.get("text") or ""), labeled_re)
    p_conf = _safe_score(primary.get("confidence", 0.0))
    if p_val and p_conf >= min_conf:
        return p_val, round(p_conf, 4), True

    fallback = sie.ocr("ocr_fallback", str(crop_path))
    f_val = _extract_token(str(fallback.get("text") or ""), labeled_re)
    f_conf = _safe_score(fallback.get("confidence", 0.0))
    agree = bool(p_val and f_val and p_val == f_val)
    if f_val and (not p_val or f_conf > p_conf):
        return f_val, round(f_conf, 4), agree
    return p_val, round(p_conf, 4), agree


def _check_labeled_photo(
    item_id: str,
    img_path: Path,
    img: Image.Image,
    crops_dir: Path,
    sie: SIE,
    thresholds: dict[str, Any],
    *,
    photo_type: str,
    detect_prompt: str,
    crop_suffix: str,
    labeled_re: re.Pattern[str],
    missing_issue: str,
    field_name: str,
) -> dict[str, Any]:
    issues: list[str] = []
    blur = _blur_score(img)
    if blur < float(thresholds.get("blur_laplacian_min", 80)):
        issues.append("blurry_photo")
    box_min = float(thresholds.get("detector_box_min", 0.35))
    serial_min = float(thresholds.get("ocr_serial_min_conf", 0.80))
    box = _detect_top_box(img_path, img.width, img.height, detect_prompt, sie, box_min)
    crop_path = crops_dir / f"{item_id}_{crop_suffix}.jpg"
    crop_box = _crop_pad_upscale(img, box, crop_path)
    val, conf, agree = _dual_ocr_token(crop_path, labeled_re, sie, serial_min)
    if not val:
        issues.append(missing_issue)
    elif not agree:
        issues.append("ocr_disagreement")
    return {
        "item_id": item_id,
        "photo_type": photo_type,
        "blur": blur,
        "exif": _read_exif(img_path),
        field_name: {"value": val, "conf": conf, "ocr_agree": agree, "crop_box": crop_box},
        "issues": issues,
    }


def _check_selfie_with_plant(
    item_id: str,
    img_path: Path,
    img: Image.Image,
    sie: SIE,
    thresholds: dict[str, Any],
) -> dict[str, Any]:
    issues: list[str] = []
    blur = _blur_score(img)
    if blur < float(thresholds.get("blur_laplacian_min", 80)):
        issues.append("blurry_photo")
    scores = sie.classify_image("image_classifier", str(img_path), SELFIE_LABELS)
    if isinstance(scores, dict) and scores:
        top_label, raw_top = max(scores.items(), key=lambda kv: _safe_score(kv[1]))
        top_score = _safe_score(raw_top)
    else:
        top_label, top_score = "", 0.0
    min_conf = float(thresholds.get("classify_min_conf", 0.45))
    if str(top_label) != "person standing next to solar panels" or top_score < min_conf:
        issues.append("missing_selfie_with_plant")
    return {
        "item_id": item_id,
        "photo_type": "selfie_with_plant",
        "blur": blur,
        "exif": _read_exif(img_path),
        "issues": issues,
    }


def _validate_photo_checks(records: list[dict[str, Any]], root: Path) -> None:
    schema_path = root / "schemas" / "photo_check.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "photo_check.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in records:
        validator.validate(rec)


def photo_check_case(
    case_id: str,
    whatsapp_dir: Path | None = None,
    classified_path: Path | None = None,
    out_path: Path | None = None,
    declared_count: int | None = None,
    site_latlon: tuple[float, float] | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Inspect site photos in classified.json and write runs/<case_id>/photo_checks.json."""
    base_root = root or DEFAULT_ROOT
    src_classified = classified_path or (base_root / "runs" / case_id / "classified.json")
    if not src_classified.is_file():
        raise FileNotFoundError(f"Missing classified items file: {src_classified}")

    classified = _load_json_list(src_classified)
    wa_dir = whatsapp_dir or (base_root / "data" / "cases" / case_id / "whatsapp")
    thresholds = _load_yaml(base_root, "config/thresholds.yaml")
    decl_cnt, site_coords = _load_case_context(case_id, base_root, declared_count, site_latlon)
    crops_dir = base_root / "runs" / case_id / "crops"
    sie = SIE(case_id=case_id, stage="photo_check")

    checks: list[dict[str, Any]] = []
    for item in classified:
        ptype = str(item.get("doc_type", ""))
        if item.get("kind") != "image" or ptype not in SITE_PHOTO_TYPES:
            continue
        item_id = str(item["item_id"])
        img_path = _resolve_photo_path(wa_dir, str(item.get("path", "")))
        with Image.open(img_path) as img:
            if ptype == "array_photo":
                checks.append(
                    _check_array_photo(item_id, img_path, img, crops_dir, sie, thresholds, decl_cnt, site_coords)
                )
            elif ptype == "roof_photo":
                checks.append(_check_roof_photo(item_id, img_path, img, thresholds))
            elif ptype == "inverter_label":
                checks.append(
                    _check_labeled_photo(
                        item_id,
                        img_path,
                        img,
                        crops_dir,
                        sie,
                        thresholds,
                        photo_type="inverter_label",
                        detect_prompt="inverter label",
                        crop_suffix="inverter",
                        labeled_re=_SERIAL_LABELED_RE,
                        missing_issue="missing_serial",
                        field_name="serial",
                    )
                )
            elif ptype == "net_meter":
                checks.append(
                    _check_labeled_photo(
                        item_id,
                        img_path,
                        img,
                        crops_dir,
                        sie,
                        thresholds,
                        photo_type="net_meter",
                        detect_prompt="electricity meter",
                        crop_suffix="meter",
                        labeled_re=_METER_LABELED_RE,
                        missing_issue="missing_meter_no",
                        field_name="meter_no",
                    )
                )
            elif ptype == "selfie_with_plant":
                checks.append(_check_selfie_with_plant(item_id, img_path, img, sie, thresholds))

    _validate_photo_checks(checks, base_root)
    target = out_path or (base_root / "runs" / case_id / "photo_checks.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(checks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return checks
