"""Stage 13: approval queue. Money and bank-detail changes wait for the installer (rules/safety.md #2, #3).

Queue items are rebuilt from verdicts on every run; decisions already recorded by the installer are kept.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from surya.sie_client import ROOT as DEFAULT_ROOT

IST = timezone(timedelta(hours=5, minutes=30))
_INSTALL_RULE_PREFIXES = ("PH-", "MOD-")
_OPEN = {"ask", "hold", "hold_money", "fail", "needs_human"}


def _load_list(path: Path, *, required: bool = False) -> list[dict[str, Any]]:
    if not path.is_file():
        if required:
            raise FileNotFoundError(f"Missing required artefact: {path}")
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TypeError(f"Expected JSON list in {path}")
    return data


def _bank_accounts(fields: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for rec in fields:
        if rec.get("doc_type") not in ("bank_passbook", "cancelled_cheque"):
            continue
        f = (rec.get("fields") or {}).get("account_last4") or {}
        digits = "".join(ch for ch in str(f.get("normalized") or f.get("value") or "") if ch.isdigit())
        if len(digits) >= 4 and f"XXXX{digits[-4:]}" not in out:
            out.append(f"XXXX{digits[-4:]}")
    return out


def build_queue(case_id: str, verdicts: list[dict[str, Any]], fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pending approval items implied by the current verdicts (no decisions applied)."""
    by_id = {str(v.get("rule_id")): v for v in verdicts}
    queue: list[dict[str, Any]] = []
    bank = by_id.get("DOC-BANK-CHANGE") or {}
    if bank.get("reason_code") == "PAYMENT_BAIT_DETECTED":
        queue.append({
            "approval_id": f"{case_id}-A-payment-bait",
            "kind": "money",
            "summary": "Customer offers cash / asks to use any bank account for the subsidy. Do not agree in chat.",
            "amount_inr": None,
            "reason": f"DOC-BANK-CHANGE {bank.get('status')}: {bank.get('explanation_en')} Possible fraud (rules/safety.md #3).",
            "rule_id": "DOC-BANK-CHANGE",
            "evidence": list(bank.get("evidence") or []),
            "fraud_flag": True,
            "status": "pending",
            "decided_at": None,
        })
    elif bank.get("status") == "hold_money" or bank.get("reason_code") in ("BANK_CHANGE_APPROVED", "BANK_CHANGE_REJECTED"):
        accts = _bank_accounts(fields)
        change = f" ({accts[0]} -> {accts[-1]})" if len(accts) > 1 else ""
        queue.append({
            "approval_id": f"{case_id}-A-bank-change",
            "kind": "bank_change",
            "summary": f"Customer sent a different bank account for the subsidy{change}. Confirm by phone before approving.",
            "amount_inr": None,
            "reason": f"DOC-BANK-CHANGE: {bank.get('explanation_en')} Always held and flagged (rules/safety.md #3).",
            "rule_id": "DOC-BANK-CHANGE",
            "evidence": list(bank.get("evidence") or []),
            "fraud_flag": True,
            "status": "pending",
            "decided_at": None,
        })
    install_rules = [v for v in verdicts if str(v.get("rule_id", "")).startswith(_INSTALL_RULE_PREFIXES)]
    if install_rules and not any(v.get("status") in _OPEN for v in install_rules):
        queue.append({
            "approval_id": f"{case_id}-A-balance-payment",
            "kind": "money",
            "summary": "Send the balance-payment request to the customer. Installer enters the amount; nothing is sent automatically.",
            "amount_inr": None,
            "reason": "Installation verified (all PH-* and MOD-* checks pass). Money never moves without the installer (rules/safety.md #2).",
            "rule_id": None,
            "evidence": [],
            "fraud_flag": False,
            "status": "pending",
            "decided_at": None,
        })
    return queue


def _validate_and_write(items: list[dict[str, Any]], path: Path, root: Path) -> None:
    schema_path = root / "schemas" / "approval.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "approval.schema.json"
    validator = Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8")))
    for it in items:
        validator.validate(it)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def approvals_case(case_id: str, *, root: Path | None = None) -> list[dict[str, Any]]:
    """Rebuild runs/<case_id>/approvals.json, keeping every decision the installer already recorded."""
    base = root or DEFAULT_ROOT
    runs = base / "runs" / case_id
    verdicts = _load_list(runs / "verdicts.json", required=True)
    fields = _load_list(runs / "fields.json")
    previous = {str(a.get("approval_id")): a for a in _load_list(runs / "approvals.json")}
    queue = build_queue(case_id, verdicts, fields)
    merged: list[dict[str, Any]] = []
    for item in queue:
        old = previous.pop(item["approval_id"], None)
        if old and old.get("status") in ("approved", "rejected"):
            item.update(status=old["status"], decided_at=old.get("decided_at"), amount_inr=old.get("amount_inr"))
        merged.append(item)
    merged.extend(a for a in previous.values() if a.get("status") in ("approved", "rejected"))  # audit trail
    _validate_and_write(merged, runs / "approvals.json", base)
    return merged


def record_decision(
    case_id: str,
    approval_id: str,
    *,
    approve: bool,
    amount_inr: float | None = None,
    root: Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Record the installer's approve/reject on one queue item (the only way an item leaves `pending`)."""
    base = root or DEFAULT_ROOT
    path = base / "runs" / case_id / "approvals.json"
    items = _load_list(path, required=True)
    item = next((a for a in items if a.get("approval_id") == approval_id), None)
    if item is None:
        raise KeyError(f"No approval {approval_id!r} in {path}")
    if item.get("status") != "pending":
        raise ValueError(f"Approval {approval_id!r} already {item.get('status')}")
    if approve and item.get("kind") == "money" and item.get("fraud_flag"):
        raise ValueError(f"{approval_id!r} is flagged as possible fraud and cannot be approved; reject it and call the customer.")
    item["status"] = "approved" if approve else "rejected"
    item["decided_at"] = (now or datetime.now(IST)).isoformat(timespec="seconds")
    if amount_inr is not None:
        item["amount_inr"] = float(amount_inr)
    _validate_and_write(items, path, base)
    return item
