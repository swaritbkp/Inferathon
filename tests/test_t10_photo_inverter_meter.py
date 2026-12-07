"""Failing-first tests for T10: inverter label, net meter, and selfie-with-plant photo checks."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from PIL import Image, ImageFilter
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _write_fx(fx_dir: Path, method: str, model: str, payload: dict, resp: object) -> None:
    from surya import sie_client

    k = sie_client._key(method, model, payload)
    (fx_dir / f"{k}.json").write_text(
        json.dumps(
            {
                "method": method,
                "model": model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": resp,
            }
        ),
        encoding="utf-8",
    )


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
    _write_fx(
        fx_dir,
        "detect",
        det_model,
        {"image": sie_client._file_digest(str(meter_img)), "prompts": ["electricity meter"]},
        [{"box": meter_box, "score": 0.94, "label": "electricity meter"}],
    )

    crop_tmp = tmp_path / "crop_meter.jpg"
    _crop_pad_2x(meter_img, meter_box, crop_tmp)
    _write_fx(
        fx_dir,
        "ocr",
        ocr_model,
        {"image": sie_client._file_digest(str(crop_tmp))},
        {"text": "BI-DIRECTIONAL NET METER\nMTR NO: HR0099887", "confidence": 0.93},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CMETER", root=tmp_path)
    assert len(checks) == 1
    schema = json.loads((ROOT / "schemas" / "photo_check.schema.json").read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(checks[0])) == []
    meter = checks[0]
    assert meter["photo_type"] == "net_meter"
    assert meter["meter_no"]["value"] == "HR0099887"
    assert meter["meter_no"]["conf"] >= 0.80
    assert meter["meter_no"]["ocr_agree"] is True
    assert len(meter["meter_no"]["crop_box"]) == 4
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

    # Unreadable meter (distinct blur radius so its crop digest differs from blur_inv)
    meter_bad = wa / "IMG-METER-BAD.jpg"
    Image.open(src_inv).filter(ImageFilter.GaussianBlur(radius=7.0)).save(meter_bad, format="JPEG", quality=80)

    # Selfie photo classified as "person alone"
    src_selfie = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0007.jpg"
    bad_selfie = wa / "IMG-SELFIE-BAD.jpg"
    bad_selfie.write_bytes(src_selfie.read_bytes())

    # Blurred selfie photo with valid plant classification
    blur_selfie = wa / "IMG-SELFIE-BLUR.jpg"
    Image.open(src_selfie).filter(ImageFilter.GaussianBlur(radius=6.0)).save(blur_selfie, format="JPEG", quality=80)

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
                {
                    "item_id": "CNEG10-item-004",
                    "case_id": "CNEG10",
                    "role": "customer",
                    "sent_at": "2026-11-28T17:31:00+05:30",
                    "kind": "image",
                    "path": "IMG-SELFIE-BLUR.jpg",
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

    # Inverter: empty detect -> full-image [0, 0, w, h] crop; primary/fallback disagree
    with Image.open(blur_inv) as im:
        full_box = [0.0, 0.0, float(im.width), float(im.height)]
    _write_fx(fx_dir, "detect", det_model, {"image": sie_client._file_digest(str(blur_inv)), "prompts": ["inverter label"]}, [])
    inv_crop = tmp_path / "inv_crop.jpg"
    _crop_pad_2x(blur_inv, full_box, inv_crop)
    inv_dig = sie_client._file_digest(str(inv_crop))
    _write_fx(fx_dir, "ocr", ocr_model, {"image": inv_dig}, {"text": "S/N: INV3K-24-0091", "confidence": 0.65})
    _write_fx(fx_dir, "ocr", fb_model, {"image": inv_dig}, {"text": "S/N: INV3K-24-0097", "confidence": 0.72})

    # Meter: empty detect -> full-image crop; both OCRs fail to find meter no
    _write_fx(fx_dir, "detect", det_model, {"image": sie_client._file_digest(str(meter_bad)), "prompts": ["electricity meter"]}, [])
    mtr_crop = tmp_path / "mtr_crop.jpg"
    _crop_pad_2x(meter_bad, full_box, mtr_crop)
    mtr_dig = sie_client._file_digest(str(mtr_crop))
    _write_fx(fx_dir, "ocr", ocr_model, {"image": mtr_dig}, {"text": "unreadable glare", "confidence": 0.30})
    _write_fx(fx_dir, "ocr", fb_model, {"image": mtr_dig}, {"text": "still blurry", "confidence": 0.35})

    # Selfie 1: classified as "person alone"
    _write_fx(
        fx_dir,
        "classify_image",
        cls_model,
        {"image": sie_client._file_digest(str(bad_selfie)), "labels": SELFIE_LABELS},
        {"person alone": 0.86, "person standing next to solar panels": 0.10, "empty roof": 0.04},
    )
    # Selfie 2: blurred image classified as "person standing next to solar panels"
    _write_fx(
        fx_dir,
        "classify_image",
        cls_model,
        {"image": sie_client._file_digest(str(blur_selfie)), "labels": SELFIE_LABELS},
        {"person standing next to solar panels": 0.91, "person alone": 0.06, "empty roof": 0.03},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CNEG10", root=tmp_path)
    assert len(checks) == 4

    inv_res, mtr_res, selfie_res, blur_selfie_res = checks
    assert inv_res["serial"]["ocr_agree"] is False
    assert "ocr_disagreement" in inv_res["issues"]
    assert "blurry_photo" in inv_res["issues"]

    assert mtr_res["meter_no"]["value"] == ""
    assert mtr_res["meter_no"]["ocr_agree"] is False
    assert len(mtr_res["meter_no"]["crop_box"]) == 4
    assert "missing_meter_no" in mtr_res["issues"]
    assert "blurry_photo" in mtr_res["issues"]

    assert "missing_selfie_with_plant" in selfie_res["issues"]
    assert blur_selfie_res["issues"] == ["blurry_photo"]


def _distinct_sharp_copy(src: Path, dst: Path, trim_px: int) -> None:
    with Image.open(src) as im:
        cropped = im.crop((0, 0, im.width - trim_px, im.height)).convert("RGB")
        cropped.save(dst, format="JPEG", quality=95)


def test_photo_check_selfie_below_min_conf_empty_and_bool_scores(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.photo_check import SELFIE_LABELS, photo_check_case

    wa = tmp_path / "data" / "cases" / "CSELFIE" / "whatsapp"
    wa.mkdir(parents=True)
    src_selfie = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0007.jpg"
    s_low = wa / "IMG-SELFIE-LOW.jpg"
    s_empty = wa / "IMG-SELFIE-EMPTY.jpg"
    s_bool = wa / "IMG-SELFIE-BOOL.jpg"
    _distinct_sharp_copy(src_selfie, s_low, 2)
    _distinct_sharp_copy(src_selfie, s_empty, 4)
    _distinct_sharp_copy(src_selfie, s_bool, 6)

    runs_dir = tmp_path / "runs" / "CSELFIE"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CSELFIE-item-001",
                    "case_id": "CSELFIE",
                    "role": "customer",
                    "sent_at": "2026-11-28T17:30:00+05:30",
                    "kind": "image",
                    "path": "IMG-SELFIE-LOW.jpg",
                    "doc_type": "selfie_with_plant",
                },
                {
                    "item_id": "CSELFIE-item-002",
                    "case_id": "CSELFIE",
                    "role": "customer",
                    "sent_at": "2026-11-28T17:31:00+05:30",
                    "kind": "image",
                    "path": "IMG-SELFIE-EMPTY.jpg",
                    "doc_type": "selfie_with_plant",
                },
                {
                    "item_id": "CSELFIE-item-003",
                    "case_id": "CSELFIE",
                    "role": "customer",
                    "sent_at": "2026-11-28T17:32:00+05:30",
                    "kind": "image",
                    "path": "IMG-SELFIE-BOOL.jpg",
                    "doc_type": "selfie_with_plant",
                },
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    cls_model = sie_client.model_id("image_classifier")
    _write_fx(
        fx_dir,
        "classify_image",
        cls_model,
        {"image": sie_client._file_digest(str(s_low)), "labels": SELFIE_LABELS},
        {"person standing next to solar panels": 0.44, "person alone": 0.36, "empty roof": 0.20},
    )
    _write_fx(
        fx_dir,
        "classify_image",
        cls_model,
        {"image": sie_client._file_digest(str(s_empty)), "labels": SELFIE_LABELS},
        {},
    )
    _write_fx(
        fx_dir,
        "classify_image",
        cls_model,
        {"image": sie_client._file_digest(str(s_bool)), "labels": SELFIE_LABELS},
        {"person standing next to solar panels": True, "person alone": 0.30, "empty roof": "0.99"},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CSELFIE", root=tmp_path)
    assert len(checks) == 3
    schema = json.loads((ROOT / "schemas" / "photo_check.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in checks:
        assert list(validator.iter_errors(rec)) == []
        assert rec["blur"] >= 80
        assert rec["issues"] == ["missing_selfie_with_plant"]


def test_photo_check_meter_disagreement_bool_boxes_and_unlabeled_token_fallback(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import sie_client
    from surya.photo_check import photo_check_case

    wa = tmp_path / "data" / "cases" / "CEDGE10" / "whatsapp"
    wa.mkdir(parents=True)
    src_inv = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0006.jpg"
    m_disagree = wa / "IMG-METER-DISAGREE.jpg"
    m_unlabeled = wa / "IMG-METER-UNLABELED.jpg"
    inv_unlabeled = wa / "IMG-INV-UNLABELED.jpg"
    _distinct_sharp_copy(src_inv, m_disagree, 2)
    _distinct_sharp_copy(src_inv, m_unlabeled, 4)
    _distinct_sharp_copy(src_inv, inv_unlabeled, 6)

    runs_dir = tmp_path / "runs" / "CEDGE10"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CEDGE10-item-001",
                    "case_id": "CEDGE10",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:40:00+05:30",
                    "kind": "image",
                    "path": "IMG-METER-DISAGREE.jpg",
                    "doc_type": "net_meter",
                },
                {
                    "item_id": "CEDGE10-item-002",
                    "case_id": "CEDGE10",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:41:00+05:30",
                    "kind": "image",
                    "path": "IMG-METER-UNLABELED.jpg",
                    "doc_type": "net_meter",
                },
                {
                    "item_id": "CEDGE10-item-003",
                    "case_id": "CEDGE10",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:42:00+05:30",
                    "kind": "image",
                    "path": "IMG-INV-UNLABELED.jpg",
                    "doc_type": "inverter_label",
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

    # Meter 1: detector has bool/str/low-conf decoys plus valid bbox+confidence; dual OCR disagrees
    valid_box = [200.0, 120.0, 880.0, 720.0]
    _write_fx(
        fx_dir,
        "detect",
        det_model,
        {"image": sie_client._file_digest(str(m_disagree)), "prompts": ["electricity meter"]},
        [
            {"box": [10.0, 10.0, 100.0, 100.0], "score": True},
            {"box": [20.0, 20.0, 120.0, 120.0], "confidence": False},
            {"box": [30.0, 30.0, 130.0, 130.0], "score": "0.99"},
            {"box": [40.0, 40.0, 140.0, 140.0], "score": 0.25},
            {"bbox": valid_box, "confidence": 0.88},
        ],
    )
    crop1 = tmp_path / "crop1.jpg"
    _crop_pad_2x(m_disagree, valid_box, crop1)
    dig1 = sie_client._file_digest(str(crop1))
    _write_fx(fx_dir, "ocr", ocr_model, {"image": dig1}, {"text": "MTR NO: HR0099887", "confidence": 0.62})
    _write_fx(fx_dir, "ocr", fb_model, {"image": dig1}, {"text": "MTR NO: HR0099881", "confidence": 0.74})

    # Meter 2: detector returns only bool/str scores -> full-frame fallback; OCR lacks MTR NO label
    with Image.open(m_unlabeled) as im:
        full_box2 = [0.0, 0.0, float(im.width), float(im.height)]
    _write_fx(
        fx_dir,
        "detect",
        det_model,
        {"image": sie_client._file_digest(str(m_unlabeled)), "prompts": ["electricity meter"]},
        [{"box": [10.0, 10.0, 50.0, 50.0], "score": True}, {"box": [10.0, 10.0, 50.0, 50.0], "score": "bad"}],
    )
    crop2 = tmp_path / "crop2.jpg"
    _crop_pad_2x(m_unlabeled, full_box2, crop2)
    _write_fx(
        fx_dir,
        "ocr",
        ocr_model,
        {"image": sie_client._file_digest(str(crop2))},
        {"text": "BI-DIRECTIONAL\nhr0099887\nKWH", "confidence": 0.91},
    )

    # Inverter 3: OCR lacks S/N label -> token fallback extracts uppercase ID
    with Image.open(inv_unlabeled) as im:
        full_box3 = [0.0, 0.0, float(im.width), float(im.height)]
    _write_fx(
        fx_dir,
        "detect",
        det_model,
        {"image": sie_client._file_digest(str(inv_unlabeled)), "prompts": ["inverter label"]},
        [],
    )
    crop3 = tmp_path / "crop3.jpg"
    _crop_pad_2x(inv_unlabeled, full_box3, crop3)
    _write_fx(
        fx_dir,
        "ocr",
        ocr_model,
        {"image": sie_client._file_digest(str(crop3))},
        {"text": "LUMINOUS SOLAR\ninv3k-24-0091\n3KW 240V", "confidence": 0.92},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CEDGE10", root=tmp_path)
    assert len(checks) == 3

    schema = json.loads((ROOT / "schemas" / "photo_check.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in checks:
        assert list(validator.iter_errors(rec)) == []

    m1, m2, inv3 = checks
    assert m1["meter_no"]["value"] == "HR0099881"
    assert m1["meter_no"]["conf"] == pytest.approx(0.74)
    assert m1["meter_no"]["ocr_agree"] is False
    assert len(m1["meter_no"]["crop_box"]) == 4
    assert "ocr_disagreement" in m1["issues"]
    assert "missing_meter_no" not in m1["issues"]

    assert m2["meter_no"]["value"] == "HR0099887"
    assert m2["meter_no"]["conf"] == pytest.approx(0.91)
    assert m2["meter_no"]["ocr_agree"] is True
    assert m2["meter_no"]["crop_box"] == full_box2
    assert m2["issues"] == []

    assert inv3["serial"]["value"] == "INV3K-24-0091"
    assert inv3["serial"]["ocr_agree"] is True
    assert inv3["serial"]["crop_box"] == full_box3
    assert inv3["issues"] == []


def test_photo_check_agree_below_threshold_missing_serial_and_non_bool_ocr_conf(
    tmp_path: Path, monkeypatch
) -> None:
    import re

    from surya import sie_client
    from surya.photo_check import _dual_ocr_token, photo_check_case

    wa = tmp_path / "data" / "cases" / "CAGREE" / "whatsapp"
    wa.mkdir(parents=True)
    src_inv = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0006.jpg"
    inv_fb_win = wa / "IMG-INV-AGREE-FB.jpg"
    inv_pri_win = wa / "IMG-INV-AGREE-PRI.jpg"
    inv_missing = wa / "IMG-INV-MISSING.jpg"
    _distinct_sharp_copy(src_inv, inv_fb_win, 2)
    _distinct_sharp_copy(src_inv, inv_pri_win, 4)
    _distinct_sharp_copy(src_inv, inv_missing, 6)

    runs_dir = tmp_path / "runs" / "CAGREE"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CAGREE-item-001",
                    "case_id": "CAGREE",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:40:00+05:30",
                    "kind": "image",
                    "path": "IMG-INV-AGREE-FB.jpg",
                    "doc_type": "inverter_label",
                },
                {
                    "item_id": "CAGREE-item-002",
                    "case_id": "CAGREE",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:41:00+05:30",
                    "kind": "image",
                    "path": "IMG-INV-AGREE-PRI.jpg",
                    "doc_type": "inverter_label",
                },
                {
                    "item_id": "CAGREE-item-003",
                    "case_id": "CAGREE",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:42:00+05:30",
                    "kind": "image",
                    "path": "IMG-INV-MISSING.jpg",
                    "doc_type": "inverter_label",
                },
                {
                    "item_id": "CAGREE-item-004",
                    "case_id": "CAGREE",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:43:00+05:30",
                    "kind": "text",
                    "text": "inverter serial photo coming",
                    "doc_type": "inverter_label",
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

    # Case 1: primary 0.65 & fallback 0.72 agree below 0.80 (fallback higher conf)
    with Image.open(inv_fb_win) as im:
        box1 = [0.0, 0.0, float(im.width), float(im.height)]
    _write_fx(fx_dir, "detect", det_model, {"image": sie_client._file_digest(str(inv_fb_win)), "prompts": ["inverter label"]}, [])
    c1 = tmp_path / "c1.jpg"
    _crop_pad_2x(inv_fb_win, box1, c1)
    d1 = sie_client._file_digest(str(c1))
    _write_fx(fx_dir, "ocr", ocr_model, {"image": d1}, {"text": "S/N: INV3K-24-0091", "confidence": 0.65})
    _write_fx(fx_dir, "ocr", fb_model, {"image": d1}, {"text": "SERIAL NO: inv3k-24-0091", "confidence": 0.72})

    # Case 2: primary 0.75 & fallback 0.68 agree below 0.80 (primary higher conf)
    with Image.open(inv_pri_win) as im:
        box2 = [0.0, 0.0, float(im.width), float(im.height)]
    _write_fx(fx_dir, "detect", det_model, {"image": sie_client._file_digest(str(inv_pri_win)), "prompts": ["inverter label"]}, [])
    c2 = tmp_path / "c2.jpg"
    _crop_pad_2x(inv_pri_win, box2, c2)
    d2 = sie_client._file_digest(str(c2))
    _write_fx(fx_dir, "ocr", ocr_model, {"image": d2}, {"text": "S/N: INV3K-24-0091", "confidence": 0.75})
    _write_fx(fx_dir, "ocr", fb_model, {"image": d2}, {"text": "S/N: INV3K-24-0091", "confidence": 0.68})

    # Case 3: sharp photo where both OCRs fail to extract a serial token -> missing_serial only
    with Image.open(inv_missing) as im:
        box3 = [0.0, 0.0, float(im.width), float(im.height)]
    _write_fx(fx_dir, "detect", det_model, {"image": sie_client._file_digest(str(inv_missing)), "prompts": ["inverter label"]}, [])
    c3 = tmp_path / "c3.jpg"
    _crop_pad_2x(inv_missing, box3, c3)
    d3 = sie_client._file_digest(str(c3))
    _write_fx(fx_dir, "ocr", ocr_model, {"image": d3}, {"text": "NO SERIAL LABEL", "confidence": 0.85})
    _write_fx(fx_dir, "ocr", fb_model, {"image": d3}, {"text": "BLANK STICKER", "confidence": 0.50})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CAGREE", root=tmp_path)
    assert len(checks) == 3  # text item ignored

    schema = json.loads((ROOT / "schemas" / "photo_check.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in checks:
        assert list(validator.iter_errors(rec)) == []

    r1, r2, r3 = checks
    assert r1["serial"]["value"] == "INV3K-24-0091"
    assert r1["serial"]["conf"] == pytest.approx(0.72)
    assert r1["serial"]["ocr_agree"] is True
    assert r1["issues"] == []

    assert r2["serial"]["value"] == "INV3K-24-0091"
    assert r2["serial"]["conf"] == pytest.approx(0.75)
    assert r2["serial"]["ocr_agree"] is True
    assert r2["issues"] == []

    assert r3["serial"]["value"] == ""
    assert r3["serial"]["ocr_agree"] is False
    assert r3["issues"] == ["missing_serial"]

    # Verify fallback was actually invoked in sie_calls.jsonl
    calls = [
        json.loads(line)
        for line in (runs_dir / "sie_calls.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert sum(1 for c in calls if c["model"] == fb_model) == 3

    # Direct unit test: boolean True OCR confidence must NOT be treated as 1.0 (>= min_conf)
    class _FakeBoolSIE:
        def __init__(self) -> None:
            self.keys: list[str] = []

        def ocr(self, key: str, _path: str) -> dict[str, object]:
            self.keys.append(key)
            if key == "ocr":
                return {"text": "S/N: INV3K-24-0091", "confidence": True}
            return {"text": "S/N: INV3K-24-0091", "confidence": 0.84}

    fake = _FakeBoolSIE()
    val, conf, agree = _dual_ocr_token(c1, re.compile(r"S/N:\s*([A-Z0-9-]+)"), fake, 0.80)  # type: ignore[arg-type]
    assert fake.keys == ["ocr", "ocr_fallback"]
    assert val == "INV3K-24-0091"
    assert conf == pytest.approx(0.84)
    assert agree is True


def test_photo_check_inverted_and_oob_detector_boxes_fallback(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.photo_check import _crop_pad_upscale, photo_check_case

    wa = tmp_path / "data" / "cases" / "CBOX" / "whatsapp"
    wa.mkdir(parents=True)
    src_inv = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0006.jpg"
    inv_bad_boxes = wa / "IMG-INV-BADBOX.jpg"
    _distinct_sharp_copy(src_inv, inv_bad_boxes, 2)

    runs_dir = tmp_path / "runs" / "CBOX"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CBOX-item-001",
                    "case_id": "CBOX",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:40:00+05:30",
                    "kind": "image",
                    "path": "IMG-INV-BADBOX.jpg",
                    "doc_type": "inverter_label",
                }
            ]
        ),
        encoding="utf-8",
    )

    with Image.open(inv_bad_boxes) as im:
        full_box = [0.0, 0.0, float(im.width), float(im.height)]
        # Direct _crop_pad_upscale guard on inverted and completely out-of-bounds boxes
        assert _crop_pad_upscale(im, [800.0, 700.0, 200.0, 100.0], tmp_path / "direct_inv.jpg") == full_box
        assert _crop_pad_upscale(im, [5000.0, 5000.0, 5400.0, 5400.0], tmp_path / "direct_oob.jpg") == full_box

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    det_model = sie_client.model_id("detector")
    ocr_model = sie_client.model_id("ocr")

    _write_fx(
        fx_dir,
        "detect",
        det_model,
        {"image": sie_client._file_digest(str(inv_bad_boxes)), "prompts": ["inverter label"]},
        [
            {"box": [800.0, 700.0, 200.0, 100.0], "score": 0.99},  # inverted x2 < x1, y2 < y1
            {"box": [5000.0, 5000.0, 5400.0, 5400.0], "score": 0.98},  # OOB right/bottom
            {"box": [-400.0, -400.0, -50.0, -50.0], "score": 0.97},  # OOB left/top
            {"box": [True, 10.0, 100.0, 100.0], "score": 0.96},  # bool coord decoy
            {"box": ["10", 10.0, 100.0, 100.0], "score": 0.95},  # non-numeric decoy
        ],
    )
    full_crop = tmp_path / "full_crop.jpg"
    _crop_pad_2x(inv_bad_boxes, full_box, full_crop)
    _write_fx(
        fx_dir,
        "ocr",
        ocr_model,
        {"image": sie_client._file_digest(str(full_crop))},
        {"text": "SERIAL NUMBER: INV3K-24-0091", "confidence": 0.93},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CBOX", root=tmp_path)
    assert len(checks) == 1
    assert checks[0]["serial"]["crop_box"] == full_box
    assert checks[0]["serial"]["value"] == "INV3K-24-0091"
    assert checks[0]["issues"] == []


def test_photo_check_serial_number_label_and_model_rating_fallback(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.photo_check import _SERIAL_LABELED_RE, _extract_token, photo_check_case

    assert _extract_token("MODEL: MOCK-3K-1PH\nSERIAL NUMBER: INV3K-24-0091", _SERIAL_LABELED_RE) == "INV3K-24-0091"
    assert _extract_token("SERIAL #: INV3K-24-0092", _SERIAL_LABELED_RE) == "INV3K-24-0092"
    assert (
        _extract_token("MODEL: MOCK-3K-1PH\nRATING: 3KW-240V\nEXPORT: 123456\nINV3K-24-0093", _SERIAL_LABELED_RE)
        == "INV3K-24-0093"
    )
    assert _extract_token("MODEL: MOCK-3K-1PH\nRATING: 3000VA-24V\nEXPORT: 123456", _SERIAL_LABELED_RE) == ""

    wa = tmp_path / "data" / "cases" / "CTOK" / "whatsapp"
    wa.mkdir(parents=True)
    src_inv = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0006.jpg"
    inv_sn = wa / "IMG-INV-SN.jpg"
    inv_model_only = wa / "IMG-INV-MODEL.jpg"
    _distinct_sharp_copy(src_inv, inv_sn, 2)
    _distinct_sharp_copy(src_inv, inv_model_only, 4)

    runs_dir = tmp_path / "runs" / "CTOK"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CTOK-item-001",
                    "case_id": "CTOK",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:40:00+05:30",
                    "kind": "image",
                    "path": "IMG-INV-SN.jpg",
                    "doc_type": "inverter_label",
                },
                {
                    "item_id": "CTOK-item-002",
                    "case_id": "CTOK",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:41:00+05:30",
                    "kind": "image",
                    "path": "IMG-INV-MODEL.jpg",
                    "doc_type": "inverter_label",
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

    with Image.open(inv_sn) as im:
        box1 = [0.0, 0.0, float(im.width), float(im.height)]
    _write_fx(fx_dir, "detect", det_model, {"image": sie_client._file_digest(str(inv_sn)), "prompts": ["inverter label"]}, [])
    c1 = tmp_path / "ctok1.jpg"
    _crop_pad_2x(inv_sn, box1, c1)
    _write_fx(
        fx_dir,
        "ocr",
        ocr_model,
        {"image": sie_client._file_digest(str(c1))},
        {"text": "MODEL: MOCK-3K-1PH\nSERIAL NUMBER: INV3K-24-0091", "confidence": 0.91},
    )

    with Image.open(inv_model_only) as im:
        box2 = [0.0, 0.0, float(im.width), float(im.height)]
    _write_fx(fx_dir, "detect", det_model, {"image": sie_client._file_digest(str(inv_model_only)), "prompts": ["inverter label"]}, [])
    c2 = tmp_path / "ctok2.jpg"
    _crop_pad_2x(inv_model_only, box2, c2)
    d2 = sie_client._file_digest(str(c2))
    _write_fx(fx_dir, "ocr", ocr_model, {"image": d2}, {"text": "MODEL: MOCK-3K-1PH\nRATING: 3000VA-24V", "confidence": 0.91})
    _write_fx(fx_dir, "ocr", fb_model, {"image": d2}, {"text": "EXPORT: 123456", "confidence": 0.88})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CTOK", root=tmp_path)
    assert len(checks) == 2
    r1, r2 = checks
    assert r1["serial"]["value"] == "INV3K-24-0091"
    assert r1["issues"] == []
    assert r2["serial"]["value"] == ""
    assert r2["issues"] == ["missing_serial"]
