"""Failing-first tests for T1: skeleton CLI, SIE replay cost logging, forge_case, and scan_pii."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import piexif
import yaml
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_forge_c1_creates_valid_whatsapp_bundle(tmp_path: Path) -> None:
    from tools.forge_case import forge_case

    case_yaml = ROOT / "data" / "cases" / "C1" / "case.yaml"
    assert case_yaml.exists(), "data/cases/C1/case.yaml must exist"

    out_dir = tmp_path / "whatsapp"
    items = forge_case(case_yaml, out_dir=out_dir)

    chat_file = out_dir / "_chat.txt"
    contacts_file = out_dir / "contacts.yaml"
    assert chat_file.exists() and chat_file.read_text(encoding="utf-8").strip()
    assert contacts_file.exists()

    contacts = yaml.safe_load(contacts_file.read_text(encoding="utf-8"))
    assert contacts["contacts"]["Gurpreet"] == "customer"
    assert contacts["contacts"]["Raju Crew"] == "crew"

    # Expected media files from C1 items (8 images + 1 voice note)
    images = sorted(out_dir.glob("IMG-*.jpg"))
    audio = sorted(out_dir.glob("PTT-*.opus"))
    assert len(images) == 8
    assert len(audio) == 1
    assert audio[0].stat().st_size > 0

    # Array photo (5th item -> IMG-0005.jpg) must have valid GPS + DateTime EXIF
    array_photo = out_dir / "IMG-0005.jpg"
    assert array_photo.exists()
    exif_data = piexif.load(str(array_photo))
    assert piexif.GPSIFD.GPSLatitude in exif_data["GPS"]
    assert piexif.GPSIFD.GPSLongitude in exif_data["GPS"]
    assert piexif.ExifIFD.DateTimeOriginal in exif_data["Exif"]

    # Validate forged item metadata against schemas/item.schema.json
    item_schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(item_schema)
    assert len(items) == 9
    assert any(item["doc_type"] == "dcr_undertaking" for item in items)
    for item in items:
        errors = list(validator.iter_errors(item))
        assert not errors, f"Item schema errors for {item.get('item_id')}: {errors}"
        if item["kind"] in ("image", "audio"):
            assert (out_dir / item["path"]).exists()


def test_cli_help_and_cost_report(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client

    runner = CliRunner()
    res = runner.invoke(cli.app, ["--help"])
    assert res.exit_code == 0
    for cmd in ("ingest", "run", "eval", "demo", "warmup", "cost-report"):
        assert cmd in res.output

    monkeypatch.setenv("SIE_MODE", "replay")
    warmup_res = runner.invoke(cli.app, ["warmup"])
    assert warmup_res.exit_code == 0
    assert "siglip" in warmup_res.output

    # Write a sample sie_calls.jsonl without cost_usd so cost-report estimates from config/prices.yaml
    runs_dir = tmp_path / "runs" / "C1"
    runs_dir.mkdir(parents=True)
    sample_call = {
        "case_id": "C1",
        "stage": "match",
        "model": "BAAI/bge-m3",
        "method": "encode",
        "latency_ms": 0,
        "input_bytes": 24,
        "cache_hit": True,
        "status": "replay",
        "retries": 0,
        "cost_usd": None,
    }
    (runs_dir / "sie_calls.jsonl").write_text(json.dumps(sample_call) + "\n", encoding="utf-8")

    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    report_res = runner.invoke(cli.app, ["cost-report", "C1"])
    assert report_res.exit_code == 0
    assert "C1" in report_res.output
    assert "BAAI/bge-m3" in report_res.output
    assert "estimated" in report_res.output.lower()
    assert "0.0001" in report_res.output


def test_sie_replay_logs_call_and_estimated_cost(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client

    prices = yaml.safe_load((ROOT / "config" / "prices.yaml").read_text(encoding="utf-8"))
    expected_price = prices["BAAI/bge-m3"]["price_usd"]

    fx_dir = tmp_path / "tests" / "fixtures" / "sie"
    fx_dir.mkdir(parents=True)
    model = sie_client.model_id("embedder")
    payload = {"text": "hello solar"}
    key = sie_client._key("encode", model, payload)
    (fx_dir / f"{key}.json").write_text(
        json.dumps({"method": "encode", "model": model, "response": {"dense": [0.1, 0.2, 0.3]}}),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    client = sie_client.SIE(case_id="C1", stage="match")
    vec = client.embed("embedder", "hello solar")
    assert vec == [0.1, 0.2, 0.3]

    log_file = tmp_path / "runs" / "C1" / "sie_calls.jsonl"
    assert log_file.exists()
    lines = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 1
    entry = lines[0]
    assert entry["status"] == "replay"
    assert entry["model"] == "BAAI/bge-m3"
    assert entry["cost_usd"] == expected_price
    assert entry["estimated"] is True


def test_scan_pii_catches_real_pii_and_allows_test_aadhaar(tmp_path: Path) -> None:
    from tools.scan_pii import scan_repo

    # Clean file with 0/1-prefixed synthetic Aadhaar numbers and masked account
    clean_dir = tmp_path / "clean"
    clean_dir.mkdir()
    (clean_dir / "safe.yaml").write_text(
        "aadhaar_a: '0100 0000 0417'\naadhaar_b: '123456789012'\nmasked: 'XXXX XXXX 0417'\n",
        encoding="utf-8",
    )
    assert scan_repo(clean_dir) == []

    # Ignored fixtures directory must not trigger violations
    fx = tmp_path / "tests" / "fixtures"
    fx.mkdir(parents=True)
    bad_aadhaar = "2345 " + "6789 " + "0123"
    bad_phone = "+91 " + "98765" + "43210"
    bad_email = "person" + "@" + "example.com"
    (fx / "fixture.txt").write_text(f"{bad_aadhaar}\n{bad_phone}\n{bad_email}\n", encoding="utf-8")

    # Real violations outside tests/fixtures
    (tmp_path / "bad_aadhaar.txt").write_text(f"id: {bad_aadhaar}\n", encoding="utf-8")
    (tmp_path / "bad_phone.txt").write_text(f"tel: {bad_phone}\n", encoding="utf-8")
    (tmp_path / "bad_email.txt").write_text(f"mail: {bad_email}\n", encoding="utf-8")
    (tmp_path / "bad_bank.txt").write_text("account_no: " + "987654" + "321098\n", encoding="utf-8")

    findings = scan_repo(tmp_path)
    flagged_files = {Path(f.path).name for f in findings}
    assert "fixture.txt" not in flagged_files
    assert "safe.yaml" not in flagged_files
    assert {"bad_aadhaar.txt", "bad_phone.txt", "bad_email.txt", "bad_bank.txt"}.issubset(flagged_files)


def test_forge_case_missing_and_invalid_yaml_negative(tmp_path: Path) -> None:
    import pytest

    from tools.forge_case import forge_case

    with pytest.raises(FileNotFoundError):
        forge_case(tmp_path / "missing_case.yaml", out_dir=tmp_path / "out1")

    empty_yaml = tmp_path / "empty.yaml"
    empty_yaml.write_text("", encoding="utf-8")
    with pytest.raises(TypeError):
        forge_case(empty_yaml, out_dir=tmp_path / "out2")

    no_truth_yaml = tmp_path / "no_truth.yaml"
    no_truth_yaml.write_text("case_id: C_BAD\n", encoding="utf-8")
    with pytest.raises(KeyError):
        forge_case(no_truth_yaml, out_dir=tmp_path / "out3")

    bad_ts_yaml = tmp_path / "bad_ts.yaml"
    bad_ts_yaml.write_text(
        yaml.safe_dump(
            {
                "case_id": "C_BADTS",
                "contacts": {"Cust": "customer"},
                "truth": {
                    "applicant": {
                        "name": "Test User",
                        "consumer_no": "3001000001",
                        "meter_no": "MTR1",
                        "category": "DS",
                        "sanctioned_load_kw": 3,
                        "aadhaar_last4": "0417",
                        "ifsc": "MOCK0001234",
                        "account_last4": "5521",
                    },
                    "plant": {
                        "capacity_kw": 3.0,
                        "module_count": 6,
                        "module_make_model": "MOCK",
                        "almm_ref": "MOCK-0417",
                        "inverter_serial": "INV-1",
                    },
                    "site": {"district": "Ambala", "lat": 30.37, "lon": 76.77},
                },
                "items": [{"from": "Cust", "at": "not-a-timestamp", "make": "text", "text": "hi"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        forge_case(bad_ts_yaml, out_dir=tmp_path / "out4")


def test_forge_case_negative_photo_variants(tmp_path: Path) -> None:
    from tools.forge_case import forge_case

    case_yaml = tmp_path / "case.yaml"
    case_yaml.write_text(
        yaml.safe_dump(
            {
                "case_id": "C_NEG",
                "contacts": {"Cust": "customer", "Crew": "crew"},
                "truth": {
                    "applicant": {
                        "name": "Test Synth",
                        "consumer_no": "3001000999",
                        "meter_no": "HR00001",
                        "category": "DS",
                        "sanctioned_load_kw": 3,
                        "aadhaar_last4": "0417",
                        "ifsc": "MOCK0001234",
                        "account_last4": "1111",
                    },
                    "plant": {
                        "capacity_kw": 3.0,
                        "module_count": 6,
                        "module_make_model": "MOCK",
                        "almm_ref": "MOCK-0417",
                        "inverter_serial": "INV-NEG-1",
                    },
                    "site": {"district": "Ambala", "lat": 30.3782, "lon": 76.7767},
                },
                "items": [
                    {"from": "Cust", "at": "2026-11-20 09:00", "make": "roof_photo", "geo": False},
                    {
                        "from": "Crew",
                        "at": "2026-11-20 09:05",
                        "make": "array_photo",
                        "geo": False,
                        "all_visible": False,
                        "blur": True,
                    },
                    {"from": "Crew", "at": "2026-11-20 09:10", "make": "inverter_label", "legible": False},
                    {"from": "Cust", "at": "2026-11-20 09:15", "make": "text", "lang": "fr", "text": "hello"},
                ],
            }
        ),
        encoding="utf-8",
    )

    out_dir = tmp_path / "whatsapp"
    items = forge_case(case_yaml, out_dir=out_dir)
    assert len(items) == 4
    assert items[3]["language"] == "unknown"

    roof_exif = piexif.load(str(out_dir / "IMG-0001.jpg"))
    array_exif = piexif.load(str(out_dir / "IMG-0002.jpg"))
    assert roof_exif["GPS"] == {}
    assert array_exif["GPS"] == {}

    item_schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(item_schema)
    for item in items:
        assert list(validator.iter_errors(item)) == []


def test_sie_replay_missing_and_unknown_model_negative(tmp_path: Path, monkeypatch) -> None:
    import pytest

    from surya import sie_client

    fx_dir = tmp_path / "tests" / "fixtures" / "sie"
    fx_dir.mkdir(parents=True)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    with pytest.raises(KeyError):
        sie_client.model_id("unknown_model_key")

    assert sie_client.estimate_cost("unknown_model_key") is None

    client = sie_client.SIE(case_id="C_NEG", stage="match")
    with pytest.raises(sie_client.SIEReplayMissing):
        client.embed("embedder", "missing fixture prompt")

    with pytest.raises(KeyError):
        client.embed("unknown_model_key", "text")

    assert not (tmp_path / "runs" / "C_NEG" / "sie_calls.jsonl").exists()

    monkeypatch.setenv("SIE_MODE", "live")
    monkeypatch.delenv("SIE_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="SIE_API_KEY"):
        sie_client.SIE(case_id="C_NEG", stage="match")


def test_cli_negative_cases(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client

    runner = CliRunner()
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    # Missing case in cost-report
    missing_res = runner.invoke(cli.app, ["cost-report", "NO_SUCH_CASE"])
    assert missing_res.exit_code == 0
    assert "No sie_calls.jsonl files found." in missing_res.output

    # Unknown model in sie_calls.jsonl with null cost_usd
    unknown_dir = tmp_path / "runs" / "C_UNK"
    unknown_dir.mkdir(parents=True)
    (unknown_dir / "sie_calls.jsonl").write_text(
        json.dumps({"case_id": "C_UNK", "model": "nonexistent/model", "method": "encode", "cost_usd": None}) + "\n",
        encoding="utf-8",
    )
    unk_res = runner.invoke(cli.app, ["cost-report", "C_UNK", "--json"])
    assert unk_res.exit_code == 0
    payload = json.loads(unk_res.output)
    assert payload["cases"]["C_UNK"]["estimated"] is True
    assert payload["cases"]["C_UNK"]["cost_usd"] == 0.0

    # Malformed sie_calls.jsonl fails non-zero
    bad_dir = tmp_path / "runs" / "C_BADJSON"
    bad_dir.mkdir(parents=True)
    (bad_dir / "sie_calls.jsonl").write_text("{not-json\n", encoding="utf-8")
    bad_res = runner.invoke(cli.app, ["cost-report", "C_BADJSON"])
    assert bad_res.exit_code != 0

    # Warmup when config/models.yaml is missing fails non-zero
    warmup_res = runner.invoke(cli.app, ["warmup"])
    assert warmup_res.exit_code != 0

    # Unknown CLI command fails non-zero
    cmd_res = runner.invoke(cli.app, ["not-a-command"])
    assert cmd_res.exit_code != 0


def test_scan_pii_rules_and_cli_exit_codes(tmp_path: Path, monkeypatch) -> None:
    from tools import scan_pii

    dirty = tmp_path / "dirty"
    dirty.mkdir()
    (dirty / "leak.txt").write_text(
        "\n".join(
            [
                "a: " + "2345-" + "6789-" + "0123",
                "b: " + "+91-" + "98765" + "43210",
                "c: " + "leak.user" + "@" + "example.org",
                "d: Account Number: " + "123456" + "7890",
                "e: " + "1234567" + "8901234",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    findings = scan_pii.scan_repo(dirty)
    rules = {f.rule for f in findings}
    assert rules == {
        "aadhaar_12digit_non_test",
        "phone_plus91",
        "email",
        "unmasked_bank_account_labeled",
        "unmasked_bank_account_digits",
    }

    monkeypatch.setattr(sys, "argv", ["scan_pii.py", str(dirty)])
    assert scan_pii.main() == 1

    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "ok.yaml").write_text("aadhaar: '0100 0000 0417'\naccount: 'XXXX XXXX 5521'\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["scan_pii.py", str(clean)])
    assert scan_pii.main() == 0


def test_warmup_modes_and_empty_cost_report_json(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client

    runner = CliRunner()
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    # Empty cost-report with --json returns valid empty JSON schema
    empty_json = runner.invoke(cli.app, ["cost-report", "--json"])
    assert empty_json.exit_code == 0
    assert json.loads(empty_json.output) == {
        "cases": {},
        "models": {},
        "grand_total_usd": 0.0,
        "estimated": True,
    }

    # Invalid mode fails non-zero
    bad_mode = runner.invoke(cli.app, ["warmup", "--mode", "invalid"])
    assert bad_mode.exit_code != 0

    # live/record without SIE_API_KEY fail cleanly with non-zero exit
    monkeypatch.setattr(cli, "ROOT", ROOT)
    monkeypatch.delenv("SIE_API_KEY", raising=False)
    for m in ("live", "record"):
        no_key = runner.invoke(cli.app, ["warmup", "--mode", m])
        assert no_key.exit_code != 0
        assert "SIE_API_KEY" in no_key.output

    # live with SIE_API_KEY notes pending T0 probe
    monkeypatch.setenv("SIE_API_KEY", "dummy-test-key")
    with_key = runner.invoke(cli.app, ["warmup", "--mode", "live"])
    assert with_key.exit_code == 0
    assert "T0" in with_key.output


def test_forge_determinism_and_state_and_bool_cost(tmp_path: Path) -> None:
    import hashlib

    from surya import sie_client
    from tools.forge_case import forge_case

    case_yaml = ROOT / "data" / "cases" / "C1" / "case.yaml"
    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"
    forge_case(case_yaml, out_dir=out_a, seed=42)
    forge_case(case_yaml, out_dir=out_b, seed=42)

    files_a = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out_a.iterdir())}
    files_b = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out_b.iterdir())}
    assert files_a == files_b

    # Non-Haryana state renders cleanly without raising
    pb_yaml = tmp_path / "pb_case.yaml"
    pb_data = yaml.safe_load(case_yaml.read_text(encoding="utf-8"))
    pb_data["case_id"] = "C_PB"
    pb_data["truth"]["site"]["state"] = "Punjab"
    pb_data["items"] = [
        {"from": "Gurpreet", "at": "2026-11-20 09:16", "make": "roof_photo", "geo": True},
        {"from": "Gurpreet", "at": "2026-11-20 09:17", "make": "cancelled_cheque"},
    ]
    pb_yaml.write_text(yaml.safe_dump(pb_data), encoding="utf-8")
    pb_items = forge_case(pb_yaml, out_dir=tmp_path / "pb_out")
    assert len(pb_items) == 2

    # Boolean values must not be accepted as numeric costs
    cost_val, is_est = sie_client._cost({"cost_usd": True}, model="BAAI/bge-m3", method="encode")
    assert cost_val == sie_client.estimate_cost("BAAI/bge-m3")
    assert is_est is True
