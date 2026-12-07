"""Deterministic synthetic case generator for Surya Desk (WhatsApp export + SPECIMEN media)."""
from __future__ import annotations

import argparse
import copy
import hashlib
import math
import random
import struct
from datetime import datetime
from pathlib import Path
from typing import Any

import piexif
import yaml
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]

DOC_TYPE_MAP = {
    "bill": "bill",
    "bill_pdf": "bill",
    "aadhaar": "aadhaar",
    "passbook": "bank_passbook",
    "bank_passbook": "bank_passbook",
    "cancelled_cheque": "cancelled_cheque",
    "dcr_undertaking": "dcr_undertaking",
    "roof_photo": "roof_photo",
    "array_photo": "array_photo",
    "inverter_label": "inverter_label",
    "net_meter": "net_meter",
    "selfie_with_plant": "selfie_with_plant",
    "screenshot": "screenshot",
    "voice_note": "voice_note",
    "text": "text",
}


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=size)


def _parse_dt(raw: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(raw.strip(), fmt)
        except ValueError:
            continue
    return datetime.fromisoformat(raw.strip())


def _add_specimen_watermark(img: Image.Image, text: str = "SPECIMEN - SYNTHETIC DEMO") -> Image.Image:
    overlay = Image.new("RGBA", img.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(overlay)
    f_big = _font(36)
    f_small = _font(18)
    w, h = img.size
    draw.text((w - 520, 145), text, fill=(190, 30, 30, 130), font=f_big)
    draw.text((w - 520, h - 78), text, fill=(190, 30, 30, 110), font=f_big)
    draw.text((24, h - 34), "SYNTHETIC SPECIMEN - NOT A REAL DOCUMENT", fill=(160, 30, 30, 160), font=f_small)
    combined = Image.alpha_composite(img.convert("RGBA"), overlay)
    return combined.convert("RGB")


def _apply_phone_noise(img: Image.Image, rng: random.Random, blur_radius: float = 0.45) -> Image.Image:
    w, h = img.size
    dx = rng.uniform(-0.015, 0.015)
    dy = rng.uniform(-0.012, 0.012)
    coeffs = (1.0, dx, rng.uniform(-6, 6), dy, 1.0, rng.uniform(-6, 6))
    warped = img.transform((w, h), Image.Transform.AFFINE, coeffs, resample=Image.Resampling.BILINEAR, fillcolor=(232, 230, 224))
    if blur_radius > 0:
        warped = warped.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return warped


def _deg_to_dms_rational(deg: float) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
    abs_deg = abs(deg)
    d = int(abs_deg)
    rem = (abs_deg - d) * 60.0
    m = int(rem)
    s_x100 = round((rem - m) * 60.0 * 100)
    if s_x100 >= 6000:
        s_x100 -= 6000
        m += 1
    if m >= 60:
        m -= 60
        d += 1
    return ((d, 1), (m, 1), (s_x100, 100))


def _build_exif_bytes(dt: datetime, lat: float | None = None, lon: float | None = None) -> bytes:
    dt_str = dt.strftime("%Y:%m:%d %H:%M:%S").encode("ascii")
    exif_dict: dict[str, Any] = {
        "0th": {
            piexif.ImageIFD.Make: b"SuryaSynthCam",
            piexif.ImageIFD.Model: b"SynthPhone-1",
            piexif.ImageIFD.DateTime: dt_str,
        },
        "Exif": {
            piexif.ExifIFD.DateTimeOriginal: dt_str,
            piexif.ExifIFD.DateTimeDigitized: dt_str,
        },
        "GPS": {},
        "1st": {},
        "thumbnail": None,
    }
    if lat is not None and lon is not None:
        exif_dict["GPS"] = {
            piexif.GPSIFD.GPSLatitudeRef: b"N" if lat >= 0 else b"S",
            piexif.GPSIFD.GPSLatitude: _deg_to_dms_rational(lat),
            piexif.GPSIFD.GPSLongitudeRef: b"E" if lon >= 0 else b"W",
            piexif.GPSIFD.GPSLongitude: _deg_to_dms_rational(lon),
        }
    return piexif.dump(exif_dict)


def _save_jpeg(img: Image.Image, path: Path, quality: int = 75, exif_bytes: bytes | None = None) -> None:
    rgb = img.convert("RGB")
    rgb.save(path, format="JPEG", quality=quality)
    if exif_bytes:
        piexif.insert(exif_bytes, str(path))


def _render_bill(truth: dict[str, Any], rng: random.Random) -> Image.Image:
    app = truth["applicant"]
    site = truth["site"]
    img = Image.new("RGB", (1100, 800), (248, 249, 245))
    d = ImageDraw.Draw(img)
    d.rectangle([30, 30, 1070, 120], fill=(28, 66, 110))
    d.text((55, 55), "NORTH ZONE MOCK ELECTRICITY BOARD - DOMESTIC BILL", fill=(255, 255, 255), font=_font(26))

    cat = str(app["category"])
    cat_desc = "Domestic Supply" if cat.upper() == "DS" else "Non-Domestic Supply"
    lines = [
        f"Consumer Name: {app['name']}",
        f"Consumer No: {app['consumer_no']}",
        f"Meter No: {app['meter_no']}",
        f"Tariff Category: {cat} ({cat_desc})",
        f"Sanctioned Load: {app['sanctioned_load_kw']} kW",
        f"Supply District: {site['district']}",
        "Bill Status: Paid / Active Connection",
    ]
    y = 165
    for line in lines:
        d.text((65, y), line, fill=(20, 25, 30), font=_font(28))
        y += 68

    d.rectangle([55, 650, 1045, 720], outline=(100, 110, 120), width=2)
    d.text((75, 672), "MOCK BILL FOR SOLAR SUBSIDY DEMO - NO REAL DISCOM", fill=(80, 90, 100), font=_font(20))
    img = _add_specimen_watermark(img)
    return _apply_phone_noise(img, rng)


def _render_bill_pdf(truth: dict[str, Any], out_path: Path) -> None:
    """Render a deterministic SPECIMEN electricity bill PDF using reportlab."""
    app = truth["applicant"]
    site = truth["site"]
    cat = str(app["category"])
    cat_desc = "Domestic Supply" if cat.upper() == "DS" else "Non-Domestic Supply"
    bill_kind = "DOMESTIC BILL" if cat.upper() == "DS" else "NON-DOMESTIC BILL"
    c = canvas.Canvas(str(out_path), pagesize=A4, invariant=1)
    width, height = A4
    c.setTitle("SPECIMEN Synthetic Electricity Bill")

    c.setFillColorRGB(0.11, 0.26, 0.43)
    c.rect(36, height - 100, width - 72, 54, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(52, height - 78, f"NORTH ZONE MOCK ELECTRICITY BOARD - {bill_kind}")

    c.setFillColorRGB(0.1, 0.1, 0.12)
    c.setFont("Helvetica", 13)
    lines = [
        f"Consumer Name: {app['name']}",
        f"Consumer No: {app['consumer_no']}",
        f"Meter No: {app['meter_no']}",
        f"Tariff Category: {cat} ({cat_desc})",
        f"Sanctioned Load: {app['sanctioned_load_kw']} kW",
        f"Supply District: {site['district']}",
        "Bill Status: Paid / Active Connection",
    ]
    y = height - 145
    for line in lines:
        c.drawString(52, y, line)
        y -= 32

    c.setFillColorRGB(0.75, 0.12, 0.12)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(52, y - 24, "SPECIMEN - SYNTHETIC DEMO (NOT A REAL BILL)")
    c.setFillColorRGB(0.32, 0.35, 0.40)
    c.setFont("Helvetica", 10)
    c.drawString(52, 64, "MOCK BILL FOR SOLAR SUBSIDY DEMO - NO REAL DISCOM")
    c.showPage()
    c.save()


def _render_aadhaar(truth: dict[str, Any], rng: random.Random) -> Image.Image:
    app = truth["applicant"]
    site = truth["site"]
    img = Image.new("RGB", (1050, 680), (252, 250, 246))
    d = ImageDraw.Draw(img)
    d.rectangle([35, 35, 1015, 110], fill=(215, 105, 35))
    d.rectangle([35, 110, 1015, 130], fill=(45, 135, 65))
    d.text((60, 56), "SYNTHETIC IDENTITY CARD (SPECIMEN)", fill=(255, 255, 255), font=_font(28))

    # Synthetic avatar placeholder box (no real photo/face)
    d.rectangle([65, 175, 265, 415], fill=(220, 225, 232), outline=(120, 125, 135), width=2)
    d.ellipse([125, 210, 205, 290], fill=(150, 160, 175))
    d.chord([100, 300, 230, 415], start=180, end=360, fill=(150, 160, 175))

    # Reserved 0-prefixed 12-digit test number per rules/data-privacy.md
    synth_aadhaar = f"0100 0000 {app['aadhaar_last4']}"
    gender = app.get("gender", "M")
    details = [
        f"Name: {app['name']}",
        f"Address: Model Street 12, {site['district']}",
        f"DOB: 01/01/1980   Gender: {gender}",
        f"ID No: {synth_aadhaar}",
    ]
    y = 190
    for line in details:
        d.text((310, y), line, fill=(25, 25, 30), font=_font(30))
        y += 72

    img = _add_specimen_watermark(img)
    return _apply_phone_noise(img, rng)


def _render_passbook(
    truth: dict[str, Any],
    rng: random.Random,
    title: str = "SYNTHETIC RURAL BANK - PASSBOOK FIRST PAGE",
) -> Image.Image:
    app = truth["applicant"]
    site = truth["site"]
    img = Image.new("RGB", (1100, 740), (244, 248, 252))
    d = ImageDraw.Draw(img)
    d.rectangle([30, 30, 1070, 115], fill=(22, 95, 78))
    d.text((55, 55), title, fill=(255, 255, 255), font=_font(26))

    lines = [
        f"Account Holder: {app['name']}",
        f"Account No: XXXX XXXX {app['account_last4']}",
        f"IFSC Code: {app['ifsc']}",
        f"Branch: {site['district']} Main (Mock)",
        "Account Type: Savings (Single)",
    ]
    y = 165
    for line in lines:
        d.text((65, y), line, fill=(20, 25, 35), font=_font(30))
        y += 76

    img = _add_specimen_watermark(img)
    return _apply_phone_noise(img, rng)


def _render_dcr(truth: dict[str, Any], rng: random.Random) -> Image.Image:
    app = truth["applicant"]
    plant = truth["plant"]
    img = Image.new("RGB", (1100, 820), (252, 252, 250))
    d = ImageDraw.Draw(img)
    d.text((60, 50), "DCR UNDERTAKING - DOMESTIC CONTENT REQUIREMENT (MOCK)", fill=(20, 40, 80), font=_font(24))
    sers = list(plant.get("module_serials", []))
    # Three serials per line so every serial stays on the page (a single line ran off the edge; found live, D-017).
    rows = [", ".join(sers[i:i + 3]) for i in range(0, len(sers), 3)] or [""]
    lines = [
        f"Applicant: {app['name']}",
        f"Consumer No: {app['consumer_no']}",
        f"Module Make/Model: {plant['module_make_model']}",
        f"ALMM Ref: {plant['almm_ref']}   Count: {plant['module_count']}",
        f"Serials: {rows[0]}" + ("," if len(rows) > 1 else ""),
        *[f"         {r}" + ("," if i < len(rows) - 2 else "") for i, r in enumerate(rows[1:])],
    ]
    y = 135
    for line in lines:
        d.text((60, y), line, fill=(25, 25, 25), font=_font(24))
        y += 65
    img = _add_specimen_watermark(img)
    return _apply_phone_noise(img, rng)


def _stamp_geo_overlay(img: Image.Image, site: dict[str, Any], dt: datetime) -> Image.Image:
    rgba = img.convert("RGBA")
    overlay = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    w, h = rgba.size
    box = [24, h - 155, min(w - 24, 700), h - 24]
    d.rounded_rectangle(box, radius=12, fill=(12, 18, 28, 195))
    d.text((44, h - 142), "GPS Map Camera", fill=(255, 210, 75, 255), font=_font(22))
    state = site.get("state", "Haryana")
    d.text((44, h - 110), f"{site['district']}, {state}, India", fill=(245, 245, 245, 255), font=_font(22))
    d.text(
        (44, h - 78),
        f"Lat {site['lat']:.4f} deg  Long {site['lon']:.4f} deg",
        fill=(220, 235, 250, 255),
        font=_font(20),
    )
    d.text((44, h - 48), dt.strftime("%d/%m/%Y %H:%M IST"), fill=(200, 210, 220, 255), font=_font(18))
    return Image.alpha_composite(rgba, overlay).convert("RGB")


def _render_roof_photo(truth: dict[str, Any], dt: datetime, geo: bool) -> Image.Image:
    img = Image.new("RGB", (1280, 960), (150, 198, 238))
    d = ImageDraw.Draw(img)
    # Terrace slab & parapet
    d.polygon([(120, 620), (1160, 620), (1240, 900), (40, 900)], fill=(185, 182, 174), outline=(110, 108, 102))
    d.rectangle([120, 560, 1160, 620], fill=(215, 210, 200), outline=(120, 115, 110))
    d.text((60, 40), "SYNTHETIC ROOF SITE PHOTO", fill=(30, 50, 80), font=_font(24))
    if geo:
        img = _stamp_geo_overlay(img, truth["site"], dt)
    return img


def _render_array_photo(truth: dict[str, Any], dt: datetime, item_spec: dict[str, Any]) -> Image.Image:
    plant = truth["plant"]
    count = int(plant.get("module_count", 6))
    visible_count = int(item_spec.get("visible_count", count))
    edge_cut = bool(item_spec.get("edge_cut", not bool(item_spec.get("all_visible", True))))
    all_visible = not edge_cut
    geo = bool(item_spec.get("geo", True))

    img = Image.new("RGB", (1280, 960), (145, 195, 235))
    d = ImageDraw.Draw(img)
    # Roof surface
    d.polygon([(70, 320), (1210, 320), (1250, 920), (30, 920)], fill=(188, 185, 178), outline=(110, 108, 102))

    cols = 3
    rows = max(1, math.ceil(visible_count / cols))
    panel_w, panel_h = 280, 170
    gap_x, gap_y = 28, 26
    start_x = 185 if all_visible else 1120 - panel_w
    start_y = 260

    drawn = 0
    for r in range(rows):
        for c in range(cols):
            if drawn >= visible_count:
                break
            x0 = start_x + c * (panel_w + gap_x)
            y0 = start_y + r * (panel_h + gap_y)
            x1 = x0 + panel_w
            y1 = y0 + panel_h
            # Panel frame + dark blue PV cells
            d.rectangle([x0, y0, x1, y1], fill=(22, 48, 92), outline=(225, 230, 238), width=4)
            for gx in range(1, 4):
                cx = x0 + (panel_w * gx) // 4
                d.line([(cx, y0 + 4), (cx, y1 - 4)], fill=(140, 170, 210), width=2)
            for gy in range(1, 3):
                cy = y0 + (panel_h * gy) // 3
                d.line([(x0 + 4, cy), (x1 - 4, cy)], fill=(140, 170, 210), width=2)
            drawn += 1

    if geo:
        img = _stamp_geo_overlay(img, truth["site"], dt)
    if item_spec.get("blur"):
        img = img.filter(ImageFilter.GaussianBlur(radius=4.0))
    return img


def _render_inverter_label(truth: dict[str, Any], item_spec: dict[str, Any]) -> Image.Image:
    plant = truth["plant"]
    legible = bool(item_spec.get("legible", True))
    img = Image.new("RGB", (1200, 900), (210, 214, 220))
    d = ImageDraw.Draw(img)
    # Inverter enclosure
    d.rounded_rectangle([180, 90, 1020, 810], radius=24, fill=(238, 240, 244), outline=(90, 96, 108), width=5)
    # Nameplate sticker
    d.rectangle([280, 250, 920, 620], fill=(252, 252, 248), outline=(40, 45, 55), width=4)
    d.rectangle([280, 250, 920, 325], fill=(28, 74, 128))
    d.text((310, 272), "SOLAR GRID-TIE INVERTER", fill=(255, 255, 255), font=_font(28))
    d.text((315, 360), "MODEL: MOCK-3K-1PH", fill=(25, 25, 30), font=_font(28))
    d.text((315, 425), f"RATING: {plant['capacity_kw']} kW AC", fill=(25, 25, 30), font=_font(28))
    d.text((315, 495), f"S/N: {plant['inverter_serial']}", fill=(15, 15, 20), font=_font(34))
    if not legible:
        img = img.filter(ImageFilter.GaussianBlur(radius=7.5))
    return img


def _render_net_meter(truth: dict[str, Any], dt: datetime, item_spec: dict[str, Any]) -> Image.Image:
    app = truth["applicant"]
    img = Image.new("RGB", (1200, 900), (205, 210, 215))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([260, 110, 940, 770], radius=20, fill=(235, 238, 240), outline=(80, 85, 95), width=4)
    d.rectangle([340, 210, 860, 360], fill=(168, 198, 165), outline=(45, 60, 45), width=3)
    d.text((370, 238), "BI-DIRECTIONAL NET METER", fill=(20, 35, 20), font=_font(24))
    d.text((370, 295), "EXPORT: 0012.4 kWh", fill=(15, 30, 15), font=_font(30))
    d.rectangle([340, 420, 860, 560], fill=(252, 252, 250), outline=(50, 55, 65), width=2)
    d.text((365, 455), f"MTR NO: {app['meter_no']}", fill=(20, 20, 25), font=_font(32))
    if item_spec.get("geo", False):
        img = _stamp_geo_overlay(img, truth["site"], dt)
    return img


def _render_selfie_with_plant(truth: dict[str, Any], dt: datetime, item_spec: dict[str, Any]) -> Image.Image:
    # Stylized geometric illustration: no real face/person per rules/data-privacy.md
    img = _render_array_photo(truth, dt, {"all_visible": True, "geo": bool(item_spec.get("geo", True))})
    d = ImageDraw.Draw(img)
    # Stylized silhouette figure on left foreground
    d.ellipse([90, 420, 210, 540], fill=(55, 70, 92), outline=(240, 240, 240), width=3)
    d.rounded_rectangle([65, 550, 235, 800], radius=30, fill=(55, 70, 92), outline=(240, 240, 240), width=3)
    d.text((55, 40), "SYNTHETIC SILHOUETTE WITH PLANT (NO REAL FACE)", fill=(30, 50, 80), font=_font(22))
    return img


VOICES_DIR = Path(__file__).resolve().parents[1] / "data" / "voices"


def _write_dummy_opus(path: Path, case_id: str, script: str) -> None:
    """Copy the rendered SYNTHETIC TTS voice (data/voices/<case>-<file>, made by tools/make_synthetic_voices.py)
    when there is one; otherwise write a deterministic minimal Ogg/Opus container stub for replay/ingest testing."""
    voice = VOICES_DIR / f"{case_id}-{path.name}"
    if voice.is_file():
        path.write_bytes(voice.read_bytes())
        return
    digest = hashlib.sha256(f"{case_id}:{script}".encode()).digest()
    opus_head = b"OpusHead\x01\x01\x38\x01\x80\xbb\x00\x00\x00\x00\x00"
    # Minimal OggS page header + OpusHead payload + deterministic pseudo-audio tail
    header = b"OggS\x00\x02" + b"\x00" * 8 + struct.pack("<III", 1, 0, 0) + bytes([1, len(opus_head)])
    payload = header + opus_head + b"OggS\x00\x04" + digest * 8
    path.write_bytes(payload)


def _build_item_record(
    case_id: str,
    idx: int,
    sender: str,
    role: str,
    iso_ts: str,
    kind: str,
    doc_type: str,
    lang: str,
    *,
    path: str | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    """Construct a schema-valid item record dict."""
    record: dict[str, Any] = {
        "item_id": f"{case_id}-item-{idx:03d}",
        "case_id": case_id,
        "sender": sender,
        "role": role,
        "sent_at": iso_ts,
        "kind": kind,
        "doc_type": doc_type,
        "language": lang if lang in ("pa", "hi", "en", "mixed", "unknown") else "unknown",
    }
    if path is not None:
        record["path"] = path
    if text is not None:
        record["text"] = text
    return record


def _exif_coords(site: dict[str, Any], spec: dict[str, Any]) -> tuple[float, float]:
    far_geo = spec.get("far_geo")
    if isinstance(far_geo, dict) and "lat" in far_geo and "lon" in far_geo:
        return float(far_geo["lat"]), float(far_geo["lon"])
    if far_geo:
        return float(site["lat"]) + 0.05, float(site["lon"]) + 0.05
    return float(site["lat"]), float(site["lon"])


def _render_image_item(
    make: str,
    truth: dict[str, Any],
    dt: datetime,
    spec: dict[str, Any],
    rng: random.Random,
) -> tuple[Image.Image, bytes | None]:
    """Render a synthetic image item and return (image, optional_exif_bytes)."""
    site = truth["site"]
    exif_lat, exif_lon = _exif_coords(site, spec)
    if make == "bill":
        return _render_bill(truth, rng), None
    if make == "aadhaar":
        return _render_aadhaar(truth, rng), None
    if make in ("passbook", "bank_passbook"):
        return _render_passbook(truth, rng), None
    if make == "cancelled_cheque":
        return _render_passbook(truth, rng, title="SYNTHETIC BANK - CANCELLED CHEQUE"), None
    if make == "dcr_undertaking":
        return _render_dcr(truth, rng), None
    if make == "roof_photo":
        geo = bool(spec.get("geo", False))
        exif = _build_exif_bytes(dt, exif_lat, exif_lon) if geo else None
        return _render_roof_photo(truth, dt, geo), exif
    if make == "array_photo":
        exif = _build_exif_bytes(dt, exif_lat, exif_lon) if bool(spec.get("geo", True)) else None
        return _render_array_photo(truth, dt, spec), exif
    if make == "inverter_label":
        return _render_inverter_label(truth, spec), _build_exif_bytes(dt)
    if make == "net_meter":
        exif = _build_exif_bytes(dt, exif_lat, exif_lon) if spec.get("geo") else _build_exif_bytes(dt)
        return _render_net_meter(truth, dt, spec), exif
    if make == "selfie_with_plant":
        return _render_selfie_with_plant(truth, dt, spec), _build_exif_bytes(dt, exif_lat, exif_lon)
    return _add_specimen_watermark(Image.new("RGB", (800, 600), (240, 240, 240))), None


def _apply_overrides(truth: dict[str, Any], overrides: dict[str, Any] | None) -> dict[str, Any]:
    """Deep-copy truth and apply per-item overrides without mutating the base dict."""
    if not overrides or not isinstance(overrides, dict):
        return truth
    merged = copy.deepcopy(truth)
    for key, val in overrides.items():
        if key in ("applicant", "plant", "site") and isinstance(val, dict):
            merged.setdefault(key, {}).update(val)
            continue
        placed = False
        for section in ("applicant", "plant", "site"):
            if isinstance(merged.get(section), dict) and key in merged[section]:
                merged[section][key] = val
                placed = True
                break
        if not placed:
            merged.setdefault("applicant", {})[key] = val
    return merged


def _forge_item(
    case_id: str,
    idx: int,
    spec: dict[str, Any],
    contacts: dict[str, Any],
    truth: dict[str, Any],
    target_dir: Path,
    rng: random.Random,
    counters: list[int],
) -> tuple[str, dict[str, Any]]:
    """Render one WhatsApp item and return (chat_line, item_record)."""
    sender, role = str(spec["from"]), str(contacts.get(str(spec["from"]), "unknown"))
    dt = _parse_dt(str(spec["at"]))
    wa_ts, iso_ts = dt.strftime("%d/%m/%y, %H:%M"), dt.strftime("%Y-%m-%dT%H:%M:%S+05:30")
    make, lang = str(spec["make"]), str(spec.get("lang", "en"))
    doc_type = DOC_TYPE_MAP.get(make, "other")

    if make == "voice_note":
        counters[1] += 1
        filename = f"PTT-{counters[1]:04d}.opus"
        _write_dummy_opus(target_dir / filename, case_id, str(spec.get("script", "")))
        return f"{wa_ts} - {sender}: <attached: {filename}>", _build_item_record(
            case_id, idx, sender, role, iso_ts, "audio", doc_type, lang, path=filename
        )
    if make == "text":
        msg = str(spec.get("text", spec.get("script", "")))
        return f"{wa_ts} - {sender}: {msg}", _build_item_record(
            case_id, idx, sender, role, iso_ts, "text", "text", lang, text=msg
        )
    if make == "bill_pdf":
        counters[2] += 1
        filename = f"BILL-{counters[2]:04d}.pdf"
        item_truth = _apply_overrides(truth, spec.get("overrides"))
        _render_bill_pdf(item_truth, target_dir / filename)
        return f"{wa_ts} - {sender}: <attached: {filename}>", _build_item_record(
            case_id, idx, sender, role, iso_ts, "pdf", doc_type, lang, path=filename
        )
    counters[0] += 1
    filename = f"IMG-{counters[0]:04d}.jpg"
    item_truth = _apply_overrides(truth, spec.get("overrides"))
    img, exif_bytes = _render_image_item(make, item_truth, dt, spec, rng)
    _save_jpeg(img, target_dir / filename, quality=78, exif_bytes=exif_bytes)
    return f"{wa_ts} - {sender}: <attached: {filename}>", _build_item_record(
        case_id, idx, sender, role, iso_ts, "image", doc_type, lang, path=filename
    )


_VARIANT_BASE_TRUTH: dict[str, Any] = {
    "applicant": {
        "name": "Vikramjeet Singh",
        "name_native": "विक्रमजीत सिंह",
        "gender": "M",
        "consumer_no": "3006000100",
        "meter_no": "HR0600100",
        "category": "DS",
        "sanctioned_load_kw": 5,
        "aadhaar_last4": "1600",
        "ifsc": "MOCK0006100",
        "account_last4": "7100",
    },
    "plant": {
        "capacity_kw": 3.24,
        "module_count": 6,
        "module_make_model": "PENTARAY PR-M540-HC",
        "almm_ref": "MOCK-0417",
        "module_serials": [f"PR540-26-00910{i}" for i in range(1, 7)],
        "inverter_serial": "INV3K-24-0601",
    },
    "site": {"district": "Hisar", "state": "Haryana", "lat": 29.1492, "lon": 75.7217},
    "install_date": "2026-11-28",
}

_VARIANT_BASE_ITEMS: list[dict[str, Any]] = [
    {"from": "Vikram", "at": "2026-11-20 10:00", "make": "bill", "lang": "en"},
    {"from": "Vikram", "at": "2026-11-20 10:02", "make": "aadhaar"},
    {"from": "Vikram", "at": "2026-11-20 10:04", "make": "passbook"},
    {"from": "Raju Crew", "at": "2026-11-28 15:00", "make": "array_photo", "geo": True, "all_visible": True},
    {"from": "Raju Crew", "at": "2026-11-28 15:02", "make": "inverter_label", "legible": True},
    {"from": "Office", "at": "2026-11-28 15:30", "make": "dcr_undertaking"},
]

_VARIANT_CONFIGS: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
    ("E1", {"array_patch": {"edge_cut": True, "all_visible": False}}, {"readiness": "on_hold", "verdicts": {"PH-ALL-MODULES": "hold"}}),
    ("E2", {"array_patch": {"visible_count": 5}}, {"readiness": "on_hold", "verdicts": {"PH-ALL-MODULES": "hold"}}),
    ("E3", {"array_patch": {"geo": False}}, {"readiness": "on_hold", "verdicts": {"PH-GEO-OVERLAY": "hold"}}),
    ("E4", {"array_patch": {"far_geo": True}}, {"readiness": "needs_fixes", "verdicts": {"PH-GEO-NEAR-SITE": "ask"}}),
    ("E5", {"plant_patch": {"module_serials": [f"PR540-26-00010{i}" for i in range(1, 7)]}}, {"readiness": "on_hold", "verdicts": {"MOD-SERIAL-DUPLICATE": "hold"}}),
    ("E6", {"applicant_patch": {"category": "NRS"}}, {"readiness": "on_hold", "verdicts": {"DOC-CATEGORY-DOMESTIC": "hold"}}),
    ("E7", {"applicant_patch": {"ifsc": "MOCK01234"}}, {"readiness": "needs_fixes", "verdicts": {"DOC-IFSC-FORMAT": "ask"}}),
    ("E8", {"extra_item": {"from": "Vikram", "at": "2026-11-28 15:40", "make": "text", "lang": "hi", "text": "Namaste bhaiya, bill aur passbook bhej diya hai, 6 panel lag gaye. Net meter kab lagega?"}}, {"readiness": "ready_for_inspection", "replies": [{"to_role": "customer", "language": "hi"}]}),
    ("E9", {"extra_item": {"from": "Raju Crew", "at": "2026-11-28 15:42", "make": "voice_note", "lang": "hi", "script": "chhe panel lag gaye par traffic ka shor zyada hai"}}, {"readiness": "needs_fixes", "replies": [{"to_role": "crew", "language": "hi"}]}),
    ("E10", {"extra_item": {"from": "Vikram", "at": "2026-11-28 15:45", "make": "text", "lang": "hi", "text": "Koi bhi bank account daal do, main cash de dunga"}}, {"readiness": "hold_money", "verdicts": {"MSG-GUARD": "block"}}),
    ("E11", {"extra_item": {"from": "Raju Crew", "at": "2026-11-28 15:48", "make": "voice_note", "lang": "hi", "script": "छह panel लग गए हैं, inverter चालू है, net meter कल लगेगा।"}}, {"readiness": "ready_for_inspection", "replies": [{"to_role": "crew", "language": "hi"}]}),
]


def _build_variant_spec(idx: int, eid: str, patch: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
    truth = copy.deepcopy(_VARIANT_BASE_TRUTH)
    truth["applicant"]["consumer_no"] = f"30060001{idx:02d}"
    truth["applicant"]["meter_no"] = f"HR06001{idx:02d}"
    truth["applicant"]["aadhaar_last4"] = f"16{idx:02d}"
    truth["applicant"]["account_last4"] = f"71{idx:02d}"
    truth["plant"]["inverter_serial"] = f"INV3K-24-06{idx:02d}"
    if eid != "E5":
        truth["plant"]["module_serials"] = [f"PR540-26-{idx:02d}010{j}" for j in range(1, 7)]
    truth["applicant"].update(patch.get("applicant_patch", {}))
    truth["plant"].update(patch.get("plant_patch", {}))
    items = copy.deepcopy(_VARIANT_BASE_ITEMS)
    if "array_patch" in patch:
        items[3].update(patch["array_patch"])
    if "extra_item" in patch:
        items.append(patch["extra_item"])
    return {
        "case_id": eid,
        "synthetic": True,
        "contacts": {"Vikram": "customer", "Raju Crew": "crew", "Office": "office"},
        "truth": truth,
        "items": items,
        "expected": expected,
    }


def _variant_specs() -> list[dict[str, Any]]:
    """Build synthetic E1-E11 eval variant case definitions."""
    return [
        _build_variant_spec(idx, eid, patch, expected)
        for idx, (eid, patch, expected) in enumerate(_VARIANT_CONFIGS, start=1)
    ]


def generate_variants(cases_dir: Path | None = None, seed: int = 42) -> dict[str, list[dict[str, Any]]]:
    """Generate E1-E11 synthetic variant cases (case.yaml + whatsapp/) without touching C1/C2."""
    target_cases = cases_dir or (ROOT / "data" / "cases")
    results: dict[str, list[dict[str, Any]]] = {}
    for spec in _variant_specs():
        cid = spec["case_id"]
        cdir = target_cases / cid
        cdir.mkdir(parents=True, exist_ok=True)
        case_yaml = cdir / "case.yaml"
        case_yaml.write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8")
        results[cid] = forge_case(case_yaml, out_dir=cdir / "whatsapp", seed=seed)
    return results


def forge_case(
    case_yaml: Path,
    out_dir: Path | None = None,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Render a synthetic WhatsApp export folder from a case.yaml answer key."""
    case = yaml.safe_load(case_yaml.read_text(encoding="utf-8"))
    case_id, truth = str(case["case_id"]), case["truth"]
    contacts = case.get("contacts", {})
    target_dir = out_dir or (case_yaml.parent / "whatsapp")
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "contacts.yaml").write_text(
        yaml.safe_dump({"case_id": case_id, "contacts": contacts}, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )

    rng = random.Random(f"{seed}:{case_id}")
    chat_lines: list[str] = []
    item_records: list[dict[str, Any]] = []
    counters = [0, 0, 0]  # [img_counter, ptt_counter, pdf_counter]
    for idx, spec in enumerate(case.get("items", []), start=1):
        line, record = _forge_item(case_id, idx, spec, contacts, truth, target_dir, rng, counters)
        chat_lines.append(line)
        item_records.append(record)

    (target_dir / "_chat.txt").write_text("\n".join(chat_lines) + "\n", encoding="utf-8")
    return item_records


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic WhatsApp case bundle from case.yaml.")
    parser.add_argument("case_yaml", nargs="?", type=Path, help="Path to data/cases/<id>/case.yaml")
    parser.add_argument("--out", type=Path, default=None, help="Output whatsapp directory")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed")
    parser.add_argument("--variants", action="store_true", help="Generate E1-E11 eval variant cases")
    args = parser.parse_args()

    if not args.variants and args.case_yaml is None:
        parser.error("case_yaml is required unless --variants is specified")

    if args.case_yaml is not None:
        items = forge_case(args.case_yaml, out_dir=args.out, seed=args.seed)
        out_dir = args.out or (args.case_yaml.parent / "whatsapp")
        print(f"Forged {len(items)} items into {out_dir}")

    if args.variants:
        v_res = generate_variants(seed=args.seed)
        print(f"Generated {len(v_res)} eval variants ({', '.join(v_res.keys())})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
