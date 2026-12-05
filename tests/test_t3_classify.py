"""Failing-first tests for T3: item classification (image + text + audio)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]


def test_classify_c1_writes_valid_classified_json(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case
    from surya.ingest import ingest_case

    # Copy forged C1 whatsapp export into tmp_path so test output stays isolated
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
    classified = classify_case("C1", root=tmp_path)

    out_path = tmp_path / "runs" / "C1" / "classified.json"
    assert out_path.exists()
    assert len(classified) == 9

    expected_doc_types = [
        "bill",
        "aadhaar",
        "bank_passbook",
        "roof_photo",
        "array_photo",
        "inverter_label",
        "voice_note",
        "selfie_with_plant",
        "dcr_undertaking",
    ]
    assert [item["doc_type"] for item in classified] == expected_doc_types
    for item in classified:
        assert 0.0 <= item["doc_type_conf"] <= 1.0

    schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for item in classified:
        assert not list(validator.iter_errors(item))

    # Also verify CLI command `surya classify C1` works cleanly
    runner = CliRunner()
    res = runner.invoke(cli.app, ["classify", "C1"])
    assert res.exit_code == 0, res.output
    assert "classified" in res.output.lower()


def test_classify_screenshot_and_text_intent(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.classify import IMAGE_LABELS, TEXT_INTENT_LABELS, classify_case
    from surya.ingest import ingest_case

    wa = tmp_path / "data" / "cases" / "C2T" / "whatsapp"
    wa.mkdir(parents=True)
    screen_img = wa / "IMG-SCREEN.jpg"
    screen_img.write_bytes(b"synthetic-screen-photo-bytes")
    (wa / "contacts.yaml").write_text("contacts:\n  Asha: customer\n", encoding="utf-8")
    (wa / "_chat.txt").write_text(
        "20/11/26, 10:00 - Asha: <attached: IMG-SCREEN.jpg>\n"
        "20/11/26, 10:02 - Asha: I have sent the electricity bill, please check\n",
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()

    img_model = sie_client.model_id("image_classifier")
    img_payload = {"image": sie_client._file_digest(str(screen_img)), "labels": IMAGE_LABELS}
    img_key = sie_client._key("classify_image", img_model, img_payload)
    (fx_dir / f"{img_key}.json").write_text(
        json.dumps(
            {
                "method": "classify_image",
                "model": img_model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": {"photo of a screen": 0.91, "electricity bill": 0.05},
            }
        ),
        encoding="utf-8",
    )

    txt_model = sie_client.model_id("text_classifier")
    txt_msg = "I have sent the electricity bill, please check"
    txt_payload = {"text": txt_msg, "labels": TEXT_INTENT_LABELS}
    txt_key = sie_client._key("classify_text", txt_model, txt_payload)
    (fx_dir / f"{txt_key}.json").write_text(
        json.dumps(
            {
                "method": "classify_text",
                "model": txt_model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": {"document_sent": 0.88, "question": 0.07, "status_update": 0.05},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    ingest_case("C2T", root=tmp_path)
    classified = classify_case("C2T", root=tmp_path)

    assert len(classified) == 2
    assert classified[0]["doc_type"] == "screenshot"
    assert classified[0]["doc_type_conf"] == pytest.approx(0.91)
    assert classified[1]["doc_type"] == "text"
    assert classified[1]["intent"] == "document_sent"
    assert classified[1]["intent_conf"] == pytest.approx(0.88)


def test_classify_irrelevant_photo_maps_to_other(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.classify import IMAGE_LABELS, classify_case
    from surya.ingest import ingest_case

    wa = tmp_path / "data" / "cases" / "CNEG" / "whatsapp"
    wa.mkdir(parents=True)
    cat_img = wa / "IMG-RANDOM.jpg"
    cat_img.write_bytes(b"irrelevant-photo-bytes")
    (wa / "contacts.yaml").write_text("contacts:\n  Asha: customer\n", encoding="utf-8")
    (wa / "_chat.txt").write_text("20/11/26, 10:00 - Asha: <attached: IMG-RANDOM.jpg>\n", encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    img_model = sie_client.model_id("image_classifier")
    img_payload = {"image": sie_client._file_digest(str(cat_img)), "labels": IMAGE_LABELS}
    img_key = sie_client._key("classify_image", img_model, img_payload)
    # All SigLIP scores below classify_min_conf (0.45)
    (fx_dir / f"{img_key}.json").write_text(
        json.dumps(
            {
                "method": "classify_image",
                "model": img_model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": {"roof photo": 0.21, "solar array photo": 0.14, "photo of a screen": 0.08},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    ingest_case("CNEG", root=tmp_path)
    classified = classify_case("CNEG", root=tmp_path)
    assert classified[0]["doc_type"] == "other"
    assert classified[0]["doc_type_conf"] == pytest.approx(0.21)

    with pytest.raises(FileNotFoundError):
        classify_case("NONEXISTENT", root=tmp_path)


def test_classify_negative_missing_image_and_replay_missing_cli(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case

    empty_fx = tmp_path / "empty_fixtures"
    empty_fx.mkdir()
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", empty_fx)

    runner = CliRunner()

    # Missing items.json via CLI exits 1 cleanly
    res_no_items = runner.invoke(cli.app, ["classify", "NO_ITEMS_CASE"])
    assert res_no_items.exit_code == 1
    assert "Error:" in res_no_items.output

    # Missing image referenced by items.json raises FileNotFoundError and CLI exits 1
    miss_wa = tmp_path / "data" / "cases" / "CMISSIMG" / "whatsapp"
    miss_wa.mkdir(parents=True)
    miss_items_dir = tmp_path / "runs" / "CMISSIMG"
    miss_items_dir.mkdir(parents=True)
    (miss_items_dir / "items.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CMISSIMG-item-001",
                    "case_id": "CMISSIMG",
                    "sender": "Asha",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:12:00+05:30",
                    "kind": "image",
                    "path": "IMG-GONE.jpg",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(FileNotFoundError, match="Missing image for classification"):
        classify_case("CMISSIMG", root=tmp_path)
    res_miss_img = runner.invoke(cli.app, ["classify", "CMISSIMG"])
    assert res_miss_img.exit_code == 1
    assert "Error:" in res_miss_img.output

    # Missing replay fixture raises SIEReplayMissing and bubbles cleanly to CLI exit 1
    nofx_wa = tmp_path / "data" / "cases" / "CNOFX" / "whatsapp"
    nofx_wa.mkdir(parents=True)
    (nofx_wa / "IMG-1.jpg").write_bytes(b"unrecorded-image-bytes")
    nofx_items_dir = tmp_path / "runs" / "CNOFX"
    nofx_items_dir.mkdir(parents=True)
    (nofx_items_dir / "items.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CNOFX-item-001",
                    "case_id": "CNOFX",
                    "sender": "Asha",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:12:00+05:30",
                    "kind": "image",
                    "path": "IMG-1.jpg",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(sie_client.SIEReplayMissing):
        classify_case("CNOFX", root=tmp_path)
    res_nofx = runner.invoke(cli.app, ["classify", "CNOFX"])
    assert res_nofx.exit_code == 1
    assert "Error:" in res_nofx.output


def test_classify_empty_text_low_conf_and_pdf_fallback(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.classify import TEXT_INTENT_LABELS, classify_case

    wa = tmp_path / "data" / "cases" / "CPDF" / "whatsapp"
    wa.mkdir(parents=True)
    (wa / "scan_001.pdf").write_bytes(b"%PDF-1.4")
    (wa / "dcr_signed.pdf").write_bytes(b"%PDF-1.4")
    (wa / "nov_bill.pdf").write_bytes(b"%PDF-1.4")

    items_dir = tmp_path / "runs" / "CPDF"
    items_dir.mkdir(parents=True)
    (items_dir / "items.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CPDF-item-001",
                    "case_id": "CPDF",
                    "sender": "Asha",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:12:00+05:30",
                    "kind": "pdf",
                    "path": "scan_001.pdf",
                },
                {
                    "item_id": "CPDF-item-002",
                    "case_id": "CPDF",
                    "sender": "Office",
                    "role": "office",
                    "sent_at": "2026-11-20T09:13:00+05:30",
                    "kind": "pdf",
                    "path": "dcr_signed.pdf",
                },
                {
                    "item_id": "CPDF-item-003",
                    "case_id": "CPDF",
                    "sender": "Asha",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:14:00+05:30",
                    "kind": "pdf",
                    "path": "nov_bill.pdf",
                },
                {
                    "item_id": "CPDF-item-004",
                    "case_id": "CPDF",
                    "sender": "Asha",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:15:00+05:30",
                    "kind": "text",
                    "text": "   ",
                },
                {
                    "item_id": "CPDF-item-005",
                    "case_id": "CPDF",
                    "sender": "Asha",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:16:00+05:30",
                    "kind": "text",
                    "text": "ok",
                },
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    txt_model = sie_client.model_id("text_classifier")

    empty_key = sie_client._key("classify_text", txt_model, {"text": "", "labels": TEXT_INTENT_LABELS})
    (fx_dir / f"{empty_key}.json").write_text(
        json.dumps({"method": "classify_text", "model": txt_model, "response": {}}),
        encoding="utf-8",
    )
    low_key = sie_client._key("classify_text", txt_model, {"text": "ok", "labels": TEXT_INTENT_LABELS})
    (fx_dir / f"{low_key}.json").write_text(
        json.dumps({"method": "classify_text", "model": txt_model, "response": {"status_update": 0.2}}),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    classified = classify_case("CPDF", root=tmp_path)
    assert len(classified) == 5

    # PDF fallback and keyword-based PDF doc_type rules
    assert classified[0]["doc_type"] == "other"
    assert classified[0]["doc_type_conf"] == pytest.approx(0.5)
    assert classified[1]["doc_type"] == "dcr_undertaking"
    assert classified[1]["doc_type_conf"] == pytest.approx(0.85)
    assert classified[2]["doc_type"] == "bill"
    assert classified[2]["doc_type_conf"] == pytest.approx(0.85)

    # Empty text item -> "other" with 0.0 confidence and no intent (short-circuited before SIE)
    assert classified[3]["doc_type"] == "other"
    assert classified[3]["doc_type_conf"] == pytest.approx(0.0)
    assert "intent" not in classified[3]
    assert "intent_conf" not in classified[3]

    # Low-confidence text item -> "other" and omits guessed intent
    assert classified[4]["doc_type"] == "other"
    assert classified[4]["doc_type_conf"] == pytest.approx(0.2)
    assert "intent" not in classified[4]
    assert "intent_conf" not in classified[4]

    # Only the non-empty text item triggered a classify_text SIE call
    calls_log = (tmp_path / "runs" / "CPDF" / "sie_calls.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(calls_log) == 1

    schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for item in classified:
        assert list(validator.iter_errors(item)) == []


def test_classify_traversal_missing_path_dispatch_and_cli_errors(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case

    outside_img = tmp_path / "outside.jpg"
    outside_img.write_bytes(b"secret-outside-image")
    wa = tmp_path / "data" / "cases" / "CTRAV" / "whatsapp"
    wa.mkdir(parents=True)
    items_dir = tmp_path / "runs" / "CTRAV"
    items_dir.mkdir(parents=True)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    runner = CliRunner()

    # Path traversal and missing path both raise ValueError and CLI exits 1 cleanly
    for bad_item in (
        {"item_id": "CTRAV-1", "case_id": "CTRAV", "role": "customer", "sent_at": "2026-11-20T09:12:00+05:30", "kind": "image", "path": "../../../outside.jpg"},
        {"item_id": "CTRAV-2", "case_id": "CTRAV", "role": "customer", "sent_at": "2026-11-20T09:12:00+05:30", "kind": "image", "path": str(outside_img)},
        {"item_id": "CTRAV-3", "case_id": "CTRAV", "role": "customer", "sent_at": "2026-11-20T09:12:00+05:30", "kind": "image"},
    ):
        (items_dir / "items.json").write_text(json.dumps([bad_item]), encoding="utf-8")
        with pytest.raises(ValueError):
            classify_case("CTRAV", root=tmp_path)
        res = runner.invoke(cli.app, ["classify", "CTRAV"])
        assert res.exit_code == 1
        assert "Error:" in res.output

    # Malformed items.json and live mode without SIE_API_KEY exit cleanly with code 1
    (items_dir / "items.json").write_text("{bad-json", encoding="utf-8")
    bad_json_res = runner.invoke(cli.app, ["classify", "CTRAV"])
    assert bad_json_res.exit_code == 1
    assert "Error:" in bad_json_res.output

    (items_dir / "items.json").write_text(json.dumps([]), encoding="utf-8")
    monkeypatch.setenv("SIE_MODE", "live")
    monkeypatch.delenv("SIE_API_KEY", raising=False)
    no_key_res = runner.invoke(cli.app, ["classify", "CTRAV"])
    assert no_key_res.exit_code == 1
    assert "Error:" in no_key_res.output

    # SIE._dispatch routes classify_text through extract(..., labels=...)
    class _DummySDK:
        def extract(self, model, item, labels=None, output_schema=None):
            assert item == {"text": "bill bheja hai"}
            assert labels == ["document_sent", "question"]
            return {"labels": {"document_sent": 0.92, "question": 0.08}}

    client = sie_client.SIE.__new__(sie_client.SIE)
    client._client = _DummySDK()
    out = client._dispatch("classify_text", "gliclass", {"text": "bill bheja hai", "labels": ["document_sent", "question"]})
    assert out == {"document_sent": pytest.approx(0.92), "question": pytest.approx(0.08)}
