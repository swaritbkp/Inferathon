"""Failing-first tests for T6: PII redaction and safety-net masking."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_redact_c1_masks_in_memory_and_writes_safe_log(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case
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

    masked_map = redact_case("C1", root=tmp_path)
    assert len(masked_map) == 4
    # C1-item-002 (Aadhaar) must mask 0100 0000 0417 -> XXXX XXXX 0417
    assert "0100 0000 0417" not in masked_map["C1-item-002"]
    assert "XXXX XXXX 0417" in masked_map["C1-item-002"]
    # Consumer number (10 digits) on bill must remain intact
    assert "3001000123" in masked_map["C1-item-001"]
    # Passbook preserves masked last4
    assert "5521" in masked_map["C1-item-003"]

    log_path = tmp_path / "runs" / "C1" / "redaction_log.json"
    assert log_path.exists()
    raw_log = log_path.read_text(encoding="utf-8")
    assert "0100 0000 0417" not in raw_log
    for rule, pattern in PATTERNS:
        assert not pattern.search(raw_log), f"Log leaked PII pattern {rule}"

    logs = json.loads(raw_log)
    assert isinstance(logs, list) and len(logs) == 4
    aadhaar_log = next(entry for entry in logs if entry["item_id"] == "C1-item-002")
    assert "aadhaar" in aadhaar_log["entity_types"]
    assert aadhaar_log["entity_counts"]["aadhaar"] >= 1

    # Also verify CLI command
    runner = CliRunner()
    res = runner.invoke(cli.app, ["redact", "C1"])
    assert res.exit_code == 0, res.output
    assert "0100 0000 0417" not in res.output


def test_redact_safety_net_catches_model_misses_and_missing_inputs(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.redact import redact_case
    from tools.scan_pii import PATTERNS

    # Build sensitive test strings dynamically so scan_pii.py does not flag this test file
    real_aadhaar = "2345" + " 6789 " + "0123"
    test_aadhaar = "0100 0000 0417"
    phone_plus91 = "+91 " + "98765" + "43210"
    email = "alice" + "@example.com"
    acct = "987654" + "321098"
    raw_text = (
        f"ID1: {test_aadhaar}\n"
        f"ID2: {real_aadhaar}\n"
        f"Account No: {acct}\n"
        f"Phone: {phone_plus91}\n"
        f"Email: {email}\n"
    )

    runs_dir = tmp_path / "runs" / "CLEAK"
    runs_dir.mkdir(parents=True)
    (runs_dir / "translations.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CLEAK-item-001",
                    "original_text": raw_text,
                    "english_text": raw_text,
                    "language": "en",
                    "language_conf": 0.95,
                    "route": "passthrough",
                }
            ]
        ),
        encoding="utf-8",
    )

    # Simulate pii model returning unmasked text unchanged (miss all entities)
    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    pii_model = sie_client.model_id("pii")
    key = sie_client._key("redact", pii_model, {"text": raw_text})
    (fx_dir / f"{key}.json").write_text(
        json.dumps(
            {
                "method": "redact",
                "model": pii_model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": {"masked_text": raw_text, "entities": []},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    masked_map = redact_case("CLEAK", root=tmp_path)
    masked = masked_map["CLEAK-item-001"]
    assert test_aadhaar not in masked
    assert real_aadhaar not in masked
    assert acct not in masked
    assert phone_plus91 not in masked
    assert email not in masked
    assert "XXXX XXXX 0417" in masked
    assert "XXXX XXXX 0123" in masked
    assert "XXXXXX3210" in masked
    assert "[REDACTED_EMAIL]" in masked

    log_raw = (runs_dir / "redaction_log.json").read_text(encoding="utf-8")
    for rule, pattern in PATTERNS:
        assert not pattern.search(masked), f"Masked text leaked {rule}"
        assert not pattern.search(log_raw), f"Log leaked {rule}"
    logs = json.loads(log_raw)
    assert logs[0]["safety_net_hits"] >= 5

    # Missing both readings.json and translations.json raises FileNotFoundError & CLI non-zero
    with pytest.raises(FileNotFoundError):
        redact_case("MISSING_CASE", root=tmp_path)

    runner = CliRunner()
    res = runner.invoke(cli.app, ["redact", "MISSING_CASE"])
    assert res.exit_code != 0

    # Malformed non-list JSON raises TypeError
    bad_dir = tmp_path / "runs" / "CBAD"
    bad_dir.mkdir(parents=True)
    (bad_dir / "readings.json").write_text('{"bad": true}', encoding="utf-8")
    with pytest.raises(TypeError):
        redact_case("CBAD", root=tmp_path)


def test_redact_preserves_masked_values_consumer_no_and_otp_and_masks_bare_bank() -> None:
    from surya.redact import redact_text
    from tools.scan_pii import PATTERNS

    # Already masked tokens must not be double-mangled
    already_masked = (
        "Aadhaar: XXXX XXXX 0417\n"
        "Account No: XXXX XXXX 5521\n"
        "Phone: XXXXXX3210\n"
        "Email: [REDACTED_EMAIL]\n"
    )
    res_masked = redact_text(already_masked, sie=None)
    assert res_masked["masked_text"] == already_masked
    assert res_masked["safety_net_hits"] == 0

    # 10-digit consumer numbers, meter numbers, and 6-digit OTP must remain intact
    safe_ids = (
        "Consumer No: 3001000123\n"
        "Consumer No: 9876543210\n"
        "Meter No: HR0099887\n"
        "Verification OTP: 482910\n"
    )
    res_safe = redact_text(safe_ids, sie=None)
    assert res_safe["masked_text"] == safe_ids
    assert res_safe["safety_net_hits"] == 0

    # Bare 14-digit bank account, labeled 11-digit A/C, and labeled phone must be masked
    bare_14 = "1234567" + "8901234"
    acct_11 = "123456" + "78901"
    mob_10 = "98765" + "43210"
    raw_financial = f"Transfer to {bare_14}\nA/C No: {acct_11}\nMobile: {mob_10}\n"
    res_fin = redact_text(raw_financial, sie=None)
    out_fin = res_fin["masked_text"]
    assert bare_14 not in out_fin
    assert acct_11 not in out_fin
    assert mob_10 not in out_fin
    assert "XXXX XXXX 1234" in out_fin
    assert "XXXX XXXX 8901" in out_fin
    assert "XXXXXX3210" in out_fin
    assert res_fin["entity_counts"]["bank_account"] == 2
    assert res_fin["entity_counts"]["phone"] == 1
    for rule, pattern in PATTERNS:
        assert not pattern.search(out_fin), f"Masked financial text leaked {rule}"


def test_redact_empty_text_skips_sie_and_replay_missing_cli_exit_1(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.redact import redact_case, redact_text

    empty_fx = tmp_path / "empty_fx"
    empty_fx.mkdir()
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", empty_fx)

    # Empty/whitespace text must skip SIE call and not raise SIEReplayMissing
    sie = sie_client.SIE(case_id="CEMPTY", stage="redact")
    blank_res = redact_text("   \n\t ", sie=sie)
    assert blank_res["safety_net_hits"] == 0
    assert blank_res["entity_types"] == []

    empty_runs = tmp_path / "runs" / "CEMPTY"
    empty_runs.mkdir(parents=True)
    (empty_runs / "readings.json").write_text(
        json.dumps([{"item_id": "CEMPTY-item-001", "text": "   \n"}]),
        encoding="utf-8",
    )
    assert redact_case("CEMPTY", root=tmp_path) == {}
    assert json.loads((empty_runs / "redaction_log.json").read_text(encoding="utf-8")) == []

    # Non-empty text with missing fixture raises SIEReplayMissing and CLI exits 1
    miss_runs = tmp_path / "runs" / "CMISS"
    miss_runs.mkdir(parents=True)
    (miss_runs / "translations.json").write_text(
        json.dumps([{"item_id": "CMISS-item-001", "english_text": "Consumer No: 3001000123"}]),
        encoding="utf-8",
    )
    with pytest.raises(sie_client.SIEReplayMissing):
        redact_case("CMISS", root=tmp_path)

    runner = CliRunner()
    res_miss = runner.invoke(cli.app, ["redact", "CMISS"])
    assert res_miss.exit_code == 1
    assert "Error:" in res_miss.output

    # Model-returned entity dicts with raw text/value must be sanitized in redaction_log.json
    fx_dir = tmp_path / "fx_sanitize"
    fx_dir.mkdir()
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)
    secret_name = "Ramesh Kumar"
    raw_msg = f"Applicant {secret_name} submitted bill"
    pii_model = sie_client.model_id("pii")
    key = sie_client._key("redact", pii_model, {"text": raw_msg})
    (fx_dir / f"{key}.json").write_text(
        json.dumps(
            {
                "method": "redact",
                "model": pii_model,
                "response": {
                    "masked_text": "Applicant [PERSON] submitted bill",
                    "entities": [{"label": "PERSON", "text": secret_name, "start": 10, "end": 22}],
                },
            }
        ),
        encoding="utf-8",
    )
    san_runs = tmp_path / "runs" / "CSAN"
    san_runs.mkdir(parents=True)
    (san_runs / "translations.json").write_text(
        json.dumps([{"item_id": "CSAN-item-001", "english_text": raw_msg}]),
        encoding="utf-8",
    )
    masked_map = redact_case("CSAN", root=tmp_path)
    assert masked_map["CSAN-item-001"] == "Applicant [PERSON] submitted bill"
    raw_log = (san_runs / "redaction_log.json").read_text(encoding="utf-8")
    assert secret_name not in raw_log
    log_entries = json.loads(raw_log)
    assert log_entries[0]["entity_types"] == ["person"]
    assert log_entries[0]["spans"][0]["masked"] == "[REDACTED]"


def test_redact_short_labeled_bank_and_none_offsets_and_unsafe_masked_span() -> None:
    from surya.redact import _sanitize_model_spans, redact_text
    from tools.scan_pii import PATTERNS

    # 6-digit and 8-digit labeled bank accounts and space-separated mobile are masked; 5-digit stays untouched
    acct6 = "12" + "3456"
    acct8 = "1234" + "5678"
    mob_spaced = "98765" + " 43210"
    raw = (
        f"Account No: {acct6}\n"
        f"A/C: {acct8}\n"
        "Account No: 12345\n"
        f"Mobile: {mob_spaced}\n"
    )
    res = redact_text(raw, sie=None)
    masked = res["masked_text"]
    assert acct6 not in masked
    assert acct8 not in masked
    assert "XXXX XXXX 3456" in masked
    assert "XXXX XXXX 5678" in masked
    assert "Account No: 12345" in masked
    assert "XXXXXX3210" in masked
    for rule, pattern in PATTERNS:
        assert not pattern.search(masked), f"Masked text leaked {rule}"

    # _sanitize_model_spans handles None offsets and safety-net masks raw PII inside 'masked'
    leak_email = "leak" + "@example.com"
    leak_aadhaar = "2345 " + "6789 " + "0123"
    spans = _sanitize_model_spans(
        [
            {"entity_type": "EMAIL", "start": None, "end": None, "masked": leak_email},
            {"entity_type": "AADHAAR", "start": None, "end": 14, "masked": leak_aadhaar},
            {"entity_type": "PERSON", "start": 0, "end": 5, "text": "Rohan", "masked": "Rohan"},
        ]
    )
    assert spans[0] == {"entity_type": "email", "start": 0, "end": 0, "masked": "[REDACTED_EMAIL]"}
    assert spans[1] == {"entity_type": "aadhaar", "start": 0, "end": 14, "masked": "XXXX XXXX 0123"}
    assert spans[2] == {"entity_type": "person", "start": 0, "end": 5, "masked": "[REDACTED]"}
