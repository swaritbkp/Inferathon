"""Executive workbench (D-020): runs/report/index.html, one offline page with four tabs.

1 Design Studio (sliders -> live re-sizing, roof SVG, guarded quote), 2 Verification & Fraud Desk (C1-C5),
3 Bilingual Comms & Guardrails (EN/HI drafts, PII redaction, E10), 4 Live SIE architecture (15 models,
ablations, metered cost). Every number comes from files the pipeline wrote (runs/), the committed live eval
snapshot (docs/eval-live.json) or the committed live recordings (tests/fixtures/sie-live/). Zero CDN: the HTML,
CSS and JS live in workbench.html next to this module; data is embedded as JSON and rendered with textContent.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

import yaml

from surya.sie_client import ROOT as DEFAULT_ROOT

TEMPLATE = Path(__file__).with_name("workbench.html")
REPO = Path(__file__).resolve().parents[2]  # committed inputs (docs/eval-live.json, live fixtures) when root lacks them
DEMO = ("C1", "C2", "C3", "C4", "C5")
EXTRA = ("E10",)
MODEL_JOBS = {
    "image_classifier": "Photo / document type (zero-shot)",
    "text_classifier": "Intent of chat texts",
    "ocr": "Read documents and label crops",
    "ocr_fallback": "Second OCR: disagreement means ask",
    "asr": "Hindi / Hinglish voice notes",
    "translator": "Hindi to English working copy, back-translation",
    "translator_alt": "Ablation translator",
    "pii": "Mask Aadhaar, account, phone first",
    "extractor": "Typed fields with spans",
    "detector": "Count modules, find labels",
    "detector_alt": "Ablation detector",
    "embedder": "ALMM and name retrieval",
    "reranker": "Rank ALMM modules and inverters",
    "guard": "Every outgoing message and quote",
    "llm": "Polite replies and the quote (thinking off)",
}
STAGE_OF = {
    "image_classifier": "Classify", "text_classifier": "Classify", "ocr": "Read", "ocr_fallback": "Read",
    "asr": "Read", "translator": "Translate", "translator_alt": "Translate", "pii": "Redact",
    "extractor": "Extract", "detector": "Photo check", "detector_alt": "Photo check", "embedder": "Match",
    "reranker": "Match", "guard": "Guard", "llm": "Reply",
}


def _load(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _rp(root: Path, rel: str) -> Path:
    p = root / rel
    if p.exists():
        return p
    return DEFAULT_ROOT / rel if (DEFAULT_ROOT / rel).exists() else REPO / rel


def _case(cid: str, root: Path) -> dict[str, Any] | None:
    rep = _load(root / "runs" / cid / "case_report.json", None)
    if not rep:
        return None
    raw = yaml.safe_load(_rp(root, f"data/cases/{cid}/case.yaml").read_text(encoding="utf-8")) or {}
    red = _load(root / "runs" / cid / "redaction_log.json", [])
    design = _load(root / "runs" / cid / "design.json", None)
    return {
        "case_id": cid,
        "readiness": rep["readiness"],
        "expected": (raw.get("expected") or {}).get("readiness"),
        "district": ((raw.get("truth") or {}).get("site") or {}).get("district"),
        "open": [{"rule_id": v["rule_id"], "status": v["status"], "reason": v.get("reason_code", ""),
                  "text": str(v.get("explanation_en", ""))[:320]}
                 for v in rep["verdicts"] if v["status"] not in ("pass", "not_applicable")],
        "verdict_counts": {s: sum(1 for v in rep["verdicts"] if v["status"] == s)
                           for s in {v["status"] for v in rep["verdicts"]}},
        "matches": [{"kind": m.get("kind"), "decision": m.get("decision"), "confidence": m.get("confidence"),
                     "text": str(m.get("explanation", ""))[:360]} for m in rep.get("matches", [])],
        "approvals": [{"kind": a["kind"], "status": a["status"], "summary": a["summary"], "reason": a.get("reason", ""),
                       "fraud_flag": bool(a.get("fraud_flag")), "amount_inr": a.get("amount_inr"),
                       "approval_id": a["approval_id"]} for a in rep.get("approvals", [])],
        "replies": [{"to": d["to_role"], "lang": d["language"], "text": d["text"],
                     "back": d.get("back_translation_en") if d.get("language") != "en" else "",
                     "guard": (d.get("guard") or {}).get("verdict"), "cats": (d.get("guard") or {}).get("categories", []),
                     "rule_blocks": (d.get("guard") or {}).get("rule_blocks", []), "sendable": bool(d.get("sendable")),
                     "by": d.get("drafted_by"), "asks": [a["rule_id"] for a in d.get("asks") or []]}
                    for d in rep.get("replies", [])],
        "forms": [{"form": f["form"], "stamp": f["stamp"], "pdf": f.get("pdf_path", ""), "missing": f.get("missing", []),
                   "blocking": f.get("blocking_verdicts") or []} for f in rep.get("forms", [])],
        "redaction": [{"item_id": r["item_id"], "counts": r.get("entity_counts", {}),
                       "masked": [s.get("masked") for s in r.get("spans", [])]} for r in red if r.get("spans")],
        "usage": rep.get("sie_usage", {}),
        "design": design,
    }


# Recorded output of `uv run surya approve C5 C5-A-bank-change --reject` (SIE_MODE=replay, live fixtures,
# 7 Dec 2026) on a copy of runs/C5; the page shows it as the "after" state without changing runs/.
C5_AFTER_REJECT = {
    "command": "uv run surya approve C5 C5-A-bank-change --reject",
    "approvals": [{"approval_id": "C5-A-bank-change", "status": "rejected"},
                  {"approval_id": "C5-A-balance-payment", "status": "pending"}],
    "verdict": {"rule_id": "DOC-BANK-CHANGE", "status": "pass",
                "text": "Installer rejected the bank account change; the account first on file stays."},
    "readiness": "on_hold",
}
ATTRIBUTION = "Swarit Sharma · Team BilotaAI (Solo Developer)"
READY_TONE = {"ready_for_inspection": "ok", "needs_fixes": "warn", "on_hold": "bad", "hold_money": "bad"}


def _trace(root: Path, cid: str, served: dict[str, str]) -> dict[str, Any]:
    """Stage-aggregated summary of runs/<cid>/sie_calls.jsonl (never the raw lines)."""
    stages: dict[str, dict[str, Any]] = {}
    total = {"calls": 0, "cost_usd": 0.0, "cache_hits": 0, "latency_ms": 0}
    p = root / "runs" / cid / "sie_calls.jsonl"
    if not p.exists():
        return {"stages": [], "total": total}
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        st = stages.setdefault(r.get("stage", "?"), {"stage": r.get("stage", "?"), "calls": 0, "cost_usd": 0.0,
                                                      "cache_hits": 0, "latency_ms": 0, "models": []})
        m = served.get(r.get("model", ""), r.get("model", ""))
        if m and m not in st["models"]:
            st["models"].append(m)
        for b in (st, total):
            b["calls"] += 1
            b["cost_usd"] += float(r.get("cost_usd") or 0.0)
            b["cache_hits"] += 1 if r.get("cache_hit") else 0
            b["latency_ms"] += int(r.get("latency_ms") or 0)
        total["status"] = r.get("status")
    return {"stages": list(stages.values()), "total": total}


def _live_cost(root: Path) -> list[dict[str, Any]]:
    by: dict[str, dict[str, Any]] = {}
    d = _rp(root, "tests/fixtures/sie-live")
    for p in d.glob("*.json"):
        rec = _load(p, {})
        m = rec.get("served_model") or rec.get("model")
        if not m:
            continue
        b = by.setdefault(m, {"model": m, "calls": 0, "cost_usd": 0.0, "credits": 0.0})
        b["calls"] += 1
        b["cost_usd"] += float(rec.get("cost_usd") or 0.0)
        b["credits"] += float(rec.get("credits") or 0.0)
    return sorted(by.values(), key=lambda b: -b["cost_usd"])


def collect(root: Path | None = None) -> dict[str, Any]:
    base = root or DEFAULT_ROOT
    models_cfg = yaml.safe_load(_rp(base, "config/models.yaml").read_text(encoding="utf-8")) or {}
    models = [{"key": k, "sie": v.get("sie"), "id": v.get("id"), "job": MODEL_JOBS.get(k, ""), "stage": STAGE_OF.get(k, "")}
              for k, v in models_cfg.items() if isinstance(v, dict) and v.get("verified")]
    rules = []
    for p in sorted(_rp(base, "rules/claims").glob("*.yaml")):
        for r in yaml.safe_load(p.read_text(encoding="utf-8")) or []:
            rules.append({k: r.get(k) for k in ("id", "what", "severity", "source_url", "source_title", "official",
                                                 "confidence", "applies_to", "note")} | {"file": p.name})
    live = _load(_rp(base, "docs/eval-live.json"), {})
    sizing = yaml.safe_load(_rp(base, "config/solar_sizing.yaml").read_text(encoding="utf-8")) or {}
    cases = [c for c in (_case(cid, base) for cid in DEMO + EXTRA) if c]
    served = {v.get("id"): v.get("sie") for v in models_cfg.values() if isinstance(v, dict)}
    for c in cases:
        c["trace"] = _trace(base, c["case_id"], served)
    others = []
    for rp in sorted((base / "runs").glob("E*/case_report.json")):
        r = _load(rp, {})
        if r and r.get("case_id") not in EXTRA:
            others.append({"case_id": r["case_id"], "readiness": r["readiness"]})
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "mode": os.getenv("SIE_MODE", "replay"),
        "fixtures": "live recordings" if os.getenv("SIE_FIXTURES") == "live" else "synthetic",
        "models": models,
        "rules": rules,
        "live": {k: live.get(k) for k in ("run_at", "mode", "metrics", "false_accepts", "demo_readiness", "cost",
                                           "ablations")},
        "live_source": "docs/eval-live.json (copy of runs/eval/20261207-110410.json)",
        "live_cost": _live_cost(base),
        "sizing": sizing,
        "cases": cases,
        "other_cases": others,
        "c5_after_reject": C5_AFTER_REJECT,
        "attribution": ATTRIBUTION,
        "usd_inr": 85,
    }


def _json_for_script(data: Any) -> str:
    s = json.dumps(data, ensure_ascii=False)
    # JSON string escapes keep the data identical but inert inside <script> (no "</script>", "<!--" or tags).
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render_workbench(root: Path | None = None) -> Path:
    base = root or DEFAULT_ROOT
    data = collect(base)
    def chip(c: dict[str, Any], extra: str = "") -> str:
        tone = READY_TONE.get(c["readiness"], "info")
        label = c["readiness"].replace("_", " ")
        return (f'<a class="chip {tone}{extra}" href="{escape(c["case_id"])}.html">'
                f'<b>{escape(c["case_id"])}</b><span>{escape(label)}</span></a>')

    links = "".join(chip(c) for c in data["cases"]) + "".join(chip(c, " minor") for c in data["other_cases"])
    html = (TEMPLATE.read_text(encoding="utf-8")
            .replace("__CASE_LINKS__", links)
            .replace("__DATA__", _json_for_script(data)))
    out = base / "runs" / "report" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    deck = _rp(base, "docs/submission/PITCH_DECK.html")
    if deck.exists():  # the header's "Pitch deck" link works offline and on a static host
        shutil.copyfile(deck, out.parent / "deck.html")
    return out
