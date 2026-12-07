"""Code checks for outgoing messages (rules/claims/messages.yaml MSG-NO-PII, MSG-NO-PROMISE, MSG-LANGUAGE).

Shared by the guard stage (per draft) and the rules engine (per case), so both always agree.
"""
from __future__ import annotations

import re
from typing import Any

from surya.redact import _apply_safety_net
from surya.translate import detect_language

_OTP_DIGITS_RE = re.compile(r"\b(?:otp|ओटीपी)\D{0,12}\d{4,8}\b", re.IGNORECASE)
_MONEY_RE = re.compile(r"(?:₹|\brs\.?|\binr\b|रुपये|रुपए)\s?\d[\d,]*", re.IGNORECASE)
_PROMISE_RE = re.compile(
    r"(?:subsidy|सब्सिडी|payout|payment|पैसा|पैसे|amount|राशि)[^.।]{0,60}?"
    r"(?:guarantee\w*|पक्का|tomorrow|कल तक|\bkal\b|within\s+\d+|in\s+\d+\s+days|\d+\s*(?:days?|din|दिन))",
    re.IGNORECASE,
)


def pii_hits(text: str) -> int:
    _, _, hits = _apply_safety_net(text)
    return hits + len(_OTP_DIGITS_RE.findall(text))


def has_promise(text: str) -> bool:
    return bool(_MONEY_RE.search(text) or _PROMISE_RE.search(text))


def language_ok(text: str, language: str) -> bool:
    detected, _ = detect_language(text)
    if language == "hi":
        return detected in ("hi", "mixed")
    return detected == language


def rule_blocks(draft: dict[str, Any]) -> list[str]:
    """MSG-* code rules this draft breaks (guard model verdict handled separately)."""
    text = str(draft.get("text") or "")
    back = str(draft.get("back_translation_en") or "")
    blocks: list[str] = []
    if pii_hits(text) or pii_hits(back):
        blocks.append("MSG-NO-PII")
    if has_promise(text) or has_promise(back):
        blocks.append("MSG-NO-PROMISE")
    if not language_ok(text, str(draft.get("language") or "")):
        blocks.append("MSG-LANGUAGE")
    return blocks
