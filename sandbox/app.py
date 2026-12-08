"""Stateless "Try Your Own Case" sandbox: upload files (or pick a synthetic sample), run the existing
src/surya/ pipeline in an ephemeral temp root, return everything in one JSON payload.

Nothing is persisted: each request gets its own tempfile.TemporaryDirectory() (inputs, runs/, call log and
the SIE response cache all live there) and it is deleted in `finally:` before the response is returned.
The MOCK PDF form, the quote and the audit JSON travel back base64/inline so the browser builds Blobs.
No network code lives here: every model call goes through surya.sie_client (tests/test_no_network.py).
"""
from __future__ import annotations

import base64
import hmac
import json
import os
import re
import shutil
import tempfile
import threading
from datetime import date
from html import escape
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

from surya import sie_client
from surya.pipeline import run_case
from surya.sie_client import SIEReplayMissing

REPO = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).with_name("static")
load_dotenv(REPO / ".env", override=False)  # local runs only; .env is never baked into the image

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".pdf", ".wav", ".mp3", ".m4a"}
INR_PER_USD = 85
CUSTOM_ID = "SBX"
# Upload slot -> (sender role, sender display name). Order = order in the synthetic WhatsApp trail.
SLOTS: dict[str, tuple[str, str]] = {
    "bill": ("customer", "Customer"),
    "id_doc": ("customer", "Customer"),
    "passbook": ("customer", "Customer"),
    "dcr": ("crew", "Crew"),
    "roof_photo": ("crew", "Crew"),
    "inverter_photo": ("crew", "Crew"),
    "net_meter_photo": ("crew", "Crew"),
    "voice_note": ("crew", "Crew"),
}
SAMPLES: dict[str, dict[str, str]] = {
    "C1": {"title": "Clean, ready", "blurb": "Every document and site photo lines up: ready for DISCOM inspection."},
    "C4": {"title": "Non-ALMM module, auto-rescue",
           "blurb": "SOLARX module is not on the (mock) ALMM list and the meter number was sent as consumer number; "
                    "the designer swaps in an approved module."},
    "C5": {"title": "Mid-claim bank change, money hold",
           "blurb": "Customer asks to pay the subsidy into a new account: held for the installer's approval."},
}

_RUN_LOCK = threading.Lock()  # stages share module globals (LOG_ROOT, CACHE, SIE_MODE): one run at a time
_LIVE_RUNS: dict[str, int] = {}


class SandboxError(Exception):
    def __init__(self, status: int, message: str, **extra: Any):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


def _daily_cap() -> int:
    try:
        return max(0, int(os.getenv("MAX_DAILY_LIVE_RUNS", "40")))
    except ValueError:
        return 40


def _live_remaining() -> int:
    return max(0, _daily_cap() - _LIVE_RUNS.get(date.today().isoformat(), 0))


def _has_key() -> bool:
    return bool(os.getenv("SIE_API_KEY"))


def _default_mode() -> str:
    return "live" if _has_key() and _live_remaining() > 0 else "replay"


