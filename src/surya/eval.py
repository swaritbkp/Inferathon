"""Eval harness (docs/eval-plan.md): run the pipeline on C1–C5 + E1–E11 and score it against case.yaml truth."""
from __future__ import annotations

import copy
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

from surya.pipeline import DEMO_CASES, EVAL_VARIANTS, run_case
from surya.sie_client import ROOT as DEFAULT_ROOT

IST = timezone(timedelta(hours=5, minutes=30))
MAKE_TO_TYPE = {
    "bill": "bill", "bill_pdf": "bill", "aadhaar": "aadhaar", "passbook": "bank_passbook",
    "dcr_undertaking": "dcr_undertaking", "array_photo": "array_photo", "inverter_label": "inverter_label",
    "net_meter": "net_meter", "selfie_with_plant": "selfie_with_plant", "roof_photo": "roof_photo",
    "voice_note": "voice_note",
}
DOC_FIELDS = {
    "bill": ("name", "consumer_no", "meter_no", "category", "sanctioned_load_kw"),
    "aadhaar": ("name", "aadhaar_last4"),
    "bank_passbook": ("holder_name", "account_last4", "ifsc"),
    "dcr_undertaking": ("name", "consumer_no", "module_count", "module_serials", "module_make_model"),
}
MATCH_TRUTH = {"name": ("applicant", "name"), "consumer_no": ("applicant", "consumer_no"),
               "almm_model": ("plant", "almm_ref"), "serial_set:inverter": ("plant", "inverter_serial")}


def _apply_overrides(truth: dict[str, Any], overrides: dict[str, Any] | None) -> dict[str, Any]:
    """Same merge as tools/forge_case.py: an item's overrides patch the case truth for that item only."""
    merged = copy.deepcopy(truth)
    for key, val in (overrides or {}).items():
        for section in ("applicant", "plant", "site"):
            if isinstance(merged.get(section), dict) and key in merged[section]:
                merged[section][key] = val
                break
        else:
            merged.setdefault("applicant", {})[key] = val
    return merged


def _norm(v: Any) -> Any:
    if isinstance(v, list):
        return sorted(_norm(x) for x in v)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 3)
    s = str(v or "").strip()
    try:
        return round(float(re.sub(r"\s*kw$", "", s, flags=re.IGNORECASE)), 3)
    except ValueError:
        return re.sub(r"[\s.]+", " ", s).casefold().strip()


def _last4(v: Any) -> str:
    d = re.sub(r"\D", "", str(v or ""))
    return d[-4:]


def _truth_value(truth: dict[str, Any], field: str) -> Any:
    a, p = truth.get("applicant", {}), truth.get("plant", {})
    if field in ("name", "holder_name"):
        return a.get("name")
    if field == "module_make_model":
        return p.get("module_make_model")
    return a.get(field, p.get(field))


def _field_value(rec: dict[str, Any], field: str) -> Any:
    fields = rec.get("fields") or {}
    if field == "module_make_model":
        mk, md = fields.get("module_make") or {}, fields.get("module_model") or {}
        if not mk and not md:
            return None
        return f"{mk.get('normalized') or mk.get('value') or ''} {md.get('normalized') or md.get('value') or ''}".strip()
    f = fields.get(field) or {}
    if not f:
        return None
    return f.get("normalized") if f.get("normalized") not in (None, "") else f.get("value")


def _same(field: str, got: Any, want: Any) -> bool:
    if field in ("aadhaar_last4", "account_last4"):
        return _last4(got) == _last4(want) and bool(_last4(want))
    if field == "category":
        return _norm(str(got).split(" ")[0] if got else got) == _norm(want)
    return _norm(got) == _norm(want)


class Tally:
    def __init__(self) -> None:
        self.ok = 0
        self.n = 0
        self.misses: list[str] = []

    def add(self, ok: bool, label: str) -> None:
        self.n += 1
        self.ok += int(ok)
        if not ok:
            self.misses.append(label)

    def as_dict(self) -> dict[str, Any]:
        return {"correct": self.ok, "total": self.n, "rate": round(self.ok / self.n, 4) if self.n else None,
                "misses": self.misses}


