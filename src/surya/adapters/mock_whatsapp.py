"""MOCK WhatsApp adapter (rules/no-live-submission.md): writes to runs/outbox/, never sends anything."""
from __future__ import annotations

from pathlib import Path
from typing import Any

HEADER = "MOCK — not sent. Synthetic demo message; a person sends it from their own phone after review."


def write_outbox(root: Path, case_id: str, draft: dict[str, Any]) -> Path:
    """Write one guarded, sendable draft to runs/outbox/<case_id>/<reply_id>.txt and return its path."""
    if not draft.get("sendable"):
        raise ValueError(f"Refusing to queue non-sendable draft {draft.get('reply_id')!r}")
    out = root / "runs" / "outbox" / case_id / f"{draft['reply_id']}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    body = f"{HEADER}\nto: {draft['to_role']} ({draft['language']})\n\n{draft['text']}\n"
    out.write_text(body, encoding="utf-8")
    return out