app = FastAPI(title="Surya Desk sandbox", docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(SandboxError)
async def _sandbox_error(_: Request, exc: SandboxError) -> JSONResponse:
    return JSONResponse({"error": exc.message, **exc.extra}, status_code=exc.status)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html", media_type="text/html; charset=utf-8")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "default_mode": _default_mode(), "live_available": _has_key(),
            "daily_live_remaining": _live_remaining(), "passcode_required": bool(os.getenv("SANDBOX_PASSCODE")),
            "slots": list(SLOTS), "max_file_mb": MAX_FILE_BYTES // 2**20, "max_total_mb": MAX_TOTAL_BYTES // 2**20}


@app.get("/api/samples")
def samples() -> list[dict[str, Any]]:
    out = []
    for cid, meta in SAMPLES.items():
        case = yaml.safe_load((REPO / "data" / "cases" / cid / "case.yaml").read_text(encoding="utf-8")) or {}
        wa = REPO / "data" / "cases" / cid / "whatsapp"
        files = sorted(p.name for p in wa.iterdir() if p.suffix.lower() not in (".txt", ".yaml"))
        out.append({"id": cid, **meta, "expected": (case.get("expected") or {}).get("readiness"), "files": files})
    return out


# ---------------------------------------------------------------- request parsing
def _check_passcode(given: str | None) -> None:
    want = os.getenv("SANDBOX_PASSCODE")
    if want and not hmac.compare_digest((given or "").encode(), want.encode()):
        raise SandboxError(401, "Passcode required for this sandbox.")


def _pick_mode(requested: str | None) -> str:
    mode = (requested or "").strip().lower() or _default_mode()
    if mode not in ("live", "replay"):
        raise SandboxError(400, "mode must be 'live' or 'replay'.")
    if mode == "live":
        if not _has_key():
            raise SandboxError(400, "Live mode is not configured on this server; use replay.", suggest_mode="replay")
        if _live_remaining() <= 0:
            raise SandboxError(429, "Daily live-run cap reached; replay mode still works.", suggest_mode="replay")
    return mode


async def _read_uploads(form: Any) -> dict[str, tuple[str, bytes]]:
    files: dict[str, tuple[str, bytes]] = {}
    total = 0
    for slot in SLOTS:
        up = form.get(slot)
        if up is None or isinstance(up, str) or not getattr(up, "filename", ""):
            continue
        ext = Path(up.filename).suffix.lower()
        if ext not in ALLOWED_EXT:
            raise SandboxError(415, f"{slot}: file type '{ext or '?'}' not allowed ({', '.join(sorted(ALLOWED_EXT))}).")
        data = await up.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise SandboxError(413, f"{slot}: file is larger than 5 MB.")
        if not data:
            raise SandboxError(400, f"{slot}: file is empty.")
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise SandboxError(413, "Uploads exceed 20 MB in total.")
        files[slot] = (ext, data)
    return files


def _text(form: Any, name: str, limit: int = 500) -> str:
    v = form.get(name)
    return v.strip()[:limit] if isinstance(v, str) else ""


def _num(form: Any, name: str, lo: float, hi: float) -> float | None:
    raw = _text(form, name, 20)
    if not raw:
        return None
    try:
        val = float(raw)
    except ValueError as e:
        raise SandboxError(400, f"{name} must be a number.") from e
    if not lo <= val <= hi:
        raise SandboxError(400, f"{name} must be between {lo:g} and {hi:g}.")
    return val


# ---------------------------------------------------------------- case assembly in the temp root
_STAMP = "08/12/26, {h:02d}:{m:02d}"


def _build_case(root: Path, preset: str | None, uploads: dict[str, tuple[str, bytes]], form: Any) -> str:
    """Write data/cases/<cid>/ (case.yaml + whatsapp/ export) under the temp root; returns the case ID."""
    cid = preset or CUSTOM_ID
    case_dir = root / "data" / "cases" / cid
    wa = case_dir / "whatsapp"
    if preset:
        shutil.copytree(REPO / "data" / "cases" / preset, case_dir)
        contacts = yaml.safe_load((wa / "contacts.yaml").read_text(encoding="utf-8")) or {}
        roles = contacts.get("contacts", {})
        chat = (wa / "_chat.txt").read_text(encoding="utf-8").rstrip("\n").splitlines()
    else:
        wa.mkdir(parents=True)
        (case_dir / "case.yaml").write_text(yaml.safe_dump({"case_id": cid, "synthetic": True}), encoding="utf-8")
        roles, chat = {}, []
    names = {"customer": next((n for n, r in roles.items() if r == "customer"), "Customer"),
             "crew": next((n for n, r in roles.items() if r == "crew"), "Crew")}
    cust = _text(form, "customer_name", 60)
    if cust and not preset:
        names["customer"] = re.sub(r"[^\w .'-]", "", cust).strip() or "Customer"
    roles.setdefault(names["customer"], "customer")
    roles.setdefault(names["crew"], "crew")
    minute = 0

    def add(sender: str, body: str) -> None:
        nonlocal minute
        chat.append(f"{_STAMP.format(h=18 + minute // 60, m=minute % 60)} - {sender}: {body}")
        minute += 1

    for slot, (ext, data) in uploads.items():
        fname = f"UP-{slot}{ext}"
        (wa / fname).write_bytes(data)
        add(names[SLOTS[slot][0]], f"<attached: {fname}>")
    model = _text(form, "module_model", 80)
    if model:
        add(names["crew"], f"Installed panels {model}")
    note = _text(form, "whatsapp_message", 500).replace("\n", " ")
    if note:
        add(names["customer"], note)
    if not chat:
        raise SandboxError(400, "Upload at least one file, add a note, or pick a sample case.")
    (wa / "_chat.txt").write_text("\n".join(chat) + "\n", encoding="utf-8")
    (wa / "contacts.yaml").write_text(yaml.safe_dump({"case_id": cid, "contacts": roles}, allow_unicode=True),
                                      encoding="utf-8")
    # Design brief (what the customer told the installer): preset brief, overridden by the form.
    briefs = yaml.safe_load((REPO / "data" / "design" / "briefs.yaml").read_text(encoding="utf-8")) or {}
    brief = dict(briefs.get(cid) or {"monthly_kwh": 300, "roof_sqft": 400, "tariff_inr_per_kwh": 7.0})
    if (kwh := _num(form, "monthly_units_kwh", 10, 20000)) is not None:
        brief["monthly_kwh"] = kwh
    if (sqft := _num(form, "roof_area_sqft", 50, 50000)) is not None:
        brief["roof_sqft"] = sqft
    (root / "data" / "design").mkdir(parents=True, exist_ok=True)
    (root / "data" / "design" / "briefs.yaml").write_text(yaml.safe_dump({cid: brief}), encoding="utf-8")
    return cid


def _design(cid: str, root: Path, module_model: str) -> dict[str, Any] | None:
    from surya.designer import build_design, case_inputs

    try:
        inputs, bill_fields, module_q = case_inputs(cid, root)
        return build_design(inputs, root=root, module_query=module_model or module_q, case_id=cid,
                            bill_fields=bill_fields)
    except (KeyError, FileNotFoundError, ValueError, SIEReplayMissing, RuntimeError):
        return None


# ---------------------------------------------------------------- response shaping
def _b64(p: Path) -> str | None:
    return base64.b64encode(p.read_bytes()).decode("ascii") if p.is_file() else None


def _telemetry(log: Path) -> list[dict[str, Any]]:
    rows = []
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            rows.append({"ts": r.get("ts", ""), "stage": r["stage"], "model_id": r["model"], "method": r["method"],
                         "latency_ms": r["latency_ms"], "cost_usd": r.get("cost_usd"), "cache_hit": r["cache_hit"],
                         "status": r["status"]})
    return rows


def _quote_html(design: dict[str, Any] | None) -> str | None:
    if not design:
        return None
    opt = next(o for o in design["options"] if o["option_id"] == design["recommended"])
    m = design["module"]
    rows = [("System size", f"{opt['kw']} kW ({opt['panels']} panels)"),
            ("Module", f"{m.get('maker')} {m.get('model_code')} ({m.get('wp')} Wp, ALMM ref {m.get('ref_id')})"),
            ("Inverter", " ".join(str((opt.get("inverter") or {}).get(k) or "") for k in ("maker", "model_code")).strip() or "-"),
            ("Estimated cost", f"₹{opt['gross_cost_inr']:,}"), ("Central subsidy (CFA)", f"₹{opt['cfa_inr']:,}"),
            ("Your cost after subsidy", f"₹{opt['net_cost_inr']:,}"),
            ("Monthly saving", f"₹{opt['monthly_savings_inr']:,}"), ("Payback", f"{opt['payback_years']} years")]
    if m.get("replaced_query"):
        rows.insert(1, ("Module swapped", f"'{m['replaced_query']}' is not on the ALMM list ({m.get('replaced_decision')})"))
    table = "".join(f"<tr><th>{escape(k)}</th><td>{escape(v)}</td></tr>" for k, v in rows)
    texts = "".join(f"<h3>{escape(q['language'].upper())} · guard {escape(str((q.get('guard') or {}).get('verdict')))}"
                    f" · {escape(q.get('status', ''))}</h3><p>{escape(q['text'])}</p>" for q in design.get("quote", []))
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>Surya Desk quote (MOCK)</title><style>"
            "body{font-family:'Segoe UI','Nirmala UI','Noto Sans',system-ui,sans-serif;max-width:720px;margin:32px auto;"
            "color:#13201b}th{text-align:left;padding:6px 12px 6px 0;color:#4b5d55}td{padding:6px 0}"
            ".stamp{border:2px solid #b42318;color:#b42318;display:inline-block;padding:4px 10px;font-weight:700}"
            "</style></head><body><div class='stamp'>MOCK — estimate only, not submitted</div>"
            f"<h1>Rooftop solar estimate · {escape(str(design.get('case_id')))}</h1><table>{table}</table>{texts}"
            "<p><small>Generated by the Surya Desk sandbox. The final quote follows a site survey.</small></p>"
            "</body></html>")


