"""Failing-first tests for T10: inverter label, net meter, and selfie-with-plant photo checks."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from PIL import Image, ImageFilter
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _crop_pad_2x(src: Path, box: list[float], dst: Path) -> None:
    with Image.open(src) as im:
        x1, y1, x2, y2 = box
        bw, bh = x2 - x1, y2 - y1
        px1 = max(0, int(x1 - 0.10 * bw))
        py1 = max(0, int(y1 - 0.10 * bh))
        px2 = min(im.width, int(x2 + 0.10 * bw))
        py2 = min(im.height, int(y2 + 0.10 * bh))
        crop = im.crop((px1, py1, px2, py2)).convert("RGB")
        upscaled = crop.resize((max(1, crop.width * 2), max(1, crop.height * 2)), Image.Resampling.BICUBIC)
        upscaled.save(dst, format="JPEG", quality=95)


def test_photo_check_c1_inverter_and_selfie_pass(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case
    from surya.ingest import ingest_case
    from surya.photo_check import photo_check_case

    src_wa = ROOT / "data" / "cases" / "C1" / "whatsapp"
    dst_wa = tmp_path / "data" / "cases" / "C1" / "whatsapp"
    dst_wa.mkdir(parents=True)
    for f in src_wa.iterdir():
        if f.is_file():
            (dst_wa / f.name).write_bytes(f.read_bytes())
    (tmp_path / "data" / "cases" / "C1" / "case.yaml").write_text(
        (ROOT / "data" / "cases" / "C1" / "case.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    ingest_case("C1", root=tmp_path)
    classify_case("C1", root=tmp_path)
    checks = photo_check_case("C1", root=tmp_path)

    assert len(checks) == 4
    schema = json.loads((ROOT / "schemas" / "photo_check.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in checks:
        assert not list(validator.iter_errors(rec))

    by_type = {rec["photo_type"]: rec for rec in checks}
    inv = by_type["inverter_label"]
    assert inv["serial"]["value"] == "INV3K-24-0091"
    assert inv["serial"]["ocr_agree"] is True
    assert inv["serial"]["conf"] >= 0.80
    assert len(inv["serial"]["crop_box"]) == 4
    assert (tmp_path / "runs" / "C1" / "crops" / "C1-item-006_inverter.jpg").exists()
    assert inv["blur"] >= 80
    assert inv["issues"] == []

    selfie = by_type["selfie_with_plant"]
    assert selfie["blur"] >= 80
    assert selfie["issues"] == []

    runner = CliRunner()
    res = runner.invoke(cli.app, ["photo-check", "C1"])
    assert res.exit_code == 0, res.output
    assert "4" in res.output


def test_photo_check_synthetic_net_meter_pass(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.photo_check import photo_check_case
    from tools.forge_case import forge_case

    case_yaml = tmp_path / "data" / "cases" / "CMETER" / "case.yaml"
    case_yaml.parent.mkdir(parents=True)
    case_yaml.write_text(
        """case_id: CMETER
synthetic: true
contacts:
  Raju Crew: crew
truth:
  applicant:
    name: "Test User"
    consumer_no: "3001000123"
    meter_no: "HR0099887"
    category: "DS"
    sanctioned_load_kw: 5
    aadhaar_last4: "0417"
    ifsc: "MOCK0001234"
    account_last4: "5521"
  plant:
    capacity_kw: 3.24
    module_count: 6
    module_make_model: "PENTARAY PR-M540-HC"
    almm_ref: "MOCK-0417"
    module_serials: ["PR540-26-000101"]
    inverter_serial: "INV3K-24-0091"
  site:
    district: "Ambala"
    lat: 30.3782
    lon: 76.7767
items:
  - {from: "Raju Crew", at: "2026-11-28 16:50", make: net_meter, geo: true}
