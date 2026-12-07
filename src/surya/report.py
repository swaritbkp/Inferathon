"""Stage 14: final structured output (case_report.json) + static HTML report (D-007).

`build_case_report` writes runs/<id>/case_report.json; `render_reports` writes runs/report/index.html and
one page per case. Pages are self-contained (inline CSS, no scripts, no network).
"""
from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from surya.rules import compute_case_readiness
from surya.sie_client import ROOT as DEFAULT_ROOT

LIGHT = {
    "pass": ("green", "Pass"),
    "not_applicable": ("grey", "N/A"),
    "clock": ("amber", "Clock"),
    "ask": ("amber", "Ask"),
    "needs_human": ("amber", "Needs a person"),
    "hold": ("red", "Hold"),
    "fail": ("red", "Blocked"),
    "hold_money": ("red", "Hold: money"),
}
READINESS = {
    "ready_for_inspection": ("green", "Ready for inspection"),
    "needs_fixes": ("amber", "Needs fixes"),
    "on_hold": ("red", "On hold"),
    "hold_money": ("red", "On hold: money / bank change"),
}
FORM_TITLES = {"subsidy_application": "Subsidy application", "net_metering_application": "Net-metering application"}


def _load(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _schema_validator(root: Path) -> Draft202012Validator:
    sdir = root / "schemas" if (root / "schemas" / "case_report.schema.json").is_file() else DEFAULT_ROOT / "schemas"
    resources = []
    for p in sdir.glob("*.schema.json"):
        resources.append((p.name, Resource.from_contents(json.loads(p.read_text(encoding="utf-8")))))
    registry = Registry().with_resources(resources)
    schema = json.loads((sdir / "case_report.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, registry=registry)


def sie_usage(case_id: str, root: Path) -> dict[str, Any]:
    from surya.cli import _summarize_case_calls

    log = root / "runs" / case_id / "sie_calls.jsonl"
    if not log.is_file():
        return {"calls": 0, "cost_usd": 0.0, "cost_is_estimate": True, "latency_ms_total": 0, "models": {}}
    summary = _summarize_case_calls(log)
    latency = 0
    modes: set[str] = set()
    for line in log.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            latency += int(rec.get("latency_ms") or 0)
            modes.add(str(rec.get("status")))
    return {
        "calls": summary["calls"],
        "cost_usd": summary["cost_usd"],
        "cost_is_estimate": summary["estimated"],
        "latency_ms_total": latency,
        "mode": "replay" if modes <= {"replay"} else "live",
        "models": summary["models"],
    }


def build_case_report(case_id: str, *, root: Path | None = None) -> dict[str, Any]:
    """Assemble runs/<case_id>/case_report.json from every stage's artefact and render the HTML pages."""
    base = root or DEFAULT_ROOT
    runs = base / "runs" / case_id
    verdicts = _load(runs / "verdicts.json", None)
    if verdicts is None:
        raise FileNotFoundError(f"Missing required artefact: {runs / 'verdicts.json'}")
    forms = [
        _load(runs / "forms" / f"{f}.json", None) for f in ("subsidy_application", "net_metering_application")
    ]
    report = {
        "case_id": case_id,
        "synthetic": True,
        "readiness": compute_case_readiness(case_id, verdicts, root=base),
        "verdicts": verdicts,
        "matches": _load(runs / "matches.json", []),
        "forms": [f for f in forms if f],
        "replies": _load(runs / "drafts.json", []),
        "approvals": _load(runs / "approvals.json", []),
        "defect_clock": None,
        "sie_usage": sie_usage(case_id, base),
    }
    _schema_validator(base).validate(report)
    (runs / "case_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    render_case_page(case_id, report, base)
    render_index(base)
    return report


# ------------------------------------------------------------------ HTML
CSS = """
:root{--green:#1d7a46;--amber:#b26a00;--red:#b3261e;--grey:#6b7280;--ink:#1f2328;--line:#e5e7eb;--bg:#fafaf7}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,'Segoe UI',Roboto,'Noto Sans Devanagari',sans-serif;color:var(--ink);background:var(--bg)}
header{background:#14213d;color:#fff;padding:18px 28px}header a{color:#cfe1ff}header h1{margin:0;font-size:22px}
.banner{background:#fff4e5;border-bottom:1px solid #f1c27d;padding:8px 28px;font-weight:600;color:#7a4b00}
main{max-width:1180px;margin:0 auto;padding:20px 28px 60px}
section{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px 20px;margin:18px 0}
h2{margin:0 0 10px;font-size:18px}h3{margin:14px 0 6px;font-size:15px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:#4b5563;font-weight:600;background:#f9fafb}
.pill{display:inline-block;padding:1px 10px;border-radius:999px;font-weight:600;font-size:13px;color:#fff;white-space:nowrap}
.green{background:var(--green)}.amber{background:var(--amber)}.red{background:var(--red)}.grey{background:var(--grey)}
.big{font-size:16px;padding:4px 14px}.muted{color:#6b7280;font-size:13px}.mono{font-family:ui-monospace,Consolas,monospace;font-size:13px}
.msg{white-space:pre-wrap;background:#f3f4f6;border-radius:8px;padding:10px 12px;margin:6px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
.stamp{color:var(--red);font-weight:700;letter-spacing:.5px}code{background:#f3f4f6;padding:1px 5px;border-radius:4px}
"""


def _pill(status: str, table: dict[str, tuple[str, str]], big: bool = False) -> str:
    color, label = table.get(status, ("grey", status))
    return f'<span class="pill {color}{" big" if big else ""}">{escape(label)}</span>'


def _page(title: str, body: str, back: bool = True) -> str:
    nav = '<a href="index.html">&larr; all cases</a> · ' if back else ""
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body>"
        f"<header>{nav}<h1>{escape(title)}</h1></header>"
        "<div class=\"banner\">Synthetic data · MOCK forms and messages · nothing is submitted to any portal or "
        "sent to anyone</div>"
        f"<main>{body}</main></body></html>"
    )


def _rule_titles(root: Path) -> dict[str, dict[str, Any]]:
    cdir = root / "rules" / "claims" if (root / "rules" / "claims").is_dir() else DEFAULT_ROOT / "rules" / "claims"
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(cdir.glob("*.yaml")):
        for r in yaml.safe_load(p.read_text(encoding="utf-8")) or []:
            out[str(r["id"])] = r
    return out


def _inputs_table(case_id: str, root: Path) -> str:
    runs = root / "runs" / case_id
    items = _load(runs / "items.json", [])
    classified = {c["item_id"]: c for c in _load(runs / "classified.json", [])}
    langs = {t["item_id"]: t for t in _load(runs / "translations.json", [])}
    rows = []
    for it in items:
        iid = it["item_id"]
        c = classified.get(iid, {})
        t = langs.get(iid, {})
        label = c.get("doc_type") or c.get("intent") or it.get("kind")
        conf = c.get("confidence") or c.get("doc_type_conf")
        lang = t.get("language", "")
        route = " · ask path" if t.get("route") == "ask_path" else ""
        rows.append(
            f"<tr><td class=mono>{escape(iid)}</td><td>{escape(str(it.get('sent_at', ''))[:16])}</td>"
            f"<td>{escape(str(it.get('role', '')))}</td><td>{escape(str(it.get('kind', '')))}</td>"
            f"<td>{escape(str(label))}{f' <span class=muted>({conf:.2f})</span>' if isinstance(conf, float) else ''}</td>"
            f"<td>{escape(lang)}{escape(route)}</td></tr>"
        )
    return ("<table><tr><th>Item</th><th>Sent</th><th>From</th><th>Format</th><th>Read as</th><th>Language</th></tr>"
            + "".join(rows) + "</table>")


def _verdicts_table(report: dict[str, Any], rules: dict[str, dict[str, Any]]) -> str:
    order = {"hold_money": 0, "hold": 1, "fail": 2, "ask": 3, "needs_human": 4, "clock": 5, "pass": 6, "not_applicable": 7}
    rows = []
    for v in sorted(report["verdicts"], key=lambda v: (order.get(v["status"], 9), v["rule_id"])):
        rule = rules.get(v["rule_id"], {})
        src = v.get("source_url", "")
        link = (f'<a href="{escape(src)}" rel="noopener">{escape(str(rule.get("source_title") or src))}</a>'
                if src.startswith("http") else escape(str(rule.get("source_title") or src)))
        official = "official" if v.get("official") else "reported"
        conf = v.get("confidence")
        rows.append(
            f"<tr><td>{_pill(v['status'], LIGHT)}</td><td class=mono>{escape(v['rule_id'])}</td>"
            f"<td>{escape(str(rule.get('what', '')))}<div class=muted>{escape(v['reason_code'])}: "
            f"{escape(v.get('explanation_en', ''))}</div></td>"
            f"<td class=mono>{escape(', '.join(v.get('evidence') or []))}"
            f"{f'<div class=muted>conf {conf:.2f}</div>' if isinstance(conf, (int, float)) else ''}</td>"
            f"<td>{link}<div class=muted>{official}</div></td></tr>"
        )
    return ("<table><tr><th>Status</th><th>Rule</th><th>Check and reason</th><th>Evidence</th><th>Source</th></tr>"
            + "".join(rows) + "</table>")


def _provenance_table(case_id: str, root: Path) -> str:
    runs = root / "runs" / case_id
    rows = []
    for rec in _load(runs / "fields.json", []):
        for name, f in (rec.get("fields") or {}).items():
            p = f.get("provenance") or {}
            val = f.get("normalized") if f.get("normalized") not in (None, "") else f.get("value")
            if isinstance(val, list):
                val = f"{len(val)} values: " + ", ".join(map(str, val[:3])) + ("…" if len(val) > 3 else "")
            rows.append(
                f"<tr><td class=mono>{escape(rec['item_id'])}</td><td>{escape(rec.get('doc_type', ''))}</td>"
                f"<td>{escape(name)}</td><td>{escape(str(val))}</td><td>{escape(str(p.get('model', '')))}</td>"
                f"<td>{p.get('confidence', '')}</td></tr>"
            )
    for pc in _load(runs / "photo_checks.json", []):
        for key in ("serial", "meter_no"):
            s = pc.get(key)
            if isinstance(s, dict) and s.get("value"):
                box = s.get("crop_box")
                rows.append(
                    f"<tr><td class=mono>{escape(pc['item_id'])}</td><td>{escape(pc.get('photo_type', ''))}</td>"
                    f"<td>{key} <span class=muted>crop {escape(str(box))}</span></td><td>{escape(str(s['value']))}"
                    f"{'' if s.get('ocr_agree', True) else ' <span class=muted>(two OCRs disagree)</span>'}</td>"
                    f"<td>ocr</td><td>{s.get('conf', '')}</td></tr>"
                )
        if pc.get("module_count") is not None:
            rows.append(
                f"<tr><td class=mono>{escape(pc['item_id'])}</td><td>{escape(pc.get('photo_type', ''))}</td>"
                f"<td>module_count</td><td>{pc['module_count']}{' (edge cut)' if pc.get('edge_cut') else ''}</td>"
                f"<td>detector</td><td>blur {pc.get('blur', '')}</td></tr>"
            )
    return ("<table><tr><th>Item</th><th>Type</th><th>Field</th><th>Value</th><th>Model</th><th>Confidence</th></tr>"
            + "".join(rows) + "</table>")


def _matches_table(report: dict[str, Any]) -> str:
    color = {"match": "green", "ask": "amber", "no_match": "red"}
    rows = []
    for m in report["matches"]:
        rows.append(
            f"<tr><td><span class='pill {color.get(m['decision'], 'grey')}'>{escape(m['decision'])}</span></td>"
            f"<td>{escape(m['kind'])}</td><td>{escape(str(m.get('query', '')))}</td>"
            f"<td>{escape(str(m.get('chosen') or '-'))}</td><td>{m.get('confidence', 0):.2f}</td>"
            f"<td class=muted>{escape(str(m.get('explanation', '')))}</td></tr>"
        )
    return ("<table><tr><th>Decision</th><th>Kind</th><th>Query</th><th>Chosen</th><th>Conf.</th><th>Why</th></tr>"
            + "".join(rows) + "</table>")


def _forms_block(report: dict[str, Any]) -> str:
    out = []
    for f in report["forms"]:
        rows = "".join(
            f"<tr><td>{escape(k)}</td><td>{escape(', '.join(map(str, v)) if isinstance(v, list) else ('-' if v is None else str(v)))}</td></tr>"
            for k, v in f["fields"].items()
        )
        pdf = f.get("pdf_path", "")
        out.append(
            f"<div><h3>{escape(FORM_TITLES.get(f['form'], f['form']))} <span class=stamp>{escape(f['stamp'])}</span></h3>"
            f"<p>Missing: <b>{escape(', '.join(f['missing']) or 'none')}</b> · Blocking: "
            f"<b>{escape(', '.join(f.get('blocking_verdicts') or []) or 'none')}</b> · "
            f"<a href=\"../../{escape(pdf)}\">PDF</a></p><table>{rows}</table></div>"
        )
    return f"<div class=grid>{''.join(out)}</div>"


def _replies_block(report: dict[str, Any]) -> str:
    out = []
    for d in report["replies"]:
        g = d.get("guard") or {}
        verdict = g.get("verdict", "not checked")
        color = "green" if d.get("sendable") else "red"
        blocks = ", ".join(g.get("rule_blocks") or [])
        asks = ", ".join(a["rule_id"] for a in d.get("asks") or [])
        back = d.get("back_translation_en") if d.get("language") != "en" else ""
        out.append(
            f"<div><h3>To {escape(d['to_role'])} · {escape(d['language'])} "
            f"<span class='pill {color}'>{'Sendable (mock)' if d.get('sendable') else 'Blocked'}</span></h3>"
            f"<div class=msg>{escape(d['text'])}</div>"
            + (f"<div class=muted>Back-translation: {escape(back)}</div>" if back else "")
            + f"<div class=muted>Asks: {escape(asks)} · guard ({escape(str(g.get('model', '')))}): "
            f"{escape(str(verdict))}{(' · blocked by ' + escape(blocks)) if blocks else ''} · "
            f"drafted by {escape(str(d.get('drafted_by', '')))}</div></div>"
        )
    return "".join(out) or "<p class=muted>No drafts.</p>"


def _approvals_block(case_id: str, report: dict[str, Any]) -> str:
    rows = []
    for a in report["approvals"]:
        cmd = (f"<code>uv run surya approve {escape(case_id)} {escape(a['approval_id'])}</code> or "
               f"<code>--reject</code>" if a["status"] == "pending" else escape(str(a.get("decided_at") or "")))
        amount = "-" if a.get("amount_inr") is None else f"₹{a['amount_inr']:,.0f}"
        flag = ' <span class="pill red">fraud flag</span>' if a.get("fraud_flag") else ""
        rows.append(
            f"<tr><td>{_pill('hold_money' if a['status'] == 'pending' else 'pass', {'hold_money': ('amber', 'Pending'), 'pass': ('green', a['status'].title())})}</td>"
            f"<td>{escape(a['kind'])}{flag}</td><td>{escape(a['summary'])}<div class=muted>{escape(a['reason'])}</div></td>"
            f"<td>{amount}</td><td>{cmd}</td></tr>"
        )
    if not rows:
        return "<p class=muted>Nothing waiting for the installer.</p>"
    return ("<table><tr><th>Status</th><th>Kind</th><th>What and why</th><th>Amount</th><th>Decide</th></tr>"
            + "".join(rows) + "</table>")


def _usage_block(report: dict[str, Any]) -> str:
    u = report["sie_usage"]
    est = " (estimated from config/prices.yaml)" if u.get("cost_is_estimate") else ""
    models = "".join(
        f"<tr><td class=mono>{escape(m)}</td><td>{i['calls']}</td><td>${i['cost_usd']:.4f}</td></tr>"
        for m, i in (u.get("models") or {}).items()
    )
    return (f"<p><b>{u['calls']}</b> SIE calls · <b>${u['cost_usd']:.4f}</b>{est} · mode <b>{escape(str(u.get('mode', '')))}</b>"
            f" · {u['latency_ms_total']} ms total model latency</p>"
            f"<table><tr><th>Model</th><th>Calls</th><th>Cost</th></tr>{models}</table>")


def render_case_page(case_id: str, report: dict[str, Any], root: Path) -> Path:
    rules = _rule_titles(root)
    counts: dict[str, int] = {}
    for v in report["verdicts"]:
        counts[v["status"]] = counts.get(v["status"], 0) + 1
    summary = " ".join(f"{_pill(s, LIGHT)} {n}" for s, n in sorted(counts.items()))
    body = (
        f"<section><h2>Readiness {_pill(report['readiness'], READINESS, big=True)}</h2><p>{summary}</p>"
        f"<p class=muted>Final structured output: <a href=\"../{escape(case_id)}/case_report.json\">case_report.json</a></p></section>"
        f"<section><h2>Approval queue</h2>{_approvals_block(case_id, report)}</section>"
        f"<section><h2>Checks (rules with sources)</h2>{_verdicts_table(report, rules)}</section>"
        f"<section><h2>Drafted replies (guarded)</h2>{_replies_block(report)}</section>"
        f"<section><h2>Mock forms</h2>{_forms_block(report)}</section>"
        f"<section><h2>Matches</h2>{_matches_table(report)}</section>"
        f"<section><h2>Inputs (WhatsApp trail)</h2>{_inputs_table(case_id, root)}</section>"
        f"<section><h2>Provenance</h2>{_provenance_table(case_id, root)}</section>"
        f"<section><h2>SIE usage and cost</h2>{_usage_block(report)}</section>"
    )
    out = root / "runs" / "report" / f"{case_id}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_page(f"Surya Desk · case {case_id}", body), encoding="utf-8")
    return out


def render_index(root: Path) -> Path:
    rows = []
    for rp in sorted((root / "runs").glob("*/case_report.json"), key=lambda p: (p.parent.name[0], int(p.parent.name[1:]) if p.parent.name[1:].isdigit() else 0)):
        r = json.loads(rp.read_text(encoding="utf-8"))
        cid = r["case_id"]
        open_checks = sum(1 for v in r["verdicts"] if v["status"] not in ("pass", "not_applicable"))
        pending = sum(1 for a in r["approvals"] if a["status"] == "pending")
        sendable = sum(1 for d in r["replies"] if d.get("sendable"))
        blocked = len(r["replies"]) - sendable
        kind = "demo" if cid.startswith("C") else "eval variant"
        rows.append(
            f"<tr><td><a href=\"{escape(cid)}.html\">{escape(cid)}</a> <span class=muted>{kind}</span></td>"
            f"<td>{_pill(r['readiness'], READINESS)}</td><td>{open_checks}</td><td>{pending}</td>"
            f"<td>{sendable} sendable{f', {blocked} blocked' if blocked else ''}</td>"
            f"<td>{r['sie_usage']['calls']} / ${r['sie_usage']['cost_usd']:.4f}</td></tr>"
        )
    body = ("<section><h2>Cases</h2><p class=muted>Every case is synthetic data forged from <code>data/cases/</code>.</p>"
            "<table><tr><th>Case</th><th>Readiness</th><th>Open checks</th><th>Approvals waiting</th>"
            "<th>Replies</th><th>SIE calls / cost</th></tr>" + "".join(rows) + "</table></section>")
    out = root / "runs" / "report" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_page("Surya Desk · solar subsidy desk (synthetic data)", body, back=False), encoding="utf-8")
    return out