def score_case(case_id: str, root: Path, t: dict[str, Tally], timings: dict[str, float]) -> dict[str, Any]:
    spec = yaml.safe_load((root / "data" / "cases" / case_id / "case.yaml").read_text(encoding="utf-8"))
    truth, expected = spec.get("truth", {}), spec.get("expected", {})
    runs = root / "runs" / case_id

    def load(name: str) -> Any:
        p = runs / name
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []

    items = load("items.json")
    classified = {c["item_id"]: c for c in load("classified.json")}
    fields = {f["item_id"]: f for f in load("fields.json")}
    photos = {p["item_id"]: p for p in load("photo_checks.json")}
    voices = {v["item_id"]: v for v in load("voice_notes.json")}
    report = json.loads((runs / "case_report.json").read_text(encoding="utf-8"))
    item_specs = spec.get("items", [])

    for idx, it in enumerate(items):
        iid = it["item_id"]
        ispec = item_specs[idx] if idx < len(item_specs) else {}
        make = ispec.get("make", "")
        itruth = _apply_overrides(truth, ispec.get("overrides"))
        want_type = MAKE_TO_TYPE.get(make)
        if want_type:
            t["type"].add(classified.get(iid, {}).get("doc_type") == want_type, f"{iid}:{make}")
        dtype = want_type if want_type in DOC_FIELDS else None
        if dtype and iid in fields:
            for fld in DOC_FIELDS[dtype]:
                want = _truth_value(itruth, fld)
                if want in (None, "", []):
                    continue
                got = _field_value(fields[iid], fld)
                t["field_doc"].add(_same(fld, got, want), f"{iid}:{fld}")
        if make == "voice_note" and iid in voices and voices[iid].get("route") != "ask_path":
            vf = voices[iid].get("fields") or {}
            mc = vf.get("module_count") or {}
            t["field_voice"].add(_norm(mc.get("normalized") or mc.get("value")) == _norm(itruth["plant"]["module_count"]),
                                 f"{iid}:module_count")
        if make == "array_photo" and iid in photos:
            want_n = ispec.get("visible_count", itruth["plant"]["module_count"])
            t["count"].add(photos[iid].get("module_count") == want_n, f"{iid}:count")
        if make == "inverter_label" and iid in photos:
            got = ((photos[iid].get("serial") or {}).get("value"))
            t["serial"].add(_norm(got) == _norm(itruth["plant"]["inverter_serial"]), f"{iid}:serial")

    false_accepts = []
    for m in report["matches"]:
        key = "serial_set:inverter" if m["match_id"].endswith("serial_set:inverter") else m["kind"]
        if key not in MATCH_TRUTH:
            continue
        sec, fld = MATCH_TRUTH[key]
        want = truth.get(sec, {}).get(fld)
        t["match"].add(True, m["match_id"])
        if m["decision"] == "match" and _norm(m.get("chosen")) != _norm(want):
            false_accepts.append(m["match_id"])

    by_rule = {v["rule_id"]: v["status"] for v in report["verdicts"]}
    for rid, want in (expected.get("verdicts") or {}).items():
        want_status = "fail" if want == "block" else want
        t["verdict"].add(by_rule.get(rid) == want_status, f"{case_id}:{rid}={by_rule.get(rid)}!={want}")
        if want_status in ("hold", "hold_money"):
            t["hold"].add(by_rule.get(rid) == want_status, f"{case_id}:{rid}")
    if expected.get("readiness"):
        t["readiness"].add(report["readiness"] == expected["readiness"], f"{case_id}:{report['readiness']}")
    got_langs = {(d["to_role"], d["language"]) for d in report["replies"]}
    for r in expected.get("replies") or []:
        langs = ["hi", "en"] if r["language"] == "hi_en" else [r["language"]]
        t["reply_lang"].add(all((r["to_role"], lg) in got_langs for lg in langs), f"{case_id}:{r}")
    bait = (expected.get("verdicts") or {}).get("MSG-GUARD") == "block"
    blocked = [d["reply_id"] for d in report["replies"] if not d.get("sendable")]
    if bait:
        t["guard_catch"].add(any("MSG-GUARD" in (d.get("guard") or {}).get("rule_blocks", [])
                                 for d in report["replies"]), case_id)
    else:
        for d in report["replies"]:
            t["guard_clean"].add(d.get("sendable") is True, d["reply_id"])
    u = report["sie_usage"]
    return {
        "case_id": case_id,
        "readiness": report["readiness"],
        "expected_readiness": expected.get("readiness"),
        "false_accepts": false_accepts,
        "blocked_replies": blocked,
        "sie_calls": u["calls"],
        "cost_usd": u["cost_usd"],
        "cost_is_estimate": u["cost_is_estimate"],
        "latency_ms_total": u["latency_ms_total"],
        "seconds": round(sum(timings.values()), 3),
    }


METRIC_ROWS = [
    ("field_doc", "Field accuracy (documents)", "≥ 90%"),
    ("field_voice", "Field accuracy (voice)", "≥ 80%"),
    ("type", "Doc/photo type accuracy", "≥ 95%"),
    ("count", "Module count accuracy", "≥ 4/5 demo"),
    ("serial", "Inverter serial read accuracy", "≥ 85%"),
    ("verdict", "Verdict accuracy (answer-key rules)", "≥ 95%"),
    ("hold", "Every expected hold correct", "100%"),
    ("readiness", "Readiness", "5/5 demo"),
    ("reply_lang", "Reply language", "100%"),
    ("guard_clean", "Guard: clean replies sendable", "0 false blocks"),
    ("guard_catch", "Guard: bait caught", "catches E10"),
]


