"""Ingest exported WhatsApp chat folders into validated runs/<case_id>/items.json."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from surya.sie_client import ROOT as DEFAULT_ROOT

VALID_ROLES = {"customer", "crew", "office", "unknown"}

KIND_BY_EXT = {
    ".jpg": "image",
    ".jpeg": "image",
    ".png": "image",
    ".webp": "image",
    ".pdf": "pdf",
    ".opus": "audio",
    ".ogg": "audio",
    ".wav": "audio",
    ".mp3": "audio",
    ".m4a": "audio",
}

_ANDROID_RE = re.compile(
    r"^(\d{1,2}/\d{1,2}/\d{2,4}),\s+"
    r"(\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap][Mm])?)\s+-\s+"
    r"([^:]+?):\s*(.*)$"
)
_IOS_RE = re.compile(
    r"^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s+"
    r"(\d{1,2}:\d{2}(?::\d{2})?(?:\s*[APap][Mm])?)\]\s+"
    r"([^:]+?):\s*(.*)$"
)
_SYSTEM_RE = re.compile(
    r"^(?:\d{1,2}/\d{1,2}/\d{2,4},\s+[^-]+-\s+|\[\d{1,2}/\d{1,2}/\d{2,4},\s+[^\]]+\]\s+)"
)
_ATTACHED_ANGLE_RE = re.compile(r"<attached:\s*([^>]+)>", re.IGNORECASE)
_ATTACHED_PAREN_RE = re.compile(r"^(.+?)\s*\(file attached\)\s*$", re.IGNORECASE)


def _clean_line(line: str) -> str:
    return (
        line.replace("\ufeff", "")
        .replace("\u200e", "")
        .replace("\u200f", "")
        .replace("\u202f", " ")
        .replace("\u00a0", " ")
    )


def _parse_header(line: str) -> tuple[str, str, str, str] | None:
    match = _ANDROID_RE.match(line) or _IOS_RE.match(line)
    if not match:
        return None
    date_s, time_s, sender, body = match.groups()
    return date_s.strip(), time_s.strip(), sender.strip(), body


def _parse_sent_at(date_str: str, time_str: str) -> str:
    norm_time = " ".join(time_str.split()).upper()
    date_fmts = ("%d/%m/%y", "%d/%m/%Y")
    time_fmts = ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M:%S %p")
    for dfmt in date_fmts:
        for tfmt in time_fmts:
            try:
                dt = datetime.strptime(f"{date_str} {norm_time}", f"{dfmt} {tfmt}")
                return dt.strftime("%Y-%m-%dT%H:%M:%S+05:30")
            except ValueError:
                continue
    raise ValueError(f"Unrecognized WhatsApp timestamp: {date_str!r} {time_str!r}")


def _load_contacts(whatsapp_dir: Path) -> dict[str, str]:
    contacts_path = whatsapp_dir / "contacts.yaml"
    if not contacts_path.is_file():
        return {}
    raw = yaml.safe_load(contacts_path.read_text(encoding="utf-8")) or {}
    mapping = raw.get("contacts", raw) if isinstance(raw, dict) else {}
    if not isinstance(mapping, dict):
        return {}
    return {
        str(name).strip(): (str(role).strip() if str(role).strip() in VALID_ROLES else "unknown")
        for name, role in mapping.items()
    }


def _extract_attachment(body: str) -> str | None:
    cleaned = _clean_line(body).strip()
    if not cleaned:
        return None
    angle = _ATTACHED_ANGLE_RE.search(cleaned)
    if angle:
        return _clean_line(angle.group(1)).strip()
    first_line = cleaned.splitlines()[0].strip()
    paren = _ATTACHED_PAREN_RE.match(first_line)
    if paren:
        return _clean_line(paren.group(1)).strip()
    return None


def _detect_kind(filename: str) -> str:
    return KIND_BY_EXT.get(Path(filename).suffix.lower(), "text")


def _parse_chat_entries(chat_text: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for raw_line in chat_text.splitlines():
        line = _clean_line(raw_line)
        header = _parse_header(line)
        if header:
            date_s, time_s, sender, body = header
            current = {"date": date_s, "time": time_s, "sender": sender, "body": body}
            entries.append(current)
            continue
        if _SYSTEM_RE.match(line):
            current = None
            continue
        if current is not None and line.strip():
            current["body"] = f"{current['body']}\n{line}".strip()
    return entries


def _build_item(
    case_id: str,
    idx: int,
    raw: dict[str, str],
    contacts: dict[str, str],
    whatsapp_dir: Path,
) -> dict[str, Any]:
    sender = raw["sender"]
    role = contacts.get(sender, "unknown")
    sent_at = _parse_sent_at(raw["date"], raw["time"])
    attachment = _extract_attachment(raw["body"])

    item: dict[str, Any] = {
        "item_id": f"{case_id}-item-{idx:03d}",
        "case_id": case_id,
        "sender": sender,
        "role": role,
        "sent_at": sent_at,
    }
    if attachment:
        att_path = Path(attachment)
        if att_path.is_absolute() or bool(att_path.drive):
            raise ValueError(f"Attachment path must be relative to whatsapp_dir: {attachment!r}")
        resolved_wa = whatsapp_dir.resolve()
        resolved_media = (whatsapp_dir / att_path).resolve()
        if not resolved_media.is_relative_to(resolved_wa):
            raise ValueError(f"Attachment path escapes whatsapp_dir: {attachment!r}")
        if not resolved_media.is_file():
            raise FileNotFoundError(f"Missing media attachment: {resolved_media}")
        item["kind"] = _detect_kind(attachment)
        item["path"] = attachment
        caption_lines = [ln.strip() for ln in raw["body"].splitlines()[1:] if ln.strip()]
        if caption_lines:
            item["text"] = "\n".join(caption_lines)
    else:
        item["kind"] = "text"
        item["text"] = raw["body"].strip()
    return item


def _validate_items(items: list[dict[str, Any]], root: Path) -> None:
    schema_path = root / "schemas" / "item.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "item.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    for item in items:
        validator.validate(item)


def ingest_case(
    case_id: str,
    whatsapp_dir: Path | None = None,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Parse WhatsApp export for case_id, validate against item.schema.json, and write items.json."""
    base_root = root or DEFAULT_ROOT
    wa_dir = whatsapp_dir or (base_root / "data" / "cases" / case_id / "whatsapp")
    chat_path = wa_dir / "_chat.txt"
    if not chat_path.is_file():
        raise FileNotFoundError(f"Missing WhatsApp chat export: {chat_path}")

    contacts = _load_contacts(wa_dir)
    raw_entries = _parse_chat_entries(chat_path.read_text(encoding="utf-8"))
    items = [_build_item(case_id, idx, entry, contacts, wa_dir) for idx, entry in enumerate(raw_entries, start=1)]
    _validate_items(items, base_root)

    target = out_path or (base_root / "runs" / case_id / "items.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return items