""",
        encoding="utf-8",
    )
    forge_case(case_yaml)
    meter_img = case_yaml.parent / "whatsapp" / "IMG-0001.jpg"

    runs_dir = tmp_path / "runs" / "CMETER"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CMETER-item-001",
                    "case_id": "CMETER",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:50:00+05:30",
                    "kind": "image",
                    "path": "IMG-0001.jpg",
                    "doc_type": "net_meter",
                }
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    det_model = sie_client.model_id("detector")
    ocr_model = sie_client.model_id("ocr")
    meter_box = [260.0, 110.0, 940.0, 770.0]

    k_det = sie_client._key(
        "detect", det_model, {"image": sie_client._file_digest(str(meter_img)), "prompts": ["electricity meter"]}
    )
    (fx_dir / f"{k_det}.json").write_text(
        json.dumps(
            {
                "method": "detect",
                "model": det_model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": [{"box": meter_box, "score": 0.94, "label": "electricity meter"}],
            }
        ),
        encoding="utf-8",
    )

    crop_tmp = tmp_path / "crop_meter.jpg"
    _crop_pad_2x(meter_img, meter_box, crop_tmp)
    k_ocr = sie_client._key("ocr", ocr_model, {"image": sie_client._file_digest(str(crop_tmp))})
    (fx_dir / f"{k_ocr}.json").write_text(
        json.dumps(
            {
                "method": "ocr",
                "model": ocr_model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": {"text": "BI-DIRECTIONAL NET METER\nMTR NO: HR0099887", "confidence": 0.93},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CMETER", root=tmp_path)
    assert len(checks) == 1
    meter = checks[0]
    assert meter["photo_type"] == "net_meter"
    assert meter["meter_no"]["value"] == "HR0099887"
    assert meter["meter_no"]["conf"] >= 0.80
    assert (tmp_path / "runs" / "CMETER" / "crops" / "CMETER-item-001_meter.jpg").exists()
    assert meter["issues"] == []


def test_photo_check_negative_disagreement_blur_and_bad_selfie(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.photo_check import SELFIE_LABELS, photo_check_case

    wa = tmp_path / "data" / "cases" / "CNEG10" / "whatsapp"
    wa.mkdir(parents=True)

    # Blurred inverter label where detector misses -> full-image crop, dual OCR disagrees
    src_inv = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0006.jpg"
    blur_inv = wa / "IMG-INV-BLUR.jpg"
    Image.open(src_inv).filter(ImageFilter.GaussianBlur(radius=6.0)).save(blur_inv, format="JPEG", quality=80)

    # Unreadable meter
    meter_bad = wa / "IMG-METER-BAD.jpg"
    Image.open(src_inv).filter(ImageFilter.GaussianBlur(radius=6.0)).save(meter_bad, format="JPEG", quality=80)

    # Selfie photo classified as "person alone"
    src_selfie = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0007.jpg"
    bad_selfie = wa / "IMG-SELFIE-BAD.jpg"
    bad_selfie.write_bytes(src_selfie.read_bytes())

    runs_dir = tmp_path / "runs" / "CNEG10"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CNEG10-item-001",
                    "case_id": "CNEG10",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:42:00+05:30",
                    "kind": "image",
                    "path": "IMG-INV-BLUR.jpg",
                    "doc_type": "inverter_label",
                },
                {
                    "item_id": "CNEG10-item-002",
                    "case_id": "CNEG10",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:43:00+05:30",
                    "kind": "image",
                    "path": "IMG-METER-BAD.jpg",
                    "doc_type": "net_meter",
                },
                {
                    "item_id": "CNEG10-item-003",
                    "case_id": "CNEG10",
                    "role": "customer",
                    "sent_at": "2026-11-28T17:30:00+05:30",
                    "kind": "image",
                    "path": "IMG-SELFIE-BAD.jpg",
                    "doc_type": "selfie_with_plant",
                },
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    det_model = sie_client.model_id("detector")
    ocr_model = sie_client.model_id("ocr")
    fb_model = sie_client.model_id("ocr_fallback")
    cls_model = sie_client.model_id("image_classifier")

    def write_fx(method: str, model: str, payload: dict, resp: object) -> None:
        k = sie_client._key(method, model, payload)
        (fx_dir / f"{k}.json").write_text(
            json.dumps({"method": method, "model": model, "replay_source": "synthetic_offline_fixture_D008", "response": resp}),
            encoding="utf-8",
        )

    # Inverter: empty detect -> full-image [0, 0, w, h] crop; primary/fallback disagree
    with Image.open(blur_inv) as im:
        full_box = [0.0, 0.0, float(im.width), float(im.height)]
    write_fx("detect", det_model, {"image": sie_client._file_digest(str(blur_inv)), "prompts": ["inverter label"]}, [])
    inv_crop = tmp_path / "inv_crop.jpg"
    _crop_pad_2x(blur_inv, full_box, inv_crop)
    inv_dig = sie_client._file_digest(str(inv_crop))
    write_fx("ocr", ocr_model, {"image": inv_dig}, {"text": "S/N: INV3K-24-0091", "confidence": 0.65})
    write_fx("ocr", fb_model, {"image": inv_dig}, {"text": "S/N: INV3K-24-0097", "confidence": 0.72})

    # Meter: empty detect -> full-image crop; both OCRs fail to find meter no
    write_fx("detect", det_model, {"image": sie_client._file_digest(str(meter_bad)), "prompts": ["electricity meter"]}, [])
    mtr_crop = tmp_path / "mtr_crop.jpg"
    _crop_pad_2x(meter_bad, full_box, mtr_crop)
    mtr_dig = sie_client._file_digest(str(mtr_crop))
    write_fx("ocr", ocr_model, {"image": mtr_dig}, {"text": "unreadable glare", "confidence": 0.30})
    write_fx("ocr", fb_model, {"image": mtr_dig}, {"text": "still blurry", "confidence": 0.35})

    # Selfie: classified as "person alone"
    write_fx(
        "classify_image",
        cls_model,
        {"image": sie_client._file_digest(str(bad_selfie)), "labels": SELFIE_LABELS},
        {"person alone": 0.86, "person standing next to solar panels": 0.10, "empty roof": 0.04},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CNEG10", root=tmp_path)
    assert len(checks) == 3

    inv_res, mtr_res, selfie_res = checks
    assert inv_res["serial"]["ocr_agree"] is False
    assert "ocr_disagreement" in inv_res["issues"]
    assert "blurry_photo" in inv_res["issues"]

    assert mtr_res["meter_no"]["value"] == ""
    assert "missing_meter_no" in mtr_res["issues"]
    assert "blurry_photo" in mtr_res["issues"]

    assert "missing_selfie_with_plant" in selfie_res["issues"]
