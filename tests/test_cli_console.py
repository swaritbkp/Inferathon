"""The CLI must not crash printing ≥, ₹ or Hindi to a cp1252 Windows pipe."""
from __future__ import annotations

import io
import sys

from surya import cli


def test_utf8_console_reconfigures_cp1252_streams(monkeypatch) -> None:
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    err = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    cli._utf8_console()
    print("≥ 90% · ₹ · नमस्ते", file=out)
    out.flush()
    assert "≥".encode() in out.buffer.getvalue()
    assert err.encoding.lower().replace("-", "") == "utf8"
