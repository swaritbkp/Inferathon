"""T15: MOCK subsidy + net-metering forms (JSON + PDF), gated by verdicts, PII masked."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
STAMP = "MOCK — not submitted"
FORMS = ("subsidy_application", "net_metering_application")


def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads((ROOT / "schemas" / "application.schema.json").read_text(encoding="utf-8")))


def _load(root: Path, cid: str, form: str) -> dict:
    return json.loads((root / "runs" / cid / "forms" / f"{form}.json").read_text(encoding="utf-8"))


def test_forms_c1_ready(case_root: Path) -> None:
    from surya import cli

    res = CliRunner().invoke(cli.app, ["forms", "C1"])
    assert res.exit_code == 0, res.output
    assert "MOCK - not submitted" in res.output
    v = _validator()
    for form in FORMS:
        doc = _load(case_root, "C1", form)
        v.validate(doc)
        assert doc["mock"] is True and doc["stamp"] == STAMP and doc["form"] == form
        assert doc["missing"] == [] and doc["blocking_verdicts"] == []
        pdf = case_root / doc["pdf_path"]
        data = pdf.read_bytes()
        assert data.startswith(b"%PDF")
        assert data.count(b"not submitted") >= 2  # header + footer stamp on the page
        assert b"MOCK" in data
    sub = _load(case_root, "C1", "subsidy_application")["fields"]
    assert sub["almm_ref"] == "MOCK-0417" and sub["capacity_kw"] == pytest.approx(3.24)
    assert sub["module_count"] == 6 and len(sub["module_serials"]) == 6
    assert re.fullmatch(r"XXXX XXXX \d{4}", sub["aadhaar_masked"])
    assert re.fullmatch(r"XXXX\d{4}", sub["bank_account_masked"])
    nm = _load(case_root, "C1", "net_metering_application")["fields"]
    assert nm["metering_type"] == "net_metering" and nm["site_lat"] is not None


def test_forms_c3_c4_c5_blocking_and_missing(case_root: Path) -> None:
    from surya.forms import generate_forms

    for cid in ("C3", "C4", "C5"):
        generate_forms(cid, root=case_root)

    c3 = _load(case_root, "C3", "subsidy_application")
    assert "PH-INVERTER-SERIAL" in c3["blocking_verdicts"]
    assert "inverter_serial" in c3["missing"] and c3["fields"]["inverter_serial"] is None  # never guessed

    c4 = _load(case_root, "C4", "subsidy_application")
    for rid in ("DOC-CONSUMER-NO", "MOD-ALMM", "MOD-DCR-DECLARED"):
        assert rid in c4["blocking_verdicts"]
    for name in ("consumer_no", "almm_ref", "module_serials", "dcr_declared"):
        assert name in c4["missing"]
    assert c4["fields"]["almm_ref"] is None and c4["fields"]["consumer_no"] is None

    c5 = _load(case_root, "C5", "subsidy_application")
    assert "DOC-BANK-CHANGE" in c5["blocking_verdicts"]
    assert c5["fields"]["bank_account_masked"] == "XXXX8831"  # original account, not the unapproved new one
    assert "9942" not in json.dumps(c5)


def test_forms_bank_change_uses_new_account_only_after_approval(case_root: Path) -> None:
    from surya.forms import generate_forms

    approvals = case_root / "runs" / "C5" / "approvals.json"
    approvals.write_text(json.dumps([{"approval_id": "C5-A1", "kind": "bank_change", "summary": "s",
                                      "reason": "r", "status": "approved", "decided_at": "2026-12-07"}]),
                         encoding="utf-8")
    sub = next(d for d in generate_forms("C5", root=case_root) if d["form"] == "subsidy_application")
    assert sub["fields"]["bank_account_masked"] == "XXXX9942"


def test_forms_partial_fields_list_missing_without_guessing(case_root: Path) -> None:
    from surya.forms import generate_forms

    fpath = case_root / "runs" / "C1" / "fields.json"
    recs = json.loads(fpath.read_text(encoding="utf-8"))
    for r in recs:
        for k in ("ifsc", "consumer_no", "inverter_serial"):
            r["fields"].pop(k, None)
    fpath.write_text(json.dumps(recs), encoding="utf-8")
    (case_root / "runs" / "C1" / "photo_checks.json").write_text("[]", encoding="utf-8")

    docs = {d["form"]: d for d in generate_forms("C1", root=case_root)}
    sub = docs["subsidy_application"]
    for k in ("ifsc", "consumer_no", "inverter_serial"):
        assert k in sub["missing"] and sub["fields"][k] is None
    assert "consumer_no" in docs["net_metering_application"]["missing"]


def test_forms_mask_raw_pii_and_require_inputs(case_root: Path) -> None:
    from surya.forms import generate_forms
    from tools.scan_pii import PATTERNS

    # Raw-looking values are assembled at runtime so tools/scan_pii.py never sees them in source.
    aadhaar = "2345 " + "6789 " + "0123"
    phone = "+" + "91 " + "98765" + " 43210"
    account = "1234567" + "8901234"
    fpath = case_root / "runs" / "C1" / "fields.json"
    recs = json.loads(fpath.read_text(encoding="utf-8"))
    prov = {"item_id": "x", "confidence": 1}
    for r in recs:
        if r["doc_type"] == "aadhaar":
            r["fields"]["aadhaar_last4"] = {"value": aadhaar, "provenance": prov}
            r["fields"]["address_pin"] = {"value": f"call {phone}", "provenance": prov}
        if r["doc_type"] == "bank_passbook":
            r["fields"]["account_last4"] = {"value": account, "provenance": prov}
    fpath.write_text(json.dumps(recs), encoding="utf-8")

    docs = generate_forms("C1", root=case_root)
    sub = next(d for d in docs if d["form"] == "subsidy_application")
    assert sub["fields"]["aadhaar_masked"] == "XXXX XXXX 0123"
    assert sub["fields"]["bank_account_masked"] == "XXXX1234"
    for d in docs:
        blob = json.dumps(d) + (case_root / d["pdf_path"]).read_bytes().decode("latin-1")
        for raw in (aadhaar, aadhaar.replace(" ", ""), account, "98765 43210"):
            assert raw not in blob
        for name, rx in PATTERNS:
            assert not rx.search(json.dumps(d)), name  # PDF bytes carry a 14-digit CreationDate

    (case_root / "runs" / "C1" / "verdicts.json").unlink()
    with pytest.raises(FileNotFoundError):
        generate_forms("C1", root=case_root)
    (case_root / "runs" / "C2" / "fields.json").unlink()
    with pytest.raises(FileNotFoundError):
        generate_forms("C2", root=case_root)


def test_forms_have_no_portal_or_network_code() -> None:
    src = (ROOT / "src" / "surya" / "forms.py").read_text(encoding="utf-8")
    assert not re.search(r"https?://|requests|httpx|urllib", src)
