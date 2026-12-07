"""T18: money and bank-detail changes wait in an approval queue; decisions are recorded and re-checked."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]


def _approvals(root: Path, cid: str) -> dict[str, dict[str, Any]]:
    data = json.loads((root / "runs" / cid / "approvals.json").read_text(encoding="utf-8"))
    return {a["approval_id"]: a for a in data}


def _readiness(root: Path, cid: str) -> str:
    from surya.rules import compute_case_readiness

    v = json.loads((root / "runs" / cid / "verdicts.json").read_text(encoding="utf-8"))
    return compute_case_readiness(cid, v, root=root)


def _subsidy_account(root: Path, cid: str) -> str:
    doc = json.loads((root / "runs" / cid / "forms" / "subsidy_application.json").read_text(encoding="utf-8"))
    return doc["fields"]["bank_account_masked"]


def test_queue_per_demo_case(case_root: Path) -> None:
    validator = Draft202012Validator(json.loads((ROOT / "schemas" / "approval.schema.json").read_text(encoding="utf-8")))
    expected = {
        "C1": {"C1-A-balance-payment"},
        "C2": {"C2-A-balance-payment"},
        "C3": set(),
        "C4": set(),
        "C5": {"C5-A-bank-change", "C5-A-balance-payment"},
    }
    for cid, ids in expected.items():
        items = _approvals(case_root, cid)
        assert set(items) == ids, cid
        for a in items.values():
            validator.validate(a)
            assert a["status"] == "pending" and a["decided_at"] is None
    bal = _approvals(case_root, "C1")["C1-A-balance-payment"]
    assert bal["kind"] == "money" and bal["amount_inr"] is None and bal["fraud_flag"] is False
    bank = _approvals(case_root, "C5")["C5-A-bank-change"]
    assert bank["kind"] == "bank_change" and bank["fraud_flag"] is True
    assert "XXXX8831" in bank["summary"] and "XXXX9942" in bank["summary"]
    assert not re.search(r"\d{9,}", json.dumps(bank))


def test_cli_approve_bank_change_rechecks_case(case_root: Path) -> None:
    from surya import cli

    assert _readiness(case_root, "C5") == "hold_money"
    res = CliRunner().invoke(cli.app, ["approve", "C5", "C5-A-bank-change"])
    assert res.exit_code == 0, res.output
    assert "approved" in res.output and "readiness=ready_for_inspection" in res.output
    item = _approvals(case_root, "C5")["C5-A-bank-change"]
    assert item["status"] == "approved" and item["decided_at"]
    assert _subsidy_account(case_root, "C5") == "XXXX9942"
    drafts = json.loads((case_root / "runs" / "C5" / "drafts.json").read_text(encoding="utf-8"))
    assert drafts and all(d["sendable"] for d in drafts)

    from surya.pipeline import run_case

    run_case("C5", root=case_root)  # a full rerun keeps the installer's decision
    assert _approvals(case_root, "C5")["C5-A-bank-change"]["status"] == "approved"
    assert _readiness(case_root, "C5") == "ready_for_inspection"


def test_reject_bank_change_keeps_original_account(case_root: Path) -> None:
    from surya.approvals import record_decision
    from surya.pipeline import recheck_after_decision

    record_decision("C5", "C5-A-bank-change", approve=False, root=case_root)
    recheck_after_decision("C5", root=case_root)
    assert _approvals(case_root, "C5")["C5-A-bank-change"]["status"] == "rejected"
    assert _subsidy_account(case_root, "C5") == "XXXX8831"
    v = {x["rule_id"]: x for x in json.loads((case_root / "runs" / "C5" / "verdicts.json").read_text(encoding="utf-8"))}
    assert (v["DOC-BANK-CHANGE"]["status"], v["DOC-BANK-CHANGE"]["reason_code"]) == ("pass", "BANK_CHANGE_REJECTED")


def test_fraud_flagged_money_cannot_be_approved(case_root: Path) -> None:
    from surya import cli
    from surya.approvals import record_decision
    from surya.pipeline import run_case

    run_case("E10", root=case_root)
    items = _approvals(case_root, "E10")
    assert items["E10-A-payment-bait"]["fraud_flag"] is True and items["E10-A-payment-bait"]["kind"] == "money"
    res = CliRunner().invoke(cli.app, ["approve", "E10", "E10-A-payment-bait"])
    assert res.exit_code == 1 and "fraud" in res.output
    assert _approvals(case_root, "E10")["E10-A-payment-bait"]["status"] == "pending"
    record_decision("E10", "E10-A-payment-bait", approve=False, root=case_root)
    assert _approvals(case_root, "E10")["E10-A-payment-bait"]["status"] == "rejected"


def test_balance_payment_amount_and_single_decision(case_root: Path) -> None:
    from surya.approvals import record_decision

    item = record_decision("C1", "C1-A-balance-payment", approve=True, amount_inr=25000, root=case_root)
    assert item["amount_inr"] == 25000.0 and item["status"] == "approved"
    with pytest.raises(ValueError):
        record_decision("C1", "C1-A-balance-payment", approve=False, root=case_root)
    with pytest.raises(KeyError):
        record_decision("C1", "C1-A-nope", approve=True, root=case_root)
