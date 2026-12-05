"""Failing-first tests for T9: site photo checks (array & roof)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import piexif
import pytest
from jsonschema import Draft202012Validator
from PIL import Image, ImageFilter
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_photo_check_c1_array_and_roof_pass(tmp_path: Path, monkeypatch) -> None:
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

    dst_case = tmp_path / "data" / "cases" / "C1" / "case.yaml"
    dst_case.write_text((ROOT / "data" / "cases" / "C1" / "case.yaml").read_text(encoding="utf-8"), encoding="utf-8")

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    ingest_case("C1", root=tmp_path)
    classify_case("C1", root=tmp_path)
    checks = photo_check_case("C1", root=tmp_path)

    out_path = tmp_path / "runs" / "C1" / "photo_checks.json"
    assert out_path.exists()
    assert len(checks) == 2

    schema = json.loads((ROOT / "schemas" / "photo_check.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in checks:
        assert not list(validator.iter_errors(rec))

    by_type = {rec["photo_type"]: rec for rec in checks}
    roof = by_type["roof_photo"]
    assert roof["blur"] >= 80
    assert roof["issues"] == []

    arr = by_type["array_photo"]
    assert arr["module_count"] == 6
    assert len(arr["module_boxes"]) == 6
    assert arr["edge_cut"] is False
    assert arr["blur"] >= 80
    assert arr["geo_overlay"]["present"] is True
    assert arr["geo_overlay"]["lat"] == pytest.approx(30.3782, abs=1e-3)
    assert arr["geo_overlay"]["lon"] == pytest.approx(76.7767, abs=1e-3)
    assert arr["exif"]["lat"] == pytest.approx(30.3782, abs=1e-3)
    assert arr["exif"]["lon"] == pytest.approx(76.7767, abs=1e-3)
    assert arr["issues"] == []

    runner = CliRunner()
    res = runner.invoke(cli.app, ["photo-check", "C1"])
    assert res.exit_code == 0, res.output
    assert "2" in res.output


def test_photo_check_negative_edge_cut_blur_geo_and_mismatch(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.photo_check import photo_check_case

    wa = tmp_path / "data" / "cases" / "CPNEG" / "whatsapp"
    wa.mkdir(parents=True)

    # Create a blurred image with no EXIF and a crisp image with far EXIF
    src_arr = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0005.jpg"
    blur_img = wa / "IMG-BLUR.jpg"
    Image.open(src_arr).filter(ImageFilter.GaussianBlur(radius=4.5)).save(blur_img, format="JPEG", quality=80)

    far_img = wa / "IMG-FAR.jpg"
    Image.open(src_arr).save(far_img, format="JPEG", quality=90)
    # Far GPS (Delhi ~28.6139, 77.2090 vs Ambala 30.3782, 76.7767)
    exif_bytes = piexif.dump(
        {
            "0th": {piexif.ImageIFD.DateTime: b"2026:11:28 16:40:00"},
            "Exif": {piexif.ExifIFD.DateTimeOriginal: b"2026:11:28 16:40:00"},
            "GPS": {
                piexif.GPSIFD.GPSLatitudeRef: b"N",
                piexif.GPSIFD.GPSLatitude: ((28, 1), (36, 1), (5000, 100)),
                piexif.GPSIFD.GPSLongitudeRef: b"E",
                piexif.GPSIFD.GPSLongitude: ((77, 1), (12, 1), (3240, 100)),
            },
            "1st": {},
            "thumbnail": None,
        }
    )
    piexif.insert(exif_bytes, str(far_img))

    runs_dir = tmp_path / "runs" / "CPNEG"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "CPNEG-item-001",
            "case_id": "CPNEG",
            "role": "crew",
            "sent_at": "2026-11-28T16:40:00+05:30",
            "kind": "image",
            "path": "IMG-BLUR.jpg",
            "doc_type": "array_photo",
        },
        {
            "item_id": "CPNEG-item-002",
            "case_id": "CPNEG",
            "role": "crew",
            "sent_at": "2026-11-28T16:41:00+05:30",
            "kind": "image",
            "path": "IMG-FAR.jpg",
            "doc_type": "array_photo",
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    det_model = sie_client.model_id("detector")
    alt_model = sie_client.model_id("detector_alt")
    ocr_model = sie_client.model_id("ocr")

    def write_fx(method: str, model: str, payload: dict, resp: object) -> None:
        k = sie_client._key(method, model, payload)
        (fx_dir / f"{k}.json").write_text(
            json.dumps({"method": method, "model": model, "replay_source": "synthetic_offline_fixture_D008", "response": resp}),
            encoding="utf-8",
        )

    # Item 1 (blurred, 5 boxes with 1 edge-cut, alt gives 6, empty geo OCR)
    blur_boxes = [
        {"box": [2.0, 260.0, 280.0, 430.0], "score": 0.91},
        {"box": [310.0, 260.0, 590.0, 430.0], "score": 0.90},
        {"box": [620.0, 260.0, 900.0, 430.0], "score": 0.89},
        {"box": [310.0, 456.0, 590.0, 626.0], "score": 0.88},
        {"box": [620.0, 456.0, 900.0, 626.0], "score": 0.87},
    ]
    alt_boxes = blur_boxes + [{"box": [920.0, 456.0, 1200.0, 626.0], "score": 0.72}]
    write_fx("detect", det_model, {"image": sie_client._file_digest(str(blur_img)), "prompts": ["solar panel"]}, blur_boxes)
    write_fx("detect", alt_model, {"image": sie_client._file_digest(str(blur_img)), "prompts": ["solar panel"]}, alt_boxes)

    # Pre-compute crop digest for item 1
    with Image.open(blur_img) as im:
        w, h = im.size
        crop1 = tmp_path / "crop1.jpg"
        im.crop((0, int(h * 0.66), w, h)).convert("RGB").save(crop1, format="JPEG", quality=95)
    write_fx("ocr", ocr_model, {"image": sie_client._file_digest(str(crop1))}, {"text": "", "confidence": 0.0})

    # Item 2 (crisp, 6 non-edge boxes, far GPS)
    far_boxes = [
        {"box": [185.0, 260.0, 465.0, 430.0], "score": 0.95},
        {"box": [493.0, 260.0, 773.0, 430.0], "score": 0.95},
        {"box": [801.0, 260.0, 1081.0, 430.0], "score": 0.95},
        {"box": [185.0, 456.0, 465.0, 626.0], "score": 0.94},
        {"box": [493.0, 456.0, 773.0, 626.0], "score": 0.94},
        {"box": [801.0, 456.0, 1081.0, 626.0], "score": 0.94},
    ]
    write_fx("detect", det_model, {"image": sie_client._file_digest(str(far_img)), "prompts": ["solar panel"]}, far_boxes)
    with Image.open(far_img) as im:
        w, h = im.size
        crop2 = tmp_path / "crop2.jpg"
        im.crop((0, int(h * 0.66), w, h)).convert("RGB").save(crop2, format="JPEG", quality=95)
    write_fx(
        "ocr",
        ocr_model,
        {"image": sie_client._file_digest(str(crop2))},
        {"text": "GPS Map Camera\nAmbala, Haryana\nLat 30.3782 deg Long 76.7767 deg\n28/11/2026 16:40 IST", "confidence": 0.9},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CPNEG", declared_count=6, site_latlon=(30.3782, 76.7767), root=tmp_path)
    assert len(checks) == 2

    c1 = checks[0]
    assert c1["edge_cut"] is True
    assert "edge_cut" in c1["issues"]
    assert "blurry_photo" in c1["issues"]
    assert "missing_geo_overlay" in c1["issues"]
    assert "module_count_mismatch" in c1["issues"]
    assert "detector_disagreement" in c1["issues"]

    c2 = checks[1]
    assert "geo_far_from_site" in c2["issues"]

    # Missing classified.json raises FileNotFoundError and CLI exits non-zero
    with pytest.raises(FileNotFoundError):
        photo_check_case("NO_SUCH", root=tmp_path)

    runner = CliRunner()
    res = runner.invoke(cli.app, ["photo-check", "NO_SUCH"])
    assert res.exit_code != 0


def test_photo_check_low_conf_box_filtering_and_geo_overlay_vs_exif_only(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import sie_client
    from surya.photo_check import photo_check_case

    wa = tmp_path / "data" / "cases" / "CGEO" / "whatsapp"
    wa.mkdir(parents=True)

    src_arr = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0005.jpg"
    from PIL import ImageDraw

    def save_variant(dest: Path, tag_color: tuple[int, int, int]) -> None:
        im = Image.open(src_arr).convert("RGB")
        ImageDraw.Draw(im).rectangle([40, im.height - 90, 120, im.height - 40], fill=tag_color)
        im.save(dest, format="JPEG", quality=92)

    # Strip EXIF completely and give each variant distinct bottom-third pixels
    geo_only_img = wa / "IMG-GEO-ONLY.jpg"
    save_variant(geo_only_img, (20, 40, 60))

    geo_far_img = wa / "IMG-GEO-FAR.jpg"
    save_variant(geo_far_img, (80, 40, 20))

    exif_only_img = wa / "IMG-EXIF-ONLY.jpg"
    save_variant(exif_only_img, (20, 90, 30))
    exif_bytes = piexif.dump(
        {
            "0th": {piexif.ImageIFD.DateTime: b"2026:11:28 16:40:00"},
            "Exif": {piexif.ExifIFD.DateTimeOriginal: b"2026:11:28 16:40:00"},
            "GPS": {
                piexif.GPSIFD.GPSLatitudeRef: b"N",
                piexif.GPSIFD.GPSLatitude: ((30, 1), (22, 1), (4152, 100)),
                piexif.GPSIFD.GPSLongitudeRef: b"E",
                piexif.GPSIFD.GPSLongitude: ((76, 1), (46, 1), (3612, 100)),
            },
            "1st": {},
            "thumbnail": None,
        }
    )
    piexif.insert(exif_bytes, str(exif_only_img))

    roof_blur_img = wa / "IMG-ROOF-BLUR.jpg"
    Image.open(src_arr).convert("RGB").filter(ImageFilter.GaussianBlur(radius=5.0)).save(
        roof_blur_img, format="JPEG", quality=85
    )

    classified = [
        {
            "item_id": "CGEO-item-001",
            "case_id": "CGEO",
            "role": "crew",
            "sent_at": "2026-11-28T16:40:00+05:30",
            "kind": "image",
            "path": "IMG-GEO-ONLY.jpg",
            "doc_type": "array_photo",
        },
        {
            "item_id": "CGEO-item-002",
            "case_id": "CGEO",
            "role": "crew",
            "sent_at": "2026-11-28T16:41:00+05:30",
            "kind": "image",
            "path": "IMG-GEO-FAR.jpg",
            "doc_type": "array_photo",
        },
        {
            "item_id": "CGEO-item-003",
            "case_id": "CGEO",
            "role": "crew",
            "sent_at": "2026-11-28T16:42:00+05:30",
            "kind": "image",
            "path": "IMG-EXIF-ONLY.jpg",
            "doc_type": "array_photo",
        },
        {
            "item_id": "CGEO-item-004",
            "case_id": "CGEO",
            "role": "customer",
            "sent_at": "2026-11-28T16:43:00+05:30",
            "kind": "image",
            "path": "IMG-ROOF-BLUR.jpg",
            "doc_type": "roof_photo",
        },
        {
            "item_id": "CGEO-item-005",
            "case_id": "CGEO",
            "role": "customer",
            "sent_at": "2026-11-28T16:44:00+05:30",
            "kind": "image",
            "path": "UNUSED.jpg",
            "doc_type": "bill",
        },
    ]
    runs_dir = tmp_path / "runs" / "CGEO"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    det_model = sie_client.model_id("detector")
    ocr_model = sie_client.model_id("ocr")

    def write_fx(method: str, model: str, payload: dict, resp: object) -> None:
        k = sie_client._key(method, model, payload)
        (fx_dir / f"{k}.json").write_text(
            json.dumps({"method": method, "model": model, "response": resp}),
            encoding="utf-8",
        )

    valid_6_boxes = [
        {"box": [185.0, 260.0, 465.0, 430.0], "score": 0.92},
        {"box": [493.0, 260.0, 773.0, 430.0], "score": 0.91},
        {"box": [801.0, 260.0, 1081.0, 430.0], "score": 0.90},
        {"box": [185.0, 456.0, 465.0, 626.0], "score": 0.89},
        {"box": [493.0, 456.0, 773.0, 626.0], "score": 0.88},
        {"box": [801.0, 456.0, 1081.0, 626.0], "score": 0.87},
    ]
    noisy_boxes = valid_6_boxes + [
        {"box": [1.0, 1.0, 50.0, 50.0], "score": 0.18},
        {"box": [10.0, 10.0, 60.0, 60.0], "score": 0.34},
    ]

    for img_path, boxes, ocr_text in (
        (
            geo_only_img,
            noisy_boxes,
            "GPS Map Camera\nAmbala, Haryana\nLat 30.3782 deg Long 76.7767 deg\n28/11/2026 16:40 IST",
        ),
        (
            geo_far_img,
            valid_6_boxes,
            "GPS Map Camera\nNew Delhi\nLat 28.6139 deg Long 77.2090 deg\n28/11/2026 16:41 IST",
        ),
        (exif_only_img, valid_6_boxes, ""),
    ):
        write_fx(
            "detect",
            det_model,
            {"image": sie_client._file_digest(str(img_path)), "prompts": ["solar panel"]},
            boxes,
        )
        with Image.open(img_path) as im:
            w, h = im.size
            crop = tmp_path / f"{img_path.stem}_crop.jpg"
            im.crop((0, int(h * 0.66), w, h)).convert("RGB").save(crop, format="JPEG", quality=95)
        write_fx("ocr", ocr_model, {"image": sie_client._file_digest(str(crop))}, {"text": ocr_text, "confidence": 0.9})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    checks = photo_check_case("CGEO", declared_count=6, site_latlon=(30.3782, 76.7767), root=tmp_path)
    assert len(checks) == 4  # bill item ignored

    schema = json.loads((ROOT / "schemas" / "photo_check.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in checks:
        assert list(validator.iter_errors(rec)) == []

    # Item 1: low-conf boxes (< 0.35) filtered out; geo_overlay-only without EXIF passes
    c_geo_only = checks[0]
    assert c_geo_only["module_count"] == 6
    assert c_geo_only["edge_cut"] is False
    assert c_geo_only["exif"] == {}
    assert c_geo_only["geo_overlay"]["present"] is True
    assert c_geo_only["geo_overlay"]["timestamp"] == "28/11/2026 16:40 IST"
    assert c_geo_only["issues"] == []

    # Item 2: geo_overlay-only far from site triggers geo_far_from_site
    c_geo_far = checks[1]
    assert "missing_geo_overlay" not in c_geo_far["issues"]
    assert "geo_far_from_site" in c_geo_far["issues"]

    # Item 3: EXIF-only without geo_overlay still passes geo presence & site check
    c_exif_only = checks[2]
    assert c_exif_only["geo_overlay"]["present"] is False
    assert "lat" in c_exif_only["exif"] and "lon" in c_exif_only["exif"]
    assert c_exif_only["issues"] == []

    # Item 4: blurry roof_photo
    c_roof = checks[3]
    assert c_roof["photo_type"] == "roof_photo"
    assert "blurry_photo" in c_roof["issues"]


def test_photo_check_negative_traversal_replay_missing_and_bad_latlon_cli(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import cli, sie_client
    from surya.photo_check import photo_check_case

    wa = tmp_path / "data" / "cases" / "CERR" / "whatsapp"
    wa.mkdir(parents=True)
    img = wa / "IMG-ARR.jpg"
    Image.open(ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0005.jpg").convert("RGB").save(
        img, format="JPEG", quality=85
    )

    runs_dir = tmp_path / "runs" / "CERR"
    runs_dir.mkdir(parents=True)

    empty_fx = tmp_path / "empty_fx"
    empty_fx.mkdir()
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", empty_fx)

    runner = CliRunner()

    # Path traversal and absolute path rejected -> ValueError and CLI exit 1
    for bad_path in ("../outside.jpg", "/abs/photo.jpg"):
        (runs_dir / "classified.json").write_text(
            json.dumps(
                [
                    {
                        "item_id": "CERR-item-001",
                        "case_id": "CERR",
                        "role": "crew",
                        "sent_at": "2026-11-28T16:40:00+05:30",
                        "kind": "image",
                        "path": bad_path,
                        "doc_type": "array_photo",
                    }
                ]
            ),
            encoding="utf-8",
        )
        with pytest.raises(ValueError):
            photo_check_case("CERR", root=tmp_path)
        res_bad = runner.invoke(cli.app, ["photo-check", "CERR"])
        assert res_bad.exit_code == 1
        assert "Error:" in res_bad.output

    # Missing photo file -> FileNotFoundError and CLI exit 1
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CERR-item-001",
                    "case_id": "CERR",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:40:00+05:30",
                    "kind": "image",
                    "path": "IMG-GONE.jpg",
                    "doc_type": "roof_photo",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(FileNotFoundError):
        photo_check_case("CERR", root=tmp_path)
    res_miss = runner.invoke(cli.app, ["photo-check", "CERR"])
    assert res_miss.exit_code == 1
    assert "Error:" in res_miss.output

    # SIEReplayMissing bubbles cleanly to CLI exit 1
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CERR-item-001",
                    "case_id": "CERR",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:40:00+05:30",
                    "kind": "image",
                    "path": "IMG-ARR.jpg",
                    "doc_type": "array_photo",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(sie_client.SIEReplayMissing):
        photo_check_case("CERR", root=tmp_path)
    res_replay = runner.invoke(cli.app, ["photo-check", "CERR"])
    assert res_replay.exit_code == 1
    assert "Error:" in res_replay.output

    # Invalid --site-latlon CLI arguments exit 1 cleanly
    for bad_ll in ("30.3782", "abc,76.77"):
        res_ll = runner.invoke(cli.app, ["photo-check", "CERR", "--site-latlon", bad_ll])
        assert res_ll.exit_code == 1
        assert "Error:" in res_ll.output


def test_photo_check_zero_panels_overlay_mismatch_and_corrupt_image_cli_exit_1(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import cli, sie_client
    from surya.photo_check import photo_check_case

    wa = tmp_path / "data" / "cases" / "C9REG" / "whatsapp"
    wa.mkdir(parents=True)
    src_arr = ROOT / "data" / "cases" / "C1" / "whatsapp" / "IMG-0005.jpg"

    # Photo with valid Ambala EXIF GPS but far Delhi geo_overlay and 0 detected panels
    arr_img = wa / "IMG-MISMATCH.jpg"
    arr_img.write_bytes(src_arr.read_bytes())

    runs_dir = tmp_path / "runs" / "C9REG"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "C9REG-item-001",
                    "case_id": "C9REG",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:40:00+05:30",
                    "kind": "image",
                    "path": "IMG-MISMATCH.jpg",
                    "doc_type": "array_photo",
                }
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    det_model = sie_client.model_id("detector")
    alt_model = sie_client.model_id("detector_alt")
    ocr_model = sie_client.model_id("ocr")

    def write_fx(method: str, model: str, payload: dict, resp: object) -> None:
        k = sie_client._key(method, model, payload)
        (fx_dir / f"{k}.json").write_text(
            json.dumps({"method": method, "model": model, "response": resp}),
            encoding="utf-8",
        )

    # Zero panels from both detector and detector_alt (including score: None edge case)
    write_fx("detect", det_model, {"image": sie_client._file_digest(str(arr_img)), "prompts": ["solar panel"]}, [])
    write_fx("detect", alt_model, {"image": sie_client._file_digest(str(arr_img)), "prompts": ["solar panel"]}, [])
    with Image.open(arr_img) as im:
        w, h = im.size
        crop = tmp_path / "crop.jpg"
        im.crop((0, int(h * 0.66), w, h)).convert("RGB").save(crop, format="JPEG", quality=95)
    write_fx(
        "ocr",
        ocr_model,
        {"image": sie_client._file_digest(str(crop))},
        {"text": "GPS Map Camera\nNew Delhi\nLat 28.6139 deg Long 77.2090 deg", "confidence": 0.9},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    # declared_count=None -> zero panels still flags no_panels_detected; overlay far from Ambala site
    checks = photo_check_case("C9REG", declared_count=None, site_latlon=(30.3782, 76.7767), root=tmp_path)
    assert len(checks) == 1
    issues = checks[0]["issues"]
    assert "no_panels_detected" in issues
    assert "geo_far_from_site" in issues
    assert "geo_mismatch" in issues

    # Corrupt image file -> OSError caught by CLI and exits 1 cleanly
    corrupt_img = wa / "IMG-CORRUPT.jpg"
    corrupt_img.write_bytes(b"not-a-valid-jpeg")
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "C9REG-item-002",
                    "case_id": "C9REG",
                    "role": "customer",
                    "sent_at": "2026-11-28T16:40:00+05:30",
                    "kind": "image",
                    "path": "IMG-CORRUPT.jpg",
                    "doc_type": "roof_photo",
                }
            ]
        ),
        encoding="utf-8",
    )
    runner = CliRunner()
    res_corrupt = runner.invoke(cli.app, ["photo-check", "C9REG"])
    assert res_corrupt.exit_code == 1
    assert "Error:" in res_corrupt.output

    # Missing item_id in classified.json -> ValueError caught by CLI and exits 1 cleanly
    (runs_dir / "classified.json").write_text(
        json.dumps([{"kind": "image", "doc_type": "roof_photo", "path": "IMG-MISMATCH.jpg"}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="item_id"):
        photo_check_case("C9REG", root=tmp_path)
    res_bad_item = runner.invoke(cli.app, ["photo-check", "C9REG"])
    assert res_bad_item.exit_code == 1
    assert "Error:" in res_bad_item.output
