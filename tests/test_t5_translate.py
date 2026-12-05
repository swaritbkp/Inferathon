"""Failing-first tests for T5: language identification and Hindi -> English translation."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]


def test_detect_language_scripts_and_variants() -> None:
    from surya.translate import detect_language

    lang_pa, conf_pa = detect_language("6 ਪੈਨਲ ਲੱਗ ਗਏ")
    assert lang_pa == "pa"
    assert conf_pa >= 0.9

    lang_rpa, conf_rpa = detect_language("paaji tuhada bill kiven bhejna aa")
    assert lang_rpa == "pa"
    assert conf_rpa >= 0.85

    lang_hi, conf_hi = detect_language("6 पैनल लग गए, इन्वर्टर चालू हो गया")
    assert lang_hi == "hi"
    assert conf_hi >= 0.9

    lang_hing, conf_hing = detect_language("subsidy is account mein daal do ji")
    assert lang_hing == "hi"
    assert conf_hing >= 0.8

    lang_en, conf_en = detect_language("All 6 solar panels are installed on the roof.")
    assert lang_en == "en"
    assert conf_en >= 0.9

    lang_mix, conf_mix = detect_language("6 पैनल लग गए and inverter serial sticker is visible clearly")
    assert lang_mix == "mixed"
    assert conf_mix >= 0.7

    lang_unk, conf_unk = detect_language("   --- 12345 !!!  ")
    assert lang_unk == "unknown"
    assert conf_unk < 0.7


def test_translate_hi_to_en_preserves_original_and_cli_c1(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case
    from surya.ingest import ingest_case
    from surya.ocr import ocr_case
    from surya.translate import translate_case

    # 1. Mixed Hindi + English case
    runs_hi = tmp_path / "runs" / "CTRAN"
    runs_hi.mkdir(parents=True)
    hi_text = "6 पैनल लग गए, इन्वर्टर चालू हो गया"
    en_text = "Consumer bill attached for review."
    classified = [
        {
            "item_id": "CTRAN-item-001",
            "case_id": "CTRAN",
            "sender": "Raju Crew",
            "role": "crew",
            "sent_at": "2026-11-28T16:45:00+05:30",
            "kind": "text",
            "text": hi_text,
            "doc_type": "text",
            "doc_type_conf": 0.9,
        },
        {
            "item_id": "CTRAN-item-002",
            "case_id": "CTRAN",
            "sender": "Gurpreet",
            "role": "customer",
            "sent_at": "2026-11-28T16:46:00+05:30",
            "kind": "text",
            "text": en_text,
            "doc_type": "text",
            "doc_type_conf": 0.92,
        },
    ]
    (runs_hi / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    tr_model = sie_client.model_id("translator")
    tr_key = sie_client._key("translate", tr_model, {"text": hi_text, "target": "en"})
    (fx_dir / f"{tr_key}.json").write_text(
        json.dumps(
            {
                "method": "translate",
                "model": tr_model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": "6 panels have been installed, inverter has turned on",
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    translations = translate_case("CTRAN", root=tmp_path)
    assert len(translations) == 2

    assert translations[0]["item_id"] == "CTRAN-item-001"
    assert translations[0]["language"] == "hi"
    assert translations[0]["route"] == "translate"
    assert translations[0]["original_text"] == hi_text
    assert translations[0]["english_text"] == "6 panels have been installed, inverter has turned on"

    assert translations[1]["item_id"] == "CTRAN-item-002"
    assert translations[1]["language"] == "en"
    assert translations[1]["route"] == "passthrough"
    assert translations[1]["english_text"] == en_text

    # Item entries in classified.json updated with language tags
    updated_classified = json.loads((runs_hi / "classified.json").read_text(encoding="utf-8"))
    assert updated_classified[0]["language"] == "hi"
    assert updated_classified[1]["language"] == "en"

    # 2. C1 full CLI round-trip (OCR readings pass through as English)
    src_wa = ROOT / "data" / "cases" / "C1" / "whatsapp"
    dst_wa = tmp_path / "data" / "cases" / "C1" / "whatsapp"
    dst_wa.mkdir(parents=True)
    for f in src_wa.iterdir():
        if f.is_file():
            (dst_wa / f.name).write_bytes(f.read_bytes())
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    ingest_case("C1", root=tmp_path)
    classify_case("C1", root=tmp_path)
    ocr_case("C1", root=tmp_path)

    runner = CliRunner()
    res = runner.invoke(cli.app, ["translate", "C1"])
    assert res.exit_code == 0, res.output
    c1_tr = json.loads((tmp_path / "runs" / "C1" / "translations.json").read_text(encoding="utf-8"))
    assert len(c1_tr) == 4
    assert all(entry["route"] == "passthrough" and entry["language"] == "en" for entry in c1_tr)


def test_punjabi_and_low_conf_never_translated_route_to_ask_path(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.translate import translate_case

    runs_dir = tmp_path / "runs" / "CPUN"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "CPUN-item-001",
            "case_id": "CPUN",
            "sender": "Harpreet",
            "role": "customer",
            "sent_at": "2026-11-28T10:00:00+05:30",
            "kind": "text",
            "text": "6 ਪੈਨਲ ਲੱਗ ਗਏ ਨੇ",
            "doc_type": "text",
            "doc_type_conf": 0.9,
        },
        {
            "item_id": "CPUN-item-002",
            "case_id": "CPUN",
            "sender": "Harpreet",
            "role": "customer",
            "sent_at": "2026-11-28T10:01:00+05:30",
            "kind": "text",
            "text": "veerji tuhada inverter photo kithe aa",
            "doc_type": "text",
            "doc_type_conf": 0.9,
        },
        {
            "item_id": "CPUN-item-003",
            "case_id": "CPUN",
            "sender": "Harpreet",
            "role": "customer",
            "sent_at": "2026-11-28T10:02:00+05:30",
            "kind": "text",
            "text": "???",
            "doc_type": "text",
            "doc_type_conf": 0.5,
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    # Empty fixtures dir: proves SIE.translate is NEVER invoked for pa or unknown
    empty_fx = tmp_path / "empty_fx"
    empty_fx.mkdir()
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", empty_fx)

    out = translate_case("CPUN", root=tmp_path)
    assert len(out) == 3
    assert out[0]["language"] == "pa"
    assert out[0]["route"] == "ask_path"
    assert out[0]["english_text"] is None

    assert out[1]["language"] == "pa"
    assert out[1]["route"] == "ask_path"
    assert out[1]["english_text"] is None

    assert out[2]["language"] == "unknown"
    assert out[2]["route"] == "ask_path"
    assert out[2]["english_text"] is None

    # Missing classified.json raises FileNotFoundError & CLI non-zero
    with pytest.raises(FileNotFoundError):
        translate_case("NO_SUCH_CASE", root=tmp_path)

    runner = CliRunner()
    res = runner.invoke(cli.app, ["translate", "NO_SUCH_CASE"])
    assert res.exit_code != 0

    # Malformed classified.json (not a list) raises TypeError & CLI non-zero
    bad_runs = tmp_path / "runs" / "CBAD"
    bad_runs.mkdir(parents=True)
    (bad_runs / "classified.json").write_text('{"bad": true}', encoding="utf-8")
    with pytest.raises(TypeError):
        translate_case("CBAD", root=tmp_path)
    res_bad = runner.invoke(cli.app, ["translate", "CBAD"])
    assert res_bad.exit_code != 0


def test_detect_language_english_false_positives_and_gurmukhi_mixed() -> None:
    from surya.translate import detect_language

    # Normal English sentences containing substrings like "ne", "panel", "punjab" must stay "en"
    for english_sentence in (
        "panel is neat",
        "The solar panel is neat and clean",
        "We installed 6 panels at Punjab site",
        "Please check the inverter neatness",
        "Customer will send bill soon",
    ):
        lang, conf = detect_language(english_sentence)
        assert lang == "en", f"False positive for {english_sentence!r}: got {lang!r}"
        assert conf >= 0.9

    lang_gur_mix, conf_gur_mix = detect_language("Inverter INV-1 ਲੱਗ ਗਿਆ")
    assert lang_gur_mix == "pa"
    assert conf_gur_mix >= 0.9

    lang_empty, conf_empty = detect_language("")
    assert lang_empty == "unknown"
    assert conf_empty == 0.0


def test_translate_mixed_english_passthrough_no_translator_and_replay_missing_cli(
    tmp_path: Path, monkeypatch
) -> None:
    from jsonschema import Draft202012Validator

    from surya import cli, sie_client
    from surya.translate import translate_case

    runs_dir = tmp_path / "runs" / "CMIX"
    runs_dir.mkdir(parents=True)
    mixed_text = "6 पैनल लग गए and inverter serial sticker is visible clearly"
    en_text = "panel is neat"
    classified = [
        {
            "item_id": "CMIX-item-001",
            "case_id": "CMIX",
            "sender": "Raju Crew",
            "role": "crew",
            "sent_at": "2026-11-28T16:45:00+05:30",
            "kind": "text",
            "text": mixed_text,
            "doc_type": "text",
            "doc_type_conf": 0.9,
        },
        {
            "item_id": "CMIX-item-002",
            "case_id": "CMIX",
            "sender": "Gurpreet",
            "role": "customer",
            "sent_at": "2026-11-28T16:46:00+05:30",
            "kind": "text",
            "text": en_text,
            "doc_type": "text",
            "doc_type_conf": 0.9,
        },
        {
            "item_id": "CMIX-item-003",
            "case_id": "CMIX",
            "sender": "Gurpreet",
            "role": "customer",
            "sent_at": "2026-11-28T16:47:00+05:30",
            "kind": "image",
            "path": "IMG-0001.jpg",
            "doc_type": "roof_photo",
            "doc_type_conf": 0.9,
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    # Only record fixture for mixed_text; English passthrough must not call translator
    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    tr_model = sie_client.model_id("translator")
    tr_key = sie_client._key("translate", tr_model, {"text": mixed_text, "target": "en"})
    (fx_dir / f"{tr_key}.json").write_text(
        json.dumps(
            {
                "method": "translate",
                "model": tr_model,
                "response": {"translated_text": "6 panels installed and inverter serial sticker is visible clearly"},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    out = translate_case("CMIX", root=tmp_path)
    assert len(out) == 2

    assert out[0]["item_id"] == "CMIX-item-001"
    assert out[0]["language"] == "mixed"
    assert out[0]["route"] == "translate"
    assert out[0]["original_text"] == mixed_text
    assert out[0]["english_text"] == "6 panels installed and inverter serial sticker is visible clearly"

    assert out[1]["item_id"] == "CMIX-item-002"
    assert out[1]["language"] == "en"
    assert out[1]["route"] == "passthrough"
    assert out[1]["english_text"] == en_text

    # Updated classified.json remains valid against schemas/item.schema.json
    updated_classified = json.loads((runs_dir / "classified.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for item in updated_classified:
        assert list(validator.iter_errors(item)) == []

    # Missing translator fixture for Hindi item raises SIEReplayMissing and CLI exits 1
    miss_dir = tmp_path / "runs" / "CMISSFX"
    miss_dir.mkdir(parents=True)
    (miss_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CMISSFX-item-001",
                    "case_id": "CMISSFX",
                    "sender": "Raju Crew",
                    "role": "crew",
                    "sent_at": "2026-11-28T16:45:00+05:30",
                    "kind": "text",
                    "text": "नया इनवर्टर लग गया",
                    "doc_type": "text",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(sie_client.SIEReplayMissing):
        translate_case("CMISSFX", root=tmp_path)

    runner = CliRunner()
    res_miss = runner.invoke(cli.app, ["translate", "CMISSFX"])
    assert res_miss.exit_code == 1
    assert "Error:" in res_miss.output


def test_translate_non_english_ocr_language_and_empty_translation_route_to_ask_path(
    tmp_path: Path, monkeypatch
) -> None:
    from surya import sie_client
    from surya.translate import translate_case

    runs_dir = tmp_path / "runs" / "COCR"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "COCR-item-001",
            "case_id": "COCR",
            "role": "customer",
            "sent_at": "2026-11-28T10:00:00+05:30",
            "kind": "image",
            "path": "IMG-PA.jpg",
            "doc_type": "bill",
        },
        {
            "item_id": "COCR-item-002",
            "case_id": "COCR",
            "role": "customer",
            "sent_at": "2026-11-28T10:01:00+05:30",
            "kind": "image",
            "path": "IMG-INVALIDLANG.jpg",
            "doc_type": "bill",
        },
        {
            "item_id": "COCR-item-003",
            "case_id": "COCR",
            "role": "customer",
            "sent_at": "2026-11-28T10:02:00+05:30",
            "kind": "image",
            "path": "IMG-HI.jpg",
            "doc_type": "bill",
        },
        {
            "item_id": "COCR-item-004",
            "case_id": "COCR",
            "role": "crew",
            "sent_at": "2026-11-28T10:03:00+05:30",
            "kind": "text",
            "text": "नया मीटर लग गया",
            "doc_type": "text",
        },
    ]
    readings = [
        {
            "item_id": "COCR-item-001",
            "doc_type": "bill",
            "text": "Consumer No: 3001",
            "confidence": 0.91,
            "ocr_language": "pa",
        },
        {
            "item_id": "COCR-item-002",
            "doc_type": "bill",
            "text": "Consumer No: 3002",
            "confidence": 0.90,
            "ocr_language": "fr-invalid",
        },
        {
            "item_id": "COCR-item-003",
            "doc_type": "bill",
            "text": "उपभोक्ता संख्या: 3003",
            "confidence": 0.88,
            "ocr_language": "hi",
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")
    (runs_dir / "readings.json").write_text(json.dumps(readings), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    tr_model = sie_client.model_id("translator")
    # Valid Hindi OCR reading translation
    k_hi = sie_client._key("translate", tr_model, {"text": "उपभोक्ता संख्या: 3003", "target": "en"})
    (fx_dir / f"{k_hi}.json").write_text(
        json.dumps({"method": "translate", "model": tr_model, "response": "Consumer Number: 3003"}),
        encoding="utf-8",
    )
    # Empty/whitespace translation output from SIE.translate
    k_empty = sie_client._key("translate", tr_model, {"text": "नया मीटर लग गया", "target": "en"})
    (fx_dir / f"{k_empty}.json").write_text(
        json.dumps({"method": "translate", "model": tr_model, "response": "   "}),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    out = translate_case("COCR", root=tmp_path)
    assert len(out) == 4

    # 1) Punjabi ocr_language routes directly to ask_path without calling translator
    assert out[0]["language"] == "pa"
    assert out[0]["route"] == "ask_path"
    assert out[0]["english_text"] is None

    # 2) Invalid ocr_language is clamped to "unknown" and routed to ask_path
    assert out[1]["language"] == "unknown"
    assert out[1]["route"] == "ask_path"
    assert out[1]["english_text"] is None

    # 3) Hindi OCR reading translates and syncs item["language"]
    assert out[2]["language"] == "hi"
    assert out[2]["route"] == "translate"
    assert out[2]["english_text"] == "Consumer Number: 3003"

    # 4) Empty SIE.translate response routes to ask_path with english_text=None
    assert out[3]["language"] == "hi"
    assert out[3]["route"] == "ask_path"
    assert out[3]["english_text"] is None

    updated = json.loads((runs_dir / "classified.json").read_text(encoding="utf-8"))
    assert [u["language"] for u in updated] == ["pa", "unknown", "hi", "hi"]