_AADHAAR = re.compile(r"(?<!\d)[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
_PHONE = re.compile(r"\+91[\s-]?\d[\d\s-]{8,12}\d")


def _initials(name: str) -> str:
    return " ".join(f"{p[0]}." for p in name.split() if p)


def _scrub(obj: Any, names: list[str]) -> Any:
    """Mask person names (to initials), Aadhaar-like and +91 numbers in everything except the PDF bytes."""
    s = json.dumps(obj, ensure_ascii=False)
    for n in sorted({n for n in names if n and len(n) > 3}, key=len, reverse=True):
        s = s.replace(n, _initials(n))
    s = _AADHAAR.sub("XXXX XXXX ####", _PHONE.sub("+91 XXXXXXXXXX", s))
    return json.loads(s)


def _payload(cid: str, root: Path, mode: str, out: dict[str, Any], design: dict[str, Any] | None) -> dict[str, Any]:
    rep = out["report"]
    runs = root / "runs" / cid
    tel = _telemetry(runs / "sie_calls.jsonl")
    usd = round(sum(r["cost_usd"] or 0 for r in tel), 6)
    forms = {f["form"]: f for f in rep.get("forms", [])}
    sub = forms.get("subsidy_application") or {}
    names = [str(v) for f in forms.values() for k, v in (f.get("fields") or {}).items() if "name" in k and v]
    redaction = json.loads((runs / "redaction_log.json").read_text(encoding="utf-8")) \
        if (runs / "redaction_log.json").is_file() else []
    body = {
        "case_id": cid, "mode": mode, "readiness": rep["readiness"],
        "verdicts": [{k: v.get(k) for k in ("rule_id", "status", "reason_code", "explanation_en", "source_url",
                                              "official", "confidence")} for v in rep["verdicts"]],
        "matches": [{k: m.get(k) for k in ("kind", "decision", "confidence", "explanation")}
                    for m in rep.get("matches", [])],
        "fields": sub.get("fields", {}), "missing_fields": sub.get("missing", []),
        "redaction": [{"item_id": r["item_id"], "entity_counts": r.get("entity_counts", {})}
                      for r in redaction if r.get("spans")],
        "replies": [{k: d.get(k) for k in ("to_role", "language", "text", "back_translation_en", "sendable",
                                             "drafted_by")} | {"guard": (d.get("guard") or {}).get("verdict")}
                    for d in rep.get("replies", [])],
        "approvals": [{k: a.get(k) for k in ("approval_id", "kind", "status", "summary", "reason", "fraud_flag",
                                               "amount_inr")} for a in rep.get("approvals", [])],
        "design": None if not design else {
            "module": {k: design["module"].get(k) for k in ("maker", "model_code", "wp", "ref_id", "decision", "score",
                                                             "replaced_query", "replaced_decision",
                                                             "replaced_explanation")},
            "recommended": next(({k: o.get(k) for k in ("name", "kw", "panels", "gross_cost_inr", "cfa_inr",
                                                         "net_cost_inr", "monthly_savings_inr", "payback_years")}
                                 for o in design["options"] if o["option_id"] == design["recommended"]), None),
            "quote": [{k: q.get(k) for k in ("language", "text", "status")} | {"guard": (q.get("guard") or {}).get("verdict")}
                      for q in design.get("quote", [])]},
        "telemetry": tel,
        "totals": {"calls": len(tel), "cost_usd": usd, "cost_inr": round(usd * INR_PER_USD, 4),
                   "inr_per_usd": INR_PER_USD, "timings_s": out["timings_s"]},
    }
    body["audit"] = {"case_report": rep, "design": design}
    body = _scrub(body, names)
    body["form_pdf_b64"] = _b64(runs / "forms" / "subsidy_application.pdf")
    body["net_metering_pdf_b64"] = _b64(runs / "forms" / "net_metering_application.pdf")
    body["quote_html"] = _quote_html(design)
    return body


# ---------------------------------------------------------------- the one work endpoint
@app.post("/api/analyze")
async def analyze(request: Request) -> JSONResponse:
    form = await request.form()
    _check_passcode(_text(form, "passcode", 200))
    preset = _text(form, "sample_preset", 10).upper() or None
    if preset and preset not in SAMPLES:
        raise SandboxError(400, f"Unknown sample_preset (choose {', '.join(SAMPLES)}).")
    uploads = await _read_uploads(form)
    mode = _pick_mode(_text(form, "mode", 10))
    module_model = _text(form, "module_model", 80)
    tmp = tempfile.TemporaryDirectory(prefix="surya-sbx-")
    try:
        root = Path(tmp.name)
        cid = _build_case(root, preset, uploads, form)
        if mode == "live":
            day = date.today().isoformat()
            _LIVE_RUNS[day] = _LIVE_RUNS.get(day, 0) + 1
        body = await run_in_threadpool(_run_locked, cid, root, mode, module_model)
    finally:
        tmp.cleanup()  # inputs, runs/, call log and SIE cache: gone before the response leaves
    return JSONResponse(body)


def _run_locked(cid: str, root: Path, mode: str, module_model: str) -> dict[str, Any]:
    with _RUN_LOCK:
        saved = (sie_client.LOG_ROOT, sie_client.CACHE, os.environ.get("SIE_MODE"))
        sie_client.LOG_ROOT, sie_client.CACHE = root, root / ".cache" / "sie"
        os.environ["SIE_MODE"] = mode
        try:
            out = run_case(cid, root=root)
            design = _design(cid, root, module_model)
            return _payload(cid, root, mode, out, design)
        except SIEReplayMissing as e:
            raise SandboxError(422, "Replay mode only has recordings for the unmodified sample cases. "
                                    "Run your own files in live mode.", suggest_mode="live") from e
        except (FileNotFoundError, ValueError, KeyError) as e:
            raise SandboxError(422, f"The pipeline could not read this case: {type(e).__name__}.") from e
        finally:
            sie_client.LOG_ROOT, sie_client.CACHE = saved[0], saved[1]
            if saved[2] is None:
                os.environ.pop("SIE_MODE", None)
            else:
                os.environ["SIE_MODE"] = saved[2]
