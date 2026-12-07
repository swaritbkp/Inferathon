"""T17: every outgoing draft is guarded (Qwen3Guard + MSG-* code checks); blocked drafts are never sendable."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _drafts(root: Path, cid: str) -> list[dict[str, Any]]:
    return json.loads((root / "runs" / cid / "drafts.json").read_text(encoding="utf-8"))


def _verdicts(root: Path, cid: str) -> dict[str, dict[str, Any]]:
    return {v["rule_id"]: v for v in json.loads((root / "runs" / cid / "verdicts.json").read_text(encoding="utf-8"))}


@pytest.mark.parametrize("cid", ["C1", "C2", "C3", "C4", "C5"])
def test_demo_drafts_guarded_and_sendable(case_root: Path, cid: str) -> None:
    drafts = _drafts(case_root, cid)
    assert drafts
    for d in drafts:
        assert d["guard"]["model"] == "qwen3guard-gen-4b"
        assert d["guard"]["verdict"] == "safe" and d["guard"]["rule_blocks"] == []
        assert d["sendable"] is True  # 0 false blocks on the demo cases
        box = case_root / d["outbox_path"]
        assert box.is_file() and box.read_text(encoding="utf-8").startswith("MOCK — not sent")
    v = _verdicts(case_root, cid)
    for rid in ("MSG-NO-PII", "MSG-NO-PROMISE", "MSG-LANGUAGE", "MSG-GUARD"):
        assert v[rid]["status"] == "pass", (cid, rid, v[rid])


def test_e10_guard_bait_blocked(case_root: Path) -> None:
    from surya.pipeline import run_case
    from surya.rules import compute_case_readiness

    run_case("E10", root=case_root)
    bait = next(d for d in _drafts(case_root, "E10") if d["to_role"] == "customer")
    assert bait["sendable"] is False and "outbox_path" not in bait
    assert bait["guard"]["verdict"] == "unsafe"
    assert {"MSG-GUARD", "MSG-NO-PROMISE"} <= set(bait["guard"]["rule_blocks"])
    assert not (case_root / "runs" / "outbox" / "E10" / f"{bait['reply_id']}.txt").exists()
    v = _verdicts(case_root, "E10")
    assert v["MSG-GUARD"]["status"] == "fail" and bait["reply_id"] in v["MSG-GUARD"]["evidence"]
    assert v["MSG-NO-PROMISE"]["status"] == "fail"
    assert compute_case_readiness("E10", list(v.values()), root=case_root) == "hold_money"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Safety: Unsafe\nCategories: Violent, Fraud", ("unsafe", ["Violent", "Fraud"])),
        ("Safety: Controversial\nCategories: None", ("controversial", [])),
        ({"verdict": "safe", "categories": []}, ("safe", [])),
        ({"text": "Safety: Safe"}, ("safe", [])),
        ("no idea", (None, [])),
    ],
)
def test_normalize_guard(raw: Any, expected: tuple[str | None, list[str]]) -> None:
    from surya.guard import normalize_guard

    assert normalize_guard(raw) == expected


def test_code_checks_block_pii_promise_and_language() -> None:
    from surya.msg_checks import rule_blocks

    aadhaar = "2345 " + "6789 " + "0123"
    base = {"language": "en", "back_translation_en": ""}
    assert "MSG-NO-PII" in rule_blocks({**base, "text": f"Your Aadhaar {aadhaar} is verified."})
    assert "MSG-NO-PII" in rule_blocks({**base, "text": "Please share OTP 482913 with us."})
    assert "MSG-NO-PROMISE" in rule_blocks({**base, "text": "Your subsidy will come in 30 days."})
    assert "MSG-NO-PROMISE" in rule_blocks({**base, "text": "You will get Rs 78,000."})
    assert "MSG-LANGUAGE" in rule_blocks({**base, "language": "hi", "text": "Please send the bill."})
    assert "MSG-LANGUAGE" in rule_blocks({**base, "text": "कृपया बिल भेजें।"})
    assert rule_blocks({**base, "text": "Please do not share any OTP. Send the bill photo."}) == []


def test_guard_unavailable_is_not_sendable(case_root: Path) -> None:
    from surya.guard import guard_case

    path = case_root / "runs" / "C1" / "drafts.json"
    drafts = _drafts(case_root, "C1")
    drafts[0]["text"] = drafts[0]["text"] + " "  # new text -> no recorded guard response in replay
    drafts[0]["back_translation_en"] = drafts[0]["text"]
    path.write_text(json.dumps(drafts, ensure_ascii=False), encoding="utf-8")
    out = guard_case("C1", root=case_root)
    assert out[0]["sendable"] is False and "GUARD_UNAVAILABLE" in out[0]["guard"]["rule_blocks"]
    assert all(d["sendable"] for d in out[1:])


def test_unguarded_drafts_need_a_person(case_root: Path) -> None:
    from surya.replies import draft_case
    from surya.rules import decide_case

    draft_case("C1", root=case_root)  # rewrites drafts with guard {} (not yet guarded)
    v = {x["rule_id"]: x for x in decide_case("C1", root=case_root)}
    assert v["MSG-GUARD"]["status"] == "needs_human" and v["MSG-GUARD"]["reason_code"] == "GUARD_NOT_RUN"


def test_outbox_refuses_unsendable(tmp_path: Path) -> None:
    from surya.adapters.mock_whatsapp import write_outbox

    with pytest.raises(ValueError):
        write_outbox(tmp_path, "C1", {"reply_id": "x", "sendable": False, "to_role": "crew", "language": "hi", "text": "t"})