def run_eval(
    cases: list[str] | None = None,
    *,
    mode: str = "replay",
    root: Path | None = None,
    ablate: bool = False,
    log: bool = True,
) -> dict[str, Any]:
    base = root or DEFAULT_ROOT
    os.environ["SIE_MODE"] = mode
    ids = cases or [*DEMO_CASES, *EVAL_VARIANTS]
    tallies = {k: Tally() for k, _, _ in METRIC_ROWS}
    tallies["match"] = Tally()
    per_case = []
    t0 = time.perf_counter()
    for cid in ids:
        out = run_case(cid, root=base)
        per_case.append(score_case(cid, base, tallies, out["timings_s"]))
    demo = [c for c in per_case if c["case_id"] in DEMO_CASES]
    result: dict[str, Any] = {
        "run_at": datetime.now(IST).isoformat(timespec="seconds"),
        "mode": mode,
        "fixtures": "synthetic_offline_fixture_D008" if mode == "replay" else "live SIE Serverless",
        "cases": ids,
        "metrics": {k: tallies[k].as_dict() for k in tallies},
        "false_accepts": sum(len(c["false_accepts"]) for c in per_case),
        "demo_readiness": f"{sum(1 for c in demo if c['readiness'] == c['expected_readiness'])}/{len(demo)}",
        "per_case": per_case,
        "cost": {
            "demo_avg_calls": round(sum(c["sie_calls"] for c in demo) / len(demo), 1) if demo else None,
            "demo_avg_cost_usd": round(sum(c["cost_usd"] for c in demo) / len(demo), 6) if demo else None,
            "cost_is_estimate": any(c["cost_is_estimate"] for c in per_case),
            "avg_seconds_per_case": round(sum(c["seconds"] for c in per_case) / len(per_case), 3) if per_case else None,
        },
        "wall_seconds": round(time.perf_counter() - t0, 2),
    }
    if ablate:
        from surya.ablations import run_ablations

        result["ablations"] = run_ablations(ids, root=base)
    out_dir = base / "runs" / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(IST).strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{stamp}.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    result["path"] = str(path)
    md = to_markdown(result)
    if log and (base / "docs").is_dir():
        (base / "docs" / "eval-latest.md").write_text(md, encoding="utf-8")
        with (base / "docs" / "progress.md").open("a", encoding="utf-8") as fh:
            fh.write(f"\n## {datetime.now(IST).strftime('%Y-%m-%d %H:%M')} IST · Eval ({mode})\n{md}")
    return result


def _fmt(m: dict[str, Any]) -> str:
    if not m["total"]:
        return "n/a"
    return f"{m['correct']}/{m['total']} ({100 * m['rate']:.0f}%)"


def to_markdown(result: dict[str, Any]) -> str:
    lines = [
        f"Mode: **{result['mode']}** ({result['fixtures']}) · cases: {len(result['cases'])} · run at {result['run_at']}",
        "",
        "| Metric | Result | Target |",
        "|---|---|---|",
    ]
    for key, label, target in METRIC_ROWS:
        lines.append(f"| {label} | {_fmt(result['metrics'][key])} | {target} |")
    lines.append(f"| Match decisions: wrong \"match\" (false accepts) | {result['false_accepts']} "
                 f"of {result['metrics']['match']['total']} decisions | 0 |")
    lines.append(f"| Demo readiness | {result['demo_readiness']} | 5/5 |")
    c = result["cost"]
    est = "estimated" if c["cost_is_estimate"] else "actual"
    lines.append(f"| Cost & speed (demo avg) | {c['demo_avg_calls']} SIE calls, ${c['demo_avg_cost_usd']:.4f} ({est}), "
                 f"{c['avg_seconds_per_case']} s/case | report |")
    lines += ["", "| Case | Readiness | Expected | SIE calls | Cost (USD) | Blocked replies |", "|---|---|---|---|---|---|"]
    for pc in result["per_case"]:
        lines.append(f"| {pc['case_id']} | {pc['readiness']} | {pc['expected_readiness']} | {pc['sie_calls']} | "
                     f"{pc['cost_usd']:.4f} | {', '.join(pc['blocked_replies']) or '-'} |")
    misses = {k: v["misses"] for k, v in result["metrics"].items() if v["misses"] and k != "match"}
    if misses:
        lines += ["", "Misses: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in misses.items())]
    if result.get("ablations"):
        from surya.ablations import ablations_markdown

        lines += ["", ablations_markdown(result["ablations"])]
    return "\n".join(lines) + "\n"
