"""T16: replies drafted from structured asks, in the recipient's language, with back-translation check."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def _drafts(root: Path, cid: str) -> list[dict[str, Any]]:
    return json.loads((root / "runs" / cid / "drafts.json").read_text(encoding="utf-8"))


def _expected_replies(cid: str) -> list[dict[str, str]]:
    raw = yaml.safe_load((ROOT / "data" / "cases" / cid / "case.yaml").read_text(encoding="utf-8"))
    return raw.get("expected", {}).get("replies", [])


@pytest.mark.parametrize("cid", ["C1", "C2", "C3", "C4", "C5"])
def test_demo_cases_get_expected_replies(case_root: Path, cid: str) -> None:
    from surya.replies import ASK_CATALOGUE, draft_case

    drafts = draft_case(cid, root=case_root)  # stage-11 output, before the T17 guard stage
    assert drafts == _drafts(case_root, cid)
    validator = Draft202012Validator(json.loads((ROOT / "schemas" / "reply.schema.json").read_text(encoding="utf-8")))
    for d in drafts:
        validator.validate(d)
        assert d["sendable"] is False and d["guard"] == {}  # nothing is sendable before the guard stage
        assert 1 <= len(d["asks"]) <= 3
        for a in d["asks"]:
            assert a["rule_id"] in ASK_CATALOGUE or a["rule_id"].startswith("STATUS-")
        if d["language"] == "hi":
            assert DEVANAGARI.search(d["text"])
        else:
            assert not DEVANAGARI.search(d["text"])
        assert d["back_translation_en"] and not DEVANAGARI.search(d["back_translation_en"])
    got = {(d["to_role"], d["language"]) for d in drafts}
    for exp in _expected_replies(cid):
        assert (exp["to_role"], exp["language"]) in got, (cid, exp, got)


def test_asks_follow_verdicts(case_root: Path) -> None:
    asks = {cid: {(d["to_role"], a["rule_id"]) for d in _drafts(case_root, cid) for a in d["asks"]}
            for cid in ("C1", "C3", "C4", "C5")}
    assert asks["C1"] == {("customer", "STATUS-READY"), ("crew", "STATUS-READY")}
    assert ("crew", "PH-INVERTER-SERIAL") in asks["C3"]
    assert ("customer", "DOC-CONSUMER-NO") in asks["C4"] and ("crew", "MOD-ALMM") in asks["C4"]
    assert ("customer", "DOC-BANK-CHANGE") in asks["C5"]
    c3_crew = next(d for d in _drafts(case_root, "C3") if d["to_role"] == "crew")
    assert "inverter" in c3_crew["back_translation_en"].lower()


@pytest.mark.parametrize("cid,role", [("E8", "customer"), ("E11", "crew")])
def test_hinglish_writer_gets_hindi_reply(case_root: Path, cid: str, role: str) -> None:
    """E8 writes Roman Hindi, E11 speaks Hindi with English trade words: both are answered in Hindi only."""
    from surya.pipeline import run_case

    run_case(cid, root=case_root)
    mine = [d for d in _drafts(case_root, cid) if d["to_role"] == role]
    assert mine and {d["language"] for d in mine} == {"hi"}
    assert all(DEVANAGARI.search(d["text"]) for d in mine)
    assert all(not any(a["rule_id"] == "ASK-PATH" for a in d["asks"]) for d in mine)  # understood, nothing to re-ask
    assert all(any(a["rule_id"] == "STATUS-READY" for a in d["asks"]) for d in mine)  # case is ready


class _FakeSIE:
    """Generates text that drops the ask, so the back-translation check must reject it."""

    def __init__(self) -> None:
        self.generate_calls = 0

    def generate(self, key: str, prompt: str, max_new_tokens: int = 0, temperature: float = 0.0) -> str:
        self.generate_calls += 1
        return "नमस्ते जी, आपकी सब्सिडी जल्दी आएगी। धन्यवाद"

    def translate(self, key: str, text: str, target: str) -> dict[str, str]:
        return {"translation": "Hello ji, your subsidy will come soon. Thanks"}


def test_dropped_ask_regenerates_once_then_uses_template() -> None:
    from surya.replies import ASK_CATALOGUE, draft_message, template_text

    rid = "PH-INVERTER-SERIAL"
    _, en, hi, _ = ASK_CATALOGUE[rid]
    asks = [{"rule_id": rid, "ask_en": en, "ask_hi": hi}]
    fake = _FakeSIE()
    text, back, how = draft_message(fake, "crew", "hi", asks, "")  # type: ignore[arg-type]
    assert fake.generate_calls == 2
    assert how == "template" and text == template_text(asks, "hi") and hi in text
    assert "serial" in back.lower()


def test_more_than_three_asks_split_into_messages(case_root: Path) -> None:
    from surya.replies import draft_case

    vpath = case_root / "runs" / "C1" / "verdicts.json"
    verdicts = json.loads(vpath.read_text(encoding="utf-8"))
    crew_rules = {"PH-GEO-OVERLAY", "PH-ALL-MODULES", "PH-INVERTER-SERIAL", "PH-BLUR"}
    for v in verdicts:
        if v["rule_id"] in crew_rules:
            v["status"] = "ask"
    vpath.write_text(json.dumps(verdicts), encoding="utf-8")
    crew = [d for d in draft_case("C1", root=case_root) if d["to_role"] == "crew"]
    assert [len(d["asks"]) for d in crew] == [3, 1]
    assert {a["rule_id"] for d in crew for a in d["asks"]} == crew_rules


def test_recipient_language_rules() -> None:
    from surya.replies import recipient_languages

    items = [
        {"item_id": "a", "role": "customer", "sent_at": "2026-12-01T10:00"},
        {"item_id": "b", "role": "customer", "sent_at": "2026-12-01T11:00"},
        {"item_id": "c", "role": "crew", "sent_at": "2026-12-01T11:00"},
    ]
    tr = [
        {"item_id": "a", "language": "hi", "language_conf": 0.9},
        {"item_id": "b", "language": "unknown", "language_conf": 0.3},
        {"item_id": "c", "language": "pa", "language_conf": 0.95},
    ]
    langs = recipient_languages(items, tr, 0.7)
    assert langs == {"customer": ["hi", "en"], "crew": ["hi", "en"]}
    # A single low-confidence Hindi message: best guess hi, plus English (rules/safety.md #6).
    one = recipient_languages(items[2:], [{"item_id": "c", "language": "hi", "language_conf": 0.65}], 0.7)
    assert one == {"crew": ["hi", "en"]}
    eng = recipient_languages(items[2:], [{"item_id": "c", "language": "unknown", "language_conf": 0.2}], 0.7)
    assert eng == {"crew": ["en"]}
    # Hinglish (Devanagari + English trade words, tagged 'mixed') gets Hindi, not English (rules/safety.md #6).
    mix = recipient_languages(items[2:], [{"item_id": "c", "language": "mixed", "language_conf": 0.85}], 0.7)
    assert mix == {"crew": ["hi"]}
    low_mix = recipient_languages(items[2:], [{"item_id": "c", "language": "mixed", "language_conf": 0.5}], 0.7)
    assert low_mix == {"crew": ["hi", "en"]}


def test_drafts_carry_no_pii(case_root: Path) -> None:
    from tools.scan_pii import PATTERNS

    for cid in ("C1", "C2", "C3", "C4", "C5"):
        blob = json.dumps(_drafts(case_root, cid), ensure_ascii=False)
        for name, rx in PATTERNS:
            assert not rx.search(blob), (cid, name)
