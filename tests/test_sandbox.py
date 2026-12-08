"""Offline tests for the sandbox upload app (sandbox/app.py). Replay only: no test reaches SIE."""
from __future__ import annotations

import base64
import json
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("multipart")
from fastapi.testclient import TestClient

import sandbox.app as sbx

ROOT = Path(__file__).resolve().parents[1]
FAKE_KEY = "sk-sandbox-test-not-a-real-key"
B64_KEYS = ("form_pdf_b64", "net_metering_pdf_b64")


@pytest.fixture(autouse=True)
def _offline(monkeypatch: pytest.MonkeyPatch) -> None:
    # sandbox/app.py loads .env; tests must never see a real key or hit the network.
    monkeypatch.delenv("SIE_API_KEY", raising=False)
    monkeypatch.delenv("SANDBOX_PASSCODE", raising=False)
    monkeypatch.delenv("MAX_DAILY_LIVE_RUNS", raising=False)
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sbx, "_LIVE_RUNS", {})


@pytest.fixture
def client() -> TestClient:
    return TestClient(sbx.app, raise_server_exceptions=False)


@pytest.fixture
def temp_dirs(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Record every TemporaryDirectory the app opens, so tests can prove it is gone afterwards."""
    seen: list[Path] = []
    real = tempfile.TemporaryDirectory

    def spy(*a, **kw):
        t = real(*a, **kw)
        seen.append(Path(t.name))
        return t

    monkeypatch.setattr(sbx.tempfile, "TemporaryDirectory", spy)
    return seen


def _text_without_pdfs(body: dict) -> str:
    return json.dumps({k: v for k, v in body.items() if k not in B64_KEYS}, ensure_ascii=False)


def test_index_health_and_samples(client: TestClient) -> None:
    assert "Run 15-Model SIE Pipeline" in client.get("/").text
    h = client.get("/api/health").json()
    assert h == {**h, "status": "ok", "default_mode": "replay", "passcode_required": False, "live_available": False}
    assert [s["id"] for s in client.get("/api/samples").json()] == ["C1", "C4", "C5"]


def test_rejects_empty_request(client: TestClient, temp_dirs: list[Path]) -> None:
    r = client.post("/api/analyze", data={"mode": "replay"})
    assert r.status_code == 400
    assert all(not p.exists() for p in temp_dirs)


def test_rejects_disallowed_extension(client: TestClient) -> None:
    r = client.post("/api/analyze", data={"mode": "replay"}, files={"bill": ("bill.exe", b"MZ...", "application/octet-stream")})
    assert r.status_code == 415
    assert "not allowed" in r.json()["error"]


def test_rejects_oversized_file(client: TestClient) -> None:
    big = b"\xff\xd8" + b"0" * (5 * 1024 * 1024)
    r = client.post("/api/analyze", data={"mode": "replay"}, files={"roof_photo": ("roof.jpg", big, "image/jpeg")})
    assert r.status_code == 413


def test_rejects_unknown_preset_and_bad_number(client: TestClient) -> None:
    assert client.post("/api/analyze", data={"sample_preset": "C9", "mode": "replay"}).status_code == 400
    r = client.post("/api/analyze", data={"sample_preset": "C4", "mode": "replay", "roof_area_sqft": "huge"})
    assert r.status_code == 400


def test_c4_preset_full_payload(client: TestClient, temp_dirs: list[Path], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIE_API_KEY", FAKE_KEY)  # present but unused: mode=replay is explicit
    r = client.post("/api/analyze", data={"sample_preset": "C4", "mode": "replay"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "replay" and body["case_id"] == "C4"
    assert body["readiness"] == "on_hold"
    statuses = {v["rule_id"]: v["status"] for v in body["verdicts"]}
    assert statuses["MOD-ALMM"] == "hold" and statuses["DOC-CONSUMER-NO"] == "hold"
    assert all(v["source_url"] for v in body["verdicts"])
    # Real call log rows with timestamps, and totals that add up.
    tel = body["telemetry"]
    assert tel and len(tel) == body["totals"]["calls"]
    assert all(t["ts"] and t["model_id"] and t["stage"] for t in tel)
    assert {"classify", "ocr", "guard"} <= {t["stage"] for t in tel}
    assert body["totals"]["cost_inr"] == pytest.approx(body["totals"]["cost_usd"] * 85, abs=1e-3)
    # MOCK form PDF + quote + auto-rescue.
    pdf = base64.b64decode(body["form_pdf_b64"])
    assert pdf.startswith(b"%PDF") and len(pdf) > 1000
    assert base64.b64decode(body["net_metering_pdf_b64"]).startswith(b"%PDF")
    assert "MOCK" in body["quote_html"] and "₹" in body["quote_html"]
    assert body["design"]["module"]["replaced_query"] == "SOLARX SX-M550-MONO"
    assert body["design"]["module"]["ref_id"]
    langs = {d["language"] for d in body["replies"]}
    assert "hi" in langs and all(d["guard"] for d in body["replies"])
    # Redacted: no full name, no secret, Aadhaar last 4 only.
    text = _text_without_pdfs(body)
    assert "Sunita Devi Verma" not in text
    assert FAKE_KEY not in text
    assert body["fields"]["aadhaar_masked"].startswith("XXXX")
    assert all(not p.exists() for p in temp_dirs) and temp_dirs


def test_custom_upload_runs_and_temp_is_wiped(client: TestClient, temp_dirs: list[Path]) -> None:
    img = (ROOT / "data" / "cases" / "C4" / "whatsapp" / "IMG-0003.jpg").read_bytes()  # synthetic roof photo
    r = client.post("/api/analyze", data={"mode": "replay"}, files={"roof_photo": ("my_roof.jpg", img, "image/jpeg")})
    assert r.status_code == 200, r.text  # a synthetic photo with recorded SIE responses replays end to end
    body = r.json()
    assert body["case_id"] == "SBX" and body["readiness"] and body["telemetry"]
    assert base64.b64decode(body["form_pdf_b64"]).startswith(b"%PDF")
    assert len(temp_dirs) == 1 and not temp_dirs[0].exists()


def test_temp_is_wiped_when_pipeline_raises(client: TestClient, temp_dirs: list[Path],
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a, **_kw):
        raise ValueError("forced failure")

    monkeypatch.setattr(sbx, "run_case", boom)
    r = client.post("/api/analyze", data={"sample_preset": "C1", "mode": "replay"})
    assert r.status_code == 422
    assert len(temp_dirs) == 1 and not temp_dirs[0].exists()
    # Module globals restored for the next run.
    assert sbx.sie_client.LOG_ROOT is None


def test_live_mode_needs_key(client: TestClient) -> None:
    r = client.post("/api/analyze", data={"sample_preset": "C4", "mode": "live"})
    assert r.status_code == 400 and r.json()["suggest_mode"] == "replay"


def test_daily_live_cap(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIE_API_KEY", FAKE_KEY)
    monkeypatch.setenv("MAX_DAILY_LIVE_RUNS", "2")
    h = client.get("/api/health").json()
    assert h["default_mode"] == "live" and h["daily_live_remaining"] == 2
    monkeypatch.setattr(sbx, "_LIVE_RUNS", {sbx.date.today().isoformat(): 2})
    h = client.get("/api/health").json()
    assert h["default_mode"] == "replay" and h["daily_live_remaining"] == 0
    r = client.post("/api/analyze", data={"sample_preset": "C4", "mode": "live"})
    assert r.status_code == 429 and r.json()["suggest_mode"] == "replay"
    assert FAKE_KEY not in r.text


def test_passcode_enforced_only_when_set(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert client.post("/api/analyze", data={"mode": "replay"}).status_code == 400  # unset: no passcode check
    monkeypatch.setenv("SANDBOX_PASSCODE", "letmein")
    assert client.get("/api/health").json()["passcode_required"] is True
    assert client.post("/api/analyze", data={"mode": "replay"}).status_code == 401
    assert client.post("/api/analyze", data={"mode": "replay", "passcode": "nope"}).status_code == 401
    r = client.post("/api/analyze", data={"mode": "replay", "passcode": "letmein"})
    assert r.status_code == 400  # past the passcode, stopped by the empty-request check


def test_sandbox_has_no_network_imports() -> None:
    src = (ROOT / "sandbox" / "app.py").read_text(encoding="utf-8")
    for banned in ("import requests", "import httpx", "import urllib3", "import aiohttp", "sie_sdk"):
        assert banned not in src
