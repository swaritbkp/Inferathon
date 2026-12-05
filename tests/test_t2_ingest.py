"""Failing-first tests for T2: WhatsApp export ingestion."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]


def test_ingest_c1_writes_valid_items_json(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client

    # Copy forged C1 whatsapp directory into tmp_path/data/cases/C1/whatsapp
    src_wa = ROOT / "data" / "cases" / "C1" / "whatsapp"
    dst_wa = tmp_path / "data" / "cases" / "C1" / "whatsapp"
    dst_wa.mkdir(parents=True)
    for f in src_wa.iterdir():
        if f.is_file():
            (dst_wa / f.name).write_bytes(f.read_bytes())

    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    runner = CliRunner()
    res = runner.invoke(cli.app, ["ingest", "C1"])
    assert res.exit_code == 0, res.output

    out_file = tmp_path / "runs" / "C1" / "items.json"
    assert out_file.exists()
    items = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(items) == 9

    schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for item in items:
        errors = list(validator.iter_errors(item))
        assert not errors, f"Schema errors: {errors}"

    assert items[0]["role"] == "customer"
    assert items[0]["kind"] == "image"
    assert items[0]["path"] == "IMG-0001.jpg"
    assert items[4]["role"] == "crew"
    assert items[6]["kind"] == "audio"
    assert items[6]["path"] == "PTT-0001.opus"
    assert items[8]["role"] == "office"


def test_parse_android_and_ios_formats_multiline_and_attachments(tmp_path: Path) -> None:
    from surya.ingest import ingest_case

    wa = tmp_path / "data" / "cases" / "C99" / "whatsapp"
    wa.mkdir(parents=True)
    (wa / "IMG-1.jpg").write_bytes(b"jpg")
    (wa / "DOC-1.pdf").write_bytes(b"pdf")
    (wa / "PTT-1.opus").write_bytes(b"opus")
    (wa / "contacts.yaml").write_text(
        yaml.safe_dump({"contacts": {"Asha": "customer", "Raju": "crew", "Desk": "office"}}),
        encoding="utf-8",
    )

    chat_text = (
        "20/11/26, 09:12 - Asha: <attached: IMG-1.jpg>\n"
        "20/11/2026, 9:15\u202fpm - Raju: Panel installed\n"
        "All 6 modules bolted properly\n"
        "Ready for inspection\n"
        "\u200e[01/12/26, 10:14:00 AM] Desk: \u200eDOC-1.pdf (file attached)\n"
        "[01/12/2026, 10:15:30 PM] Raju: <attached: PTT-1.opus>\n"
    )
    (wa / "_chat.txt").write_text(chat_text, encoding="utf-8")

    out_path = tmp_path / "runs" / "C99" / "items.json"
    items = ingest_case("C99", whatsapp_dir=wa, out_path=out_path)
    assert out_path.exists()
    assert len(items) == 4

    assert items[0]["role"] == "customer"
    assert items[0]["kind"] == "image"
    assert items[0]["path"] == "IMG-1.jpg"
    assert items[0]["sent_at"] == "2026-11-20T09:12:00+05:30"

    assert items[1]["role"] == "crew"
    assert items[1]["kind"] == "text"
    assert items[1]["sent_at"] == "2026-11-20T21:15:00+05:30"
    assert "All 6 modules bolted properly" in items[1]["text"]
    assert "Ready for inspection" in items[1]["text"]

    assert items[2]["role"] == "office"
    assert items[2]["kind"] == "pdf"
    assert items[2]["path"] == "DOC-1.pdf"
    assert items[2]["sent_at"] == "2026-12-01T10:14:00+05:30"

    assert items[3]["role"] == "crew"
    assert items[3]["kind"] == "audio"
    assert items[3]["path"] == "PTT-1.opus"
    assert items[3]["sent_at"] == "2026-12-01T22:15:30+05:30"


def test_ingest_negative_malformed_missing_media_and_unknown_sender(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.ingest import ingest_case

    wa = tmp_path / "data" / "cases" / "CNEG" / "whatsapp"
    wa.mkdir(parents=True)
    (wa / "contacts.yaml").write_text(yaml.safe_dump({"contacts": {"Known": "customer"}}), encoding="utf-8")

    # System lines + unknown sender should parse safely without crashing
    (wa / "_chat.txt").write_text(
        "20/11/26, 09:00 - Messages and calls are end-to-end encrypted.\n"
        "Some orphan header noise\n"
        "20/11/26, 09:10 - Stranger: Hello from new number\n"
        "20/11/26, 09:11 - Known changed the group description\n"
        "20/11/26, 09:12 - Known: Second message\n",
        encoding="utf-8",
    )
    items = ingest_case("CNEG", whatsapp_dir=wa, out_path=tmp_path / "runs" / "CNEG" / "items.json")
    assert len(items) == 2
    assert items[0]["sender"] == "Stranger"
    assert items[0]["role"] == "unknown"
    assert items[1]["sender"] == "Known"
    assert items[1]["role"] == "customer"
    assert items[1]["text"] == "Second message"

    # Missing media attachment raises FileNotFoundError
    (wa / "_chat.txt").write_text("20/11/26, 09:12 - Known: <attached: MISSING.jpg>\n", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        ingest_case("CNEG", whatsapp_dir=wa, out_path=tmp_path / "runs" / "CNEG" / "items.json")

    # Missing _chat.txt via CLI exits non-zero
    missing_wa = tmp_path / "data" / "cases" / "MISSING" / "whatsapp"
    missing_wa.mkdir(parents=True)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    runner = CliRunner()
    res = runner.invoke(cli.app, ["ingest", "MISSING"])
    assert res.exit_code != 0


def test_ingest_missing_and_invalid_contacts_fallback(tmp_path: Path) -> None:
    from surya.ingest import ingest_case

    wa = tmp_path / "wa_no_contacts"
    wa.mkdir()
    (wa / "_chat.txt").write_text("20/11/26, 09:12 - Gurpreet: Need solar quote\n", encoding="utf-8")

    items = ingest_case("CNOC", whatsapp_dir=wa, out_path=tmp_path / "out_noc.json")
    assert len(items) == 1
    assert items[0]["role"] == "unknown"

    # Invalid role name and non-dict contacts.yaml both degrade safely to "unknown"
    (wa / "contacts.yaml").write_text(yaml.safe_dump({"contacts": {"Gurpreet": "admin"}}), encoding="utf-8")
    items_bad_role = ingest_case("CBADROLE", whatsapp_dir=wa, out_path=tmp_path / "out_badrole.json")
    assert items_bad_role[0]["role"] == "unknown"

    (wa / "contacts.yaml").write_text("- not_a_mapping\n", encoding="utf-8")
    items_list_contacts = ingest_case("CLIST", whatsapp_dir=wa, out_path=tmp_path / "out_list.json")
    assert items_list_contacts[0]["role"] == "unknown"


def test_ingest_invalid_timestamp_and_empty_chat(tmp_path: Path) -> None:
    from surya.ingest import ingest_case

    wa = tmp_path / "wa_empty"
    wa.mkdir()
    (wa / "_chat.txt").write_text(
        "20/11/26, 09:00 - Messages and calls are end-to-end encrypted.\n",
        encoding="utf-8",
    )
    out_empty = tmp_path / "empty_items.json"
    items_empty = ingest_case("CEMPTY", whatsapp_dir=wa, out_path=out_empty)
    assert items_empty == []
    assert json.loads(out_empty.read_text(encoding="utf-8")) == []

    # Invalid calendar date / hour raises ValueError
    (wa / "_chat.txt").write_text("99/99/26, 25:99 - Asha: invalid timestamp\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Unrecognized WhatsApp timestamp"):
        ingest_case("CBADTS", whatsapp_dir=wa, out_path=tmp_path / "bad_ts.json")


def test_ingest_caption_with_angle_attachment_and_unknown_extension(tmp_path: Path) -> None:
    from surya.ingest import ingest_case

    wa = tmp_path / "wa_caption"
    wa.mkdir()
    (wa / "IMG-1.jpg").write_bytes(b"jpg")
    (wa / "archive.zip").write_bytes(b"zip")
    (wa / "contacts.yaml").write_text(yaml.safe_dump({"contacts": {"Asha": "customer"}}), encoding="utf-8")
    (wa / "_chat.txt").write_text(
        "20/11/26, 09:12 - Asha: <attached: IMG-1.jpg>\n"
        "Here is the front roof photo\n"
        "20/11/26, 09:13 - Asha: <attached: archive.zip>\n",
        encoding="utf-8",
    )

    items = ingest_case("CCAP", whatsapp_dir=wa, out_path=tmp_path / "cap_items.json")
    assert len(items) == 2
    assert items[0]["kind"] == "image"
    assert items[0]["path"] == "IMG-1.jpg"
    assert items[1]["kind"] == "text"
    assert items[1]["path"] == "archive.zip"

    schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for item in items:
        assert list(validator.iter_errors(item)) == []


def test_ingest_cli_custom_paths_and_missing_attachment_exit_code(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client

    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    runner = CliRunner()

    wa = tmp_path / "custom_wa"
    wa.mkdir()
    (wa / "IMG-1.jpg").write_bytes(b"jpg")
    (wa / "_chat.txt").write_text("20/11/26, 09:12 - Asha: <attached: IMG-1.jpg>\n", encoding="utf-8")
    out_file = tmp_path / "custom_out" / "items.json"

    ok_res = runner.invoke(cli.app, ["ingest", "C_CUST", "--case-dir", str(wa), "--out", str(out_file)])
    assert ok_res.exit_code == 0, ok_res.output
    assert out_file.exists()

    (wa / "_chat.txt").write_text("20/11/26, 09:12 - Asha: <attached: missing.jpg>\n", encoding="utf-8")
    fail_res = runner.invoke(cli.app, ["ingest", "C_CUST", "--case-dir", str(wa), "--out", str(out_file)])
    assert fail_res.exit_code == 1
    assert "Error:" in fail_res.output


def test_ingest_rejects_path_traversal_and_handles_paren_caption_and_cli_errors(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.ingest import ingest_case

    # 1) Path traversal and absolute paths in attachment references must be rejected
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(b"secret")
    wa = tmp_path / "case_trav" / "whatsapp"
    wa.mkdir(parents=True)

    (wa / "_chat.txt").write_text("20/11/26, 09:12 - Asha: <attached: ../../outside.jpg>\n", encoding="utf-8")
    with pytest.raises(ValueError, match="escapes whatsapp_dir"):
        ingest_case("CTRAV1", whatsapp_dir=wa, out_path=tmp_path / "trav1.json")

    (wa / "_chat.txt").write_text(f"20/11/26, 09:12 - Asha: <attached: {outside}>\n", encoding="utf-8")
    with pytest.raises(ValueError, match="must be relative"):
        ingest_case("CTRAV2", whatsapp_dir=wa, out_path=tmp_path / "trav2.json")

    # 2) Android "(file attached)" followed by multiline caption is classified as attachment
    (wa / "IMG-9.jpg").write_bytes(b"jpg")
    (wa / "_chat.txt").write_text(
        "20/11/26, 09:12 - Asha: IMG-9.jpg (file attached)\n"
        "Roof front photo\n"
        "Taken at noon\n",
        encoding="utf-8",
    )
    items = ingest_case("CPAREN", whatsapp_dir=wa, out_path=tmp_path / "paren.json")
    assert len(items) == 1
    assert items[0]["kind"] == "image"
    assert items[0]["path"] == "IMG-9.jpg"
    assert items[0]["text"] == "Roof front photo\nTaken at noon"

    # 3) CLI ingest catches ValueError (e.g. invalid timestamp / traversal) and exits cleanly with 1
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    runner = CliRunner()

    (wa / "_chat.txt").write_text("99/99/26, 25:99 - Asha: bad date\n", encoding="utf-8")
    bad_ts_res = runner.invoke(cli.app, ["ingest", "CBAD", "--case-dir", str(wa), "--out", str(tmp_path / "out.json")])
    assert bad_ts_res.exit_code == 1
    assert "Error:" in bad_ts_res.output

    (wa / "_chat.txt").write_text("20/11/26, 09:12 - Asha: <attached: ../../outside.jpg>\n", encoding="utf-8")
    trav_res = runner.invoke(cli.app, ["ingest", "CTRAV", "--case-dir", str(wa), "--out", str(tmp_path / "out.json")])
    assert trav_res.exit_code == 1
    assert "Error:" in trav_res.output
