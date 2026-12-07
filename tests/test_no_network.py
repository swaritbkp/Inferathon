"""Fails if any module other than sie_client.py (and optional llm_client.py) imports a network client or the SIE SDK."""
import pathlib
import re

ALLOWED = {"sie_client.py", "llm_client.py"}
BANNED = re.compile(r"^\s*(import|from)\s+(requests|httpx|urllib3|aiohttp|sie_sdk|twilio|smtplib)\b", re.MULTILINE)
PORTALS = re.compile(r"pmsuryaghar\.gov\.in|solarrooftop\.gov\.in|pspcl\.in|api\.whatsapp|graph\.facebook", re.IGNORECASE)


def test_only_sie_client_talks_to_network():
    src = pathlib.Path(__file__).resolve().parents[1] / "src" / "surya"
    bad = [p.name for p in src.rglob("*.py") if p.name not in ALLOWED and BANNED.search(p.read_text(encoding="utf-8"))]
    assert not bad, f"network/SIE imports outside sie_client.py: {bad}"


def test_no_portal_urls_in_code():
    src = pathlib.Path(__file__).resolve().parents[1] / "src" / "surya"
    bad = [p.name for p in src.rglob("*.py") if PORTALS.search(p.read_text(encoding="utf-8"))]
    assert not bad, f"portal or messaging URLs in code (rules/no-live-submission.md): {bad}"
