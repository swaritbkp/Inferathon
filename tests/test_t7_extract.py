"""Failing-first tests for T7: typed field extraction, normalization, and provenance."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_extract_c1_writes_valid_fields_json(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case
    from surya.extract import extract_case
    from surya.ingest import ingest_case
    from surya.ocr import ocr_case
    from surya.redact import redact_case
    from surya.translate import translate_case
    from tools.scan_pii import PATTERNS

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
    ocr_case("C1", root=tmp_path)
    translate_case("C1", root=tmp_path)
    redact_case("C1", root=tmp_path)
    records = extract_case("C1", root=tmp_path)

    out_path = tmp_path / "runs" / "C1" / "fields.json"
    assert out_path.exists()
    assert len(records) == 4

    schema = json.loads((ROOT / "schemas" / "document_fields.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in records:
        assert not list(validator.iter_errors(rec))

    by_doc = {rec["doc_type"]: rec["fields"] for rec in records}
    assert by_doc["bill"]["consumer_no"]["normalized"] == "3001000123"
    assert by_doc["bill"]["meter_no"]["normalized"] == "HR0099887"
    assert by_doc["bill"]["category"]["normalized"] == "DS"
    assert by_doc["bill"]["sanctioned_load_kw"]["normalized"] == pytest.approx(5.0)
    assert by_doc["bill"]["consumer_no"]["provenance"]["model"] == "gliner2"
    assert len(by_doc["bill"]["consumer_no"]["provenance"]["span"]) == 2

    assert by_doc["aadhaar"]["aadhaar_last4"]["normalized"] == "0417"
    assert by_doc["aadhaar"]["aadhaar_last4"]["value"] == "XXXX XXXX 0417"

    assert by_doc["bank_passbook"]["account_last4"]["normalized"] == "5521"
    assert by_doc["bank_passbook"]["ifsc"]["normalized"] == "MOCK0001234"

    serials = by_doc["dcr_undertaking"]["module_serials"]["normalized"]
    assert len(serials) == 6
    assert serials[0] == "PR540-26-000101"

    raw_fields_json = out_path.read_text(encoding="utf-8")
    assert "0100 0000 0417" not in raw_fields_json
    for rule, pattern in PATTERNS:
        assert not pattern.search(raw_fields_json), f"fields.json leaked {rule}"

    runner = CliRunner()
    res = runner.invoke(cli.app, ["extract", "C1"])
    assert res.exit_code == 0, res.output
    assert "4" in res.output


def test_extract_negative_malformed_empty_and_missing_inputs(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.extract import DOC_SCHEMAS, extract_case

    runs_dir = tmp_path / "runs" / "CNEG"
    runs_dir.mkdir(parents=True)

    full_acct = "987654" + "321098"
    bill_text = "Commercial Bill\nTariff Category: NDS\nMeter No: M-100"
    bank_text = "Passbook\nAccount No:" + f" {full_acct}\nIFSC: BADIFSC"
    classified = [
        {
            "item_id": "CNEG-item-001",
            "case_id": "CNEG",
            "role": "customer",
            "sent_at": "2026-11-20T10:00:00+05:30",
            "kind": "image",
            "doc_type": "bill",
        },
        {
            "item_id": "CNEG-item-002",
            "case_id": "CNEG",
            "role": "customer",
            "sent_at": "2026-11-20T10:01:00+05:30",
            "kind": "image",
            "doc_type": "bank_passbook",
        },
        {
            "item_id": "CNEG-item-003",
            "case_id": "CNEG",
            "role": "customer",
            "sent_at": "2026-11-20T10:02:00+05:30",
            "kind": "text",
            "doc_type": "text",
        },
    ]
    translations = [
        {
            "item_id": "CNEG-item-001",
            "original_text": bill_text,
            "english_text": bill_text,
            "language": "en",
            "language_conf": 0.95,
            "route": "passthrough",
        },
        {
            "item_id": "CNEG-item-002",
            "original_text": bank_text,
            "english_text": bank_text,
            "language": "en",
            "language_conf": 0.95,
            "route": "passthrough",
        },
        {
            "item_id": "CNEG-item-003",
            "original_text": "6 ਪੈਨਲ ਲੱਗ ਗਏ",
            "english_text": None,
            "language": "pa",
            "language_conf": 0.99,
            "route": "ask_path",
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")
    (runs_dir / "translations.json").write_text(json.dumps(translations), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    model = sie_client.model_id("extractor")

    k1 = sie_client._key("extract", model, {"text": bill_text, "labels": None, "schema": DOC_SCHEMAS["bill"]})
    (fx_dir / f"{k1}.json").write_text(
        json.dumps(
            {
                "method": "extract",
                "model": model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": {
                    "fields": {
                        "category": {"value": "NDS", "confidence": 0.91},
                        "meter_no": {"value": "m-100", "confidence": 0.88},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    full_acct = "987654" + "321098"
    k2 = sie_client._key(
        "extract", model, {"text": bank_text, "labels": None, "schema": DOC_SCHEMAS["bank_passbook"]}
    )
    (fx_dir / f"{k2}.json").write_text(
        json.dumps(
            {
                "method": "extract",
                "model": model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": {
                    "fields": {
                        "account_last4": {"value": full_acct, "confidence": 0.93},
                        "ifsc": {"value": "badifsc", "confidence": 0.84},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    records = extract_case("CNEG", root=tmp_path)
    assert len(records) == 2  # pa item skipped cleanly

    schema = json.loads((ROOT / "schemas" / "document_fields.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in records:
        assert not list(validator.iter_errors(rec))

    assert records[0]["fields"]["category"]["normalized"] == "NDS"
    assert "consumer_no" not in records[0]["fields"]
    assert records[1]["fields"]["ifsc"]["normalized"] is None
    assert records[1]["fields"]["account_last4"]["normalized"] == "1098"
    assert full_acct not in json.dumps(records)

    with pytest.raises(FileNotFoundError):
        extract_case("NO_CASE", root=tmp_path)

    runner = CliRunner()
    res = runner.invoke(cli.app, ["extract", "NO_CASE"])
    assert res.exit_code != 0


def test_extract_cheque_voice_note_entities_and_serial_normalization(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import sie_client
    from surya.extract import DOC_SCHEMAS, extract_case
    from tools.scan_pii import PATTERNS

    runs_dir = tmp_path / "runs" / "CMIX"
    runs_dir.mkdir(parents=True)

    raw_aadhaar = "2345 " + "6789 " + "0123"
    raw_acct_14 = "1234567" + "8901234"

    cheque_text = "CANCELLED CHEQUE\nAccount Holder: Asha Devi\nIFSC: SBIN0001234\nAccount: XXXX5521"
    voice_en = "6 panels installed, inverter INV-99 capacity 3.2 kW serials PR-1 and PR-2"
    aadhaar_text = f"Name: Asha Devi\nID No: {raw_aadhaar}"
    msg_text = f"Transfer subsidy to {raw_acct_14}, serials: sn-101; sn-102"

    classified = [
        {
            "item_id": "CMIX-item-001",
            "case_id": "CMIX",
            "role": "customer",
            "sent_at": "2026-11-20T09:00:00+05:30",
            "kind": "image",
            "doc_type": "cancelled_cheque",
        },
        {
            "item_id": "CMIX-item-002",
            "case_id": "CMIX",
            "role": "crew",
            "sent_at": "2026-11-20T09:01:00+05:30",
            "kind": "audio",
            "doc_type": "voice_note",
        },
        {
            "item_id": "CMIX-item-003",
            "case_id": "CMIX",
            "role": "customer",
            "sent_at": "2026-11-20T09:02:00+05:30",
            "kind": "image",
            "doc_type": "aadhaar",
        },
        {
            "item_id": "CMIX-item-004",
            "case_id": "CMIX",
            "role": "customer",
            "sent_at": "2026-11-20T09:03:00+05:30",
            "kind": "text",
            "doc_type": "text",
        },
    ]
    readings = [
        {"item_id": "CMIX-item-001", "text": cheque_text},
        {"item_id": "CMIX-item-003", "text": aadhaar_text},
    ]
    translations = [
        {
            "item_id": "CMIX-item-002",
            "original_text": "6 पैनल लग गए",
            "english_text": voice_en,
            "language": "hi",
            "route": "translate",
        },
        {
            "item_id": "CMIX-item-004",
            "original_text": msg_text,
            "english_text": msg_text,
            "language": "en",
            "route": "passthrough",
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")
    (runs_dir / "readings.json").write_text(json.dumps(readings), encoding="utf-8")
    (runs_dir / "translations.json").write_text(json.dumps(translations), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    model = sie_client.model_id("extractor")

    def write_extract_fx(text: str, doc_type: str, resp: object) -> None:
        key = sie_client._key(
            "extract",
            model,
            {"text": text, "labels": None, "schema": DOC_SCHEMAS[doc_type]},
        )
        (fx_dir / f"{key}.json").write_text(
            json.dumps({"method": "extract", "model": model, "response": resp}),
            encoding="utf-8",
        )

    write_extract_fx(
        cheque_text,
        "cancelled_cheque",
        {"fields": {"holder_name": "Asha Devi", "ifsc": "sbin 0001234", "account_last4": "XXXX5521"}},
    )
    write_extract_fx(
        voice_en,
        "voice_note",
        {
            "entities": [
                {"label": "module_count", "text": "6 panels", "score": 0.92},
                {"label": "capacity_kw", "text": "3.2 kW", "score": 0.89},
                {"label": "inverter_serial", "text": "inv-99", "score": 0.87},
                {"label": "module_serials", "text": "pr-1", "score": 0.90},
                {"label": "module_serials", "text": "pr-2", "score": 0.80},
            ]
        },
    )
    write_extract_fx(
        aadhaar_text,
        "aadhaar",
        {"fields": {"name": "Asha Devi", "aadhaar_last4": {"value": raw_aadhaar, "confidence": 0.94}}},
    )
    write_extract_fx(
        msg_text,
        "text",
        {
            "fields": {
                "account_last4": {"value": raw_acct_14, "confidence": 0.91},
                "module_serials": {"value": "  ; , ", "confidence": 0.5},
                "module_model": {"value": "PR-M540", "confidence": 0.88},
            }
        },
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    records = extract_case("CMIX", root=tmp_path)
    assert len(records) == 4

    schema = json.loads((ROOT / "schemas" / "document_fields.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in records:
        assert list(validator.iter_errors(rec)) == []

    by_doc = {rec["doc_type"]: rec["fields"] for rec in records}
    assert by_doc["cancelled_cheque"]["ifsc"]["normalized"] == "SBIN0001234"
    assert by_doc["cancelled_cheque"]["account_last4"]["normalized"] == "5521"

    assert by_doc["voice_note"]["module_count"]["normalized"] == 6
    assert by_doc["voice_note"]["capacity_kw"]["normalized"] == pytest.approx(3.2)
    assert by_doc["voice_note"]["inverter_serial"]["normalized"] == "INV-99"
    assert by_doc["voice_note"]["module_serials"]["normalized"] == ["PR-1", "PR-2"]
    assert by_doc["voice_note"]["module_serials"]["provenance"]["confidence"] == pytest.approx(0.80)

    # Raw 12-digit Aadhaar and 14-digit bank account must be masked in fields.json
    assert by_doc["aadhaar"]["aadhaar_last4"]["value"] == "XXXX XXXX 0123"
    assert by_doc["aadhaar"]["aadhaar_last4"]["normalized"] == "0123"
    assert by_doc["text"]["account_last4"]["value"] == "XXXX1234"
    assert by_doc["text"]["account_last4"]["normalized"] == "1234"
    # Malformed empty separator-only serials omitted cleanly
    assert "module_serials" not in by_doc["text"]

    raw_out = (runs_dir / "fields.json").read_text(encoding="utf-8")
    assert raw_aadhaar not in raw_out
    assert raw_acct_14 not in raw_out
    for rule, pattern in PATTERNS:
        assert not pattern.search(raw_out), f"fields.json leaked {rule}"


def test_extract_negative_type_error_and_replay_missing_cli_exit_1(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import cli, sie_client
    from surya.extract import extract_case

    empty_fx = tmp_path / "empty_fx"
    empty_fx.mkdir()
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", empty_fx)

    runner = CliRunner()

    # Missing both readings.json and translations.json when classified.json exists -> exit 1
    miss_dir = tmp_path / "runs" / "CMISS"
    miss_dir.mkdir(parents=True)
    (miss_dir / "classified.json").write_text("[]", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        extract_case("CMISS", root=tmp_path)
    res_miss = runner.invoke(cli.app, ["extract", "CMISS"])
    assert res_miss.exit_code == 1
    assert "Error:" in res_miss.output

    # Malformed non-list JSON -> TypeError & CLI exit 1
    bad_dir = tmp_path / "runs" / "CTYPE"
    bad_dir.mkdir(parents=True)
    (bad_dir / "classified.json").write_text('{"bad": true}', encoding="utf-8")
    (bad_dir / "readings.json").write_text("[]", encoding="utf-8")
    with pytest.raises(TypeError):
        extract_case("CTYPE", root=tmp_path)
    res_type = runner.invoke(cli.app, ["extract", "CTYPE"])
    assert res_type.exit_code == 1
    assert "Error:" in res_type.output

    # SIEReplayMissing bubbles cleanly to CLI exit 1
    nofx_dir = tmp_path / "runs" / "CNOFX"
    nofx_dir.mkdir(parents=True)
    (nofx_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CNOFX-item-001",
                    "case_id": "CNOFX",
                    "role": "customer",
                    "sent_at": "2026-11-20T09:00:00+05:30",
                    "kind": "image",
                    "doc_type": "bill",
                }
            ]
        ),
        encoding="utf-8",
    )
    (nofx_dir / "readings.json").write_text(
        json.dumps([{"item_id": "CNOFX-item-001", "text": "Consumer No: 3001000123"}]),
        encoding="utf-8",
    )
    with pytest.raises(sie_client.SIEReplayMissing):
        extract_case("CNOFX", root=tmp_path)
    res_nofx = runner.invoke(cli.app, ["extract", "CNOFX"])
    assert res_nofx.exit_code == 1
    assert "Error:" in res_nofx.output


def test_extract_none_and_bad_spans_malformed_item_id_and_nits(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.extract import DOC_SCHEMAS, _normalize_field, extract_case

    runs_dir = tmp_path / "runs" / "CSPAN"
    runs_dir.mkdir(parents=True)
    bill_text = "Residential Supply\nConsumer No: 3001000555\nSerials: PR-1, PR-2"
    classified = [
        {
            "item_id": "CSPAN-item-001",
            "case_id": "CSPAN",
            "role": "customer",
            "sent_at": "2026-11-20T09:00:00+05:30",
            "kind": "image",
            "doc_type": "bill",
        },
        # Untagged text without translations.json must be skipped cleanly
        {
            "item_id": "CSPAN-item-002",
            "case_id": "CSPAN",
            "role": "customer",
            "sent_at": "2026-11-20T09:01:00+05:30",
            "kind": "text",
            "text": "consumer 3001000555",
            "doc_type": "text",
        },
    ]
    readings = [{"item_id": "CSPAN-item-001", "text": bill_text}]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")
    (runs_dir / "readings.json").write_text(json.dumps(readings), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    model = sie_client.model_id("extractor")
    k_bill = sie_client._key("extract", model, {"text": bill_text, "labels": None, "schema": DOC_SCHEMAS["bill"]})
    (fx_dir / f"{k_bill}.json").write_text(
        json.dumps(
            {
                "method": "extract",
                "model": model,
                "response": {
                    "entities": [
                        {"label": "consumer_no", "text": "3001000555", "start": None, "end": None, "score": 0.9},
                        {"label": "category", "text": "Residential Supply", "start": "bad", "end": "span", "score": 0.9},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    records = extract_case("CSPAN", root=tmp_path)
    assert len(records) == 1
    fields = records[0]["fields"]
    assert fields["consumer_no"]["normalized"] == "3001000555"
    assert fields["consumer_no"]["provenance"]["span"] == [bill_text.find("3001000555"), bill_text.find("3001000555") + 10]
    assert fields["category"]["normalized"] == "DS"
    assert fields["category"]["provenance"]["span"] == [0, len("Residential Supply")]

    # List serials with delimiter-joined elements normalize cleanly
    _, norm_serials = _normalize_field("module_serials", ["PR-1, PR-2", " ; "])
    assert norm_serials == ["PR-1", "PR-2"]

    # Missing item_id in readings.json raises ValueError and CLI exits cleanly with 1
    (runs_dir / "readings.json").write_text(json.dumps([{"text": "hello"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="item_id"):
        extract_case("CSPAN", root=tmp_path)
    res_bad = CliRunner().invoke(cli.app, ["extract", "CSPAN"])
    assert res_bad.exit_code == 1
    assert "Error:" in res_bad.output
