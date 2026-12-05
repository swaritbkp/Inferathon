"""Failing-first tests for T4: document OCR with fallback and English-only anchor checks."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]


def test_ocr_c1_documents_writes_readings_json(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case
    from surya.ingest import ingest_case
    from surya.ocr import ocr_case

    src_wa = ROOT / "data" / "cases" / "C1" / "whatsapp"
    dst_wa = tmp_path / "data" / "cases" / "C1" / "whatsapp"
    dst_wa.mkdir(parents=True)
    for f in src_wa.iterdir():
        if f.is_file():
            (dst_wa / f.name).write_bytes(f.read_bytes())

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    ingest_case("C1", root=tmp_path)
    classify_case("C1", root=tmp_path)
    readings = ocr_case("C1", root=tmp_path)

    out_path = tmp_path / "runs" / "C1" / "readings.json"
    assert out_path.exists()
    assert len(readings) == 4
    assert [r["doc_type"] for r in readings] == [
        "bill",
        "aadhaar",
        "bank_passbook",
        "dcr_undertaking",
    ]
    for rec in readings:
        assert rec["model"] == "glm-ocr"
        assert rec["fallback_used"] is False
        assert rec["ocr_language"] == "en"
        assert rec["needs_rerun"] is False
        assert rec["confidence"] >= 0.75
        assert rec["text"].strip()
        assert rec["markdown"].strip()

    assert "3001000123" in readings[0]["text"]
    assert "0417" in readings[1]["text"]
    assert "MOCK0001234" in readings[2]["text"]
    assert "PR540-26-000101" in readings[3]["text"]

    runner = CliRunner()
    res = runner.invoke(cli.app, ["ocr", "C1"])
    assert res.exit_code == 0, res.output
    assert "4" in res.output


def test_ocr_triggers_fallback_on_low_conf_or_missing_anchors(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.ocr import ocr_case

    wa = tmp_path / "data" / "cases" / "CFALL" / "whatsapp"
    wa.mkdir(parents=True)
    bill_img = wa / "IMG-BILL.jpg"
    aadhaar_img = wa / "IMG-AADHAAR.jpg"
    bill_img.write_bytes(b"synthetic-bill-low-conf")
    aadhaar_img.write_bytes(b"synthetic-aadhaar-missing-anchor")

    classified = [
        {
            "item_id": "CFALL-item-001",
            "case_id": "CFALL",
            "sender": "Asha",
            "role": "customer",
            "sent_at": "2026-11-20T10:00:00+05:30",
            "kind": "image",
            "path": "IMG-BILL.jpg",
            "doc_type": "bill",
            "doc_type_conf": 0.9,
        },
        {
            "item_id": "CFALL-item-002",
            "case_id": "CFALL",
            "sender": "Asha",
            "role": "customer",
            "sent_at": "2026-11-20T10:01:00+05:30",
            "kind": "image",
            "path": "IMG-AADHAAR.jpg",
            "doc_type": "aadhaar",
            "doc_type_conf": 0.9,
        },
    ]
    runs_dir = tmp_path / "runs" / "CFALL"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    primary_model = sie_client.model_id("ocr")
    fallback_model = sie_client.model_id("ocr_fallback")

    def write_ocr_fx(img_path: Path, model: str, resp: object) -> None:
        key = sie_client._key("ocr", model, {"image": sie_client._file_digest(str(img_path))})
        (fx_dir / f"{key}.json").write_text(
            json.dumps(
                {
                    "method": "ocr",
                    "model": model,
                    "replay_source": "synthetic_offline_fixture_D008",
                    "response": resp,
                }
            ),
            encoding="utf-8",
        )

    # Bill: primary low confidence -> fallback succeeds
    write_ocr_fx(
        bill_img,
        primary_model,
        {"text": "Consumer No: 3001", "markdown": "Consumer No: 3001", "confidence": 0.42},
    )
    write_ocr_fx(
        bill_img,
        fallback_model,
        {
            "text": "Consumer No: 3001000999\nMeter No: HR0011223",
            "markdown": "Consumer No: 3001000999\nMeter No: HR0011223",
            "confidence": 0.89,
        },
    )

    # Aadhaar: primary missing anchors despite high raw score -> fallback provides anchor + text
    write_ocr_fx(
        aadhaar_img,
        primary_model,
        {"text": "Random blurry stamp only", "markdown": "Random blurry stamp only", "conf": 0.82},
    )
    write_ocr_fx(
        aadhaar_img,
        fallback_model,
        "Name: Asha Devi\nDOB: 01/01/1985\nID No: 0100 0000 1122",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    readings = ocr_case("CFALL", root=tmp_path)
    assert len(readings) == 2

    assert readings[0]["fallback_used"] is True
    assert readings[0]["model"] == fallback_model
    assert readings[0]["confidence"] == pytest.approx(0.89)
    assert readings[0]["needs_rerun"] is False
    assert "3001000999" in readings[0]["text"]

    assert readings[1]["fallback_used"] is True
    assert readings[1]["model"] == fallback_model
    assert readings[1]["confidence"] == pytest.approx(0.9)
    assert readings[1]["needs_rerun"] is False
    assert "Asha Devi" in readings[1]["text"]


def test_ocr_unreadable_both_models_and_missing_classified(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.ocr import ocr_case

    wa = tmp_path / "data" / "cases" / "CBLANK" / "whatsapp"
    wa.mkdir(parents=True)
    blank_img = wa / "IMG-BLANK.jpg"
    blank_img.write_bytes(b"blank-unreadable-scan")

    runs_dir = tmp_path / "runs" / "CBLANK"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "CBLANK-item-001",
            "case_id": "CBLANK",
            "sender": "Asha",
            "role": "customer",
            "sent_at": "2026-11-20T10:00:00+05:30",
            "kind": "image",
            "path": "IMG-BLANK.jpg",
            "doc_type": "bank_passbook",
            "doc_type_conf": 0.8,
        }
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    for model_key, resp in (("ocr", ""), ("ocr_fallback", {"text": "", "confidence": 0.0})):
        m = sie_client.model_id(model_key)
        k = sie_client._key("ocr", m, {"image": sie_client._file_digest(str(blank_img))})
        (fx_dir / f"{k}.json").write_text(
            json.dumps(
                {
                    "method": "ocr",
                    "model": m,
                    "replay_source": "synthetic_offline_fixture_D008",
                    "response": resp,
                }
            ),
            encoding="utf-8",
        )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    readings = ocr_case("CBLANK", root=tmp_path)
    assert len(readings) == 1
    assert readings[0]["fallback_used"] is True
    assert readings[0]["confidence"] == pytest.approx(0.0)
    assert readings[0]["text"] == ""
    assert readings[0]["needs_rerun"] is True

    # Missing classified.json raises FileNotFoundError and CLI exits non-zero
    with pytest.raises(FileNotFoundError):
        ocr_case("MISSING_CASE", root=tmp_path)

    runner = CliRunner()
    res = runner.invoke(cli.app, ["ocr", "MISSING_CASE"])
    assert res.exit_code != 0

    # Path traversal in classified.json raises ValueError
    (runs_dir / "classified.json").write_text(
        json.dumps([{**classified[0], "path": "../escape.jpg"}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        ocr_case("CBLANK", root=tmp_path)


def test_ocr_cancelled_cheque_empty_primary_fake_conf_and_non_doc_ignored(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import sie_client
    from surya.ocr import ocr_case

    wa = tmp_path / "data" / "cases" / "CEDGE" / "whatsapp"
    wa.mkdir(parents=True)
    cheque_img = wa / "IMG-CHEQUE.jpg"
    empty_bill_img = wa / "IMG-FAKECONF.jpg"
    cheque_img.write_bytes(b"synthetic-cheque-bytes")
    empty_bill_img.write_bytes(b"synthetic-empty-primary-bytes")

    classified = [
        # Non-document items that must all be ignored without SIE calls
        {
            "item_id": "CEDGE-item-001",
            "case_id": "CEDGE",
            "role": "customer",
            "sent_at": "2026-11-20T09:00:00+05:30",
            "kind": "image",
            "path": "IMG-ROOF-UNUSED.jpg",
            "doc_type": "roof_photo",
        },
        {
            "item_id": "CEDGE-item-002",
            "case_id": "CEDGE",
            "role": "crew",
            "sent_at": "2026-11-20T09:01:00+05:30",
            "kind": "audio",
            "path": "PTT-1.opus",
            "doc_type": "voice_note",
        },
        {
            "item_id": "CEDGE-item-003",
            "case_id": "CEDGE",
            "role": "customer",
            "sent_at": "2026-11-20T09:02:00+05:30",
            "kind": "text",
            "text": "Sent docs",
            "doc_type": "text",
        },
        {
            "item_id": "CEDGE-item-004",
            "case_id": "CEDGE",
            "role": "customer",
            "sent_at": "2026-11-20T09:03:00+05:30",
            "kind": "pdf",
            "path": "bill.pdf",
            "doc_type": "bill",
        },
        # Document items that MUST be OCR'd
        {
            "item_id": "CEDGE-item-005",
            "case_id": "CEDGE",
            "role": "customer",
            "sent_at": "2026-11-20T09:04:00+05:30",
            "kind": "image",
            "path": "IMG-CHEQUE.jpg",
            "doc_type": "cancelled_cheque",
        },
        {
            "item_id": "CEDGE-item-006",
            "case_id": "CEDGE",
            "role": "customer",
            "sent_at": "2026-11-20T09:05:00+05:30",
            "kind": "image",
            "path": "IMG-FAKECONF.jpg",
            "doc_type": "bill",
        },
    ]
    runs_dir = tmp_path / "runs" / "CEDGE"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    primary_model = sie_client.model_id("ocr")
    fallback_model = sie_client.model_id("ocr_fallback")

    def write_fx(img_path: Path, model: str, resp: object) -> None:
        k = sie_client._key("ocr", model, {"image": sie_client._file_digest(str(img_path))})
        (fx_dir / f"{k}.json").write_text(
            json.dumps({"method": "ocr", "model": model, "response": resp}),
            encoding="utf-8",
        )

    write_fx(
        cheque_img,
        primary_model,
        {
            "text": "CANCELLED\nAccount No: XXXX XXXX 5521\nIFSC: MOCK0001234",
            "markdown": "CANCELLED\nAccount No: XXXX XXXX 5521\nIFSC: MOCK0001234",
            "confidence": 0.91,
        },
    )
    # Primary returns whitespace-only text with high fake confidence 0.99; fallback returns valid text at 0.80
    write_fx(empty_bill_img, primary_model, {"text": "   ", "markdown": "   ", "confidence": 0.99})
    write_fx(
        empty_bill_img,
        fallback_model,
        {"text": "Consumer No: 3001000888\nMeter No: HR0088", "confidence": 0.80},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    readings = ocr_case("CEDGE", root=tmp_path)
    assert len(readings) == 2

    assert readings[0]["item_id"] == "CEDGE-item-005"
    assert readings[0]["doc_type"] == "cancelled_cheque"
    assert readings[0]["model"] == primary_model
    assert readings[0]["fallback_used"] is False
    assert readings[0]["needs_rerun"] is False
    assert "MOCK0001234" in readings[0]["text"]

    assert readings[1]["item_id"] == "CEDGE-item-006"
    assert readings[1]["fallback_used"] is True
    assert readings[1]["model"] == fallback_model
    assert readings[1]["confidence"] == pytest.approx(0.80)
    assert readings[1]["needs_rerun"] is False
    assert "3001000888" in readings[1]["text"]


def test_ocr_replay_missing_and_missing_doc_image_cli_exit_1(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.ocr import ocr_case

    wa = tmp_path / "data" / "cases" / "CERR" / "whatsapp"
    wa.mkdir(parents=True)
    doc_img = wa / "IMG-BILL.jpg"
    doc_img.write_bytes(b"unrecorded-bill")

    runs_dir = tmp_path / "runs" / "CERR"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CERR-item-001",
                    "case_id": "CERR",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:00:00+05:30",
                    "kind": "image",
                    "path": "IMG-BILL.jpg",
                    "doc_type": "bill",
                }
            ]
        ),
        encoding="utf-8",
    )

    empty_fx = tmp_path / "empty_fx"
    empty_fx.mkdir()
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", empty_fx)

    with pytest.raises(sie_client.SIEReplayMissing):
        ocr_case("CERR", root=tmp_path)

    runner = CliRunner()
    res_replay = runner.invoke(cli.app, ["ocr", "CERR"])
    assert res_replay.exit_code == 1
    assert "Error:" in res_replay.output

    # Missing referenced document image on disk -> FileNotFoundError & CLI exit 1
    doc_img.unlink()
    with pytest.raises(FileNotFoundError, match="Missing document image"):
        ocr_case("CERR", root=tmp_path)

    res_missing = runner.invoke(cli.app, ["ocr", "CERR"])
    assert res_missing.exit_code == 1
    assert "Error:" in res_missing.output


def test_ocr_unanchored_needs_rerun_markdown_fallback_and_malformed_classified(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import cli, sie_client
    from surya.ocr import ocr_case

    wa = tmp_path / "data" / "cases" / "CREG" / "whatsapp"
    wa.mkdir(parents=True)
    garbage_img = wa / "IMG-GARBAGE.jpg"
    md_img = wa / "IMG-MDONLY.jpg"
    garbage_img.write_bytes(b"unanchored-high-conf-garbage")
    md_img.write_bytes(b"markdown-only-bill")

    runs_dir = tmp_path / "runs" / "CREG"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CREG-item-001",
                    "case_id": "CREG",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:00:00+05:30",
                    "kind": "image",
                    "path": "IMG-GARBAGE.jpg",
                    "doc_type": "bill",
                },
                {
                    "item_id": "CREG-item-002",
                    "case_id": "CREG",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:01:00+05:30",
                    "kind": "image",
                    "path": "IMG-MDONLY.jpg",
                    "doc_type": "bill",
                },
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    primary_model = sie_client.model_id("ocr")
    fallback_model = sie_client.model_id("ocr_fallback")

    def write_fx(img_path: Path, model: str, resp: object) -> None:
        k = sie_client._key("ocr", model, {"image": sie_client._file_digest(str(img_path))})
        (fx_dir / f"{k}.json").write_text(
            json.dumps({"method": "ocr", "model": model, "response": resp}),
            encoding="utf-8",
        )

    # Both primary and fallback return high-confidence text lacking bill anchors -> needs_rerun=True
    write_fx(garbage_img, primary_model, {"text": "Lorem ipsum watermark", "confidence": 0.95})
    write_fx(garbage_img, fallback_model, {"text": "Random receipt footer", "confidence": 0.96})

    # Primary returns empty "text" with "markdown" populated and explicit confidence=None, conf=0.87
    write_fx(
        md_img,
        primary_model,
        {"text": "", "markdown": "Consumer No: 3001000777\nMeter No: HR0077", "confidence": None, "conf": 0.87},
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    readings = ocr_case("CREG", root=tmp_path)
    assert len(readings) == 2

    assert readings[0]["fallback_used"] is True
    assert readings[0]["needs_rerun"] is True

    assert readings[1]["fallback_used"] is False
    assert readings[1]["needs_rerun"] is False
    assert readings[1]["confidence"] == pytest.approx(0.87)
    assert "3001000777" in readings[1]["text"]

    # Non-list classified.json raises TypeError and CLI exits cleanly with 1
    (runs_dir / "classified.json").write_text("{}", encoding="utf-8")
    with pytest.raises(TypeError):
        ocr_case("CREG", root=tmp_path)
    res = CliRunner().invoke(cli.app, ["ocr", "CREG"])
    assert res.exit_code == 1
    assert "Error:" in res.output
