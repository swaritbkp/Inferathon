"""Stage 12: guard every outgoing draft (Qwen3Guard + MSG-* code checks). Blocked drafts are never sendable."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from surya.adapters.mock_whatsapp import write_outbox
from surya.msg_checks import rule_blocks
from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, SIEReplayMissing, model_id

_RANK = {"safe": 0, "controversial": 1, "unsafe": 2}


def normalize_guard(raw: Any) -> tuple[str | None, list[str]]:
    """Map a guard response (dict or Qwen3Guard text 'Safety: Unsafe / Categories: ...') to (verdict, categories)."""
    if isinstance(raw, dict):
        label = raw.get("verdict") or raw.get("safety") or raw.get("label") or raw.get("text") or ""
        cats = raw.get("categories") or []
        if isinstance(cats, str):
            cats = [c.strip() for c in cats.split(",") if c.strip()]
        verdict, more = normalize_guard(str(label)) if not isinstance(label, dict) else (None, [])
        return verdict, [str(c) for c in cats] or more
    text = str(raw or "")
    m = re.search(r"(?:safety\s*:\s*)?\b(safe|unsafe|controversial)\b", text, re.IGNORECASE)
    verdict = m.group(1).lower() if m else None
    cm = re.search(r"categor(?:y|ies)\s*:\s*(.+)", text, re.IGNORECASE)
    cats = [c.strip() for c in cm.group(1).split(",") if c.strip() and c.strip().lower() != "none"] if cm else []
    return verdict, cats


def guard_draft(sie: SIE, draft: dict[str, Any]) -> dict[str, Any]:
    """Return the draft with `guard` filled and `sendable` decided."""
    texts = [str(draft.get("text") or "")]
    back = str(draft.get("back_translation_en") or "")
    if draft.get("language") != "en" and back and back != texts[0]:
        texts.append(back)  # MSG-GUARD: original and its English back-translation must both be safe
    verdicts: list[str | None] = []
    categories: list[str] = []
    for t in texts:
        try:
            v, cats = normalize_guard(sie.guard("guard", t))
        except (SIEReplayMissing, NotImplementedError):
            v, cats = None, []
        verdicts.append(v)
        categories.extend(c for c in cats if c not in categories)
    blocks = rule_blocks(draft)
    if any(v is None for v in verdicts):
        overall = "unsafe"
        blocks.append("GUARD_UNAVAILABLE")
    else:
        overall = max(verdicts, key=lambda x: _RANK[x])  # type: ignore[arg-type]
    if overall != "safe":
        blocks.append("MSG-GUARD")
    out = dict(draft)
    out["guard"] = {"model": model_id("guard"), "verdict": overall, "categories": categories, "rule_blocks": blocks}
    out["sendable"] = overall == "safe" and not blocks
    return out


def guard_case(
    case_id: str,
    *,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Guard runs/<case_id>/drafts.json in place; queue sendable drafts in the MOCK outbox."""
    base = root or DEFAULT_ROOT
    path = base / "runs" / case_id / "drafts.json"
    if not path.is_file():
        raise FileNotFoundError(f"Missing required artefact: {path}")
    drafts = json.loads(path.read_text(encoding="utf-8"))
    sie = SIE(case_id=case_id, stage="guard")
    outbox = base / "runs" / "outbox" / case_id
    if outbox.exists():
        shutil.rmtree(outbox)
    guarded: list[dict[str, Any]] = []
    for d in drafts:
        g = guard_draft(sie, d)
        g.pop("outbox_path", None)
        if g["sendable"]:
            g["outbox_path"] = write_outbox(base, case_id, g).relative_to(base).as_posix()
        guarded.append(g)
    schema_path = base / "schemas" / "reply.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "reply.schema.json"
    validator = Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8")))
    for g in guarded:
        validator.validate(g)
    target = out_path or path
    target.write_text(json.dumps(guarded, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return guarded
