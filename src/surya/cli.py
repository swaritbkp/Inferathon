"""Surya Desk CLI (`surya`)."""
from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Any

import typer
import yaml
from jsonschema import ValidationError

from surya.classify import classify_case
from surya.extract import extract_case
from surya.forms import generate_forms
from surya.ingest import ingest_case
from surya.match import match_case
from surya.ocr import ocr_case
from surya.photo_check import photo_check_case
from surya.redact import redact_case
from surya.rules import compute_case_readiness, decide_case, recheck_case
from surya.sie_client import ROOT as SIE_ROOT
from surya.sie_client import SIEReplayMissing, _is_number, estimate_cost
from surya.translate import translate_case
from surya.voice import voice_case

ROOT = SIE_ROOT
VALID_SIE_MODES = ("replay", "live", "record")

app = typer.Typer(
    name="surya",
    help="Surya Desk — solar subsidy desk for small rooftop installers.",
    no_args_is_help=True,
)


@app.callback()
def _utf8_console() -> None:
    """Print Hindi, ₹ and ≥ safely on a Windows console or pipe (cp1252 would crash)."""
    import sys

    for stream in (sys.stdout, sys.stderr):
        enc = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if enc != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _load_models() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "config" / "models.yaml").read_text(encoding="utf-8")) or {}


@app.command()
def ingest(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    case_dir: Annotated[Path | None, typer.Option("--case-dir", help="Override WhatsApp folder path.")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output items.json path.")] = None,
) -> None:
    """Ingest a WhatsApp export folder into runs/<case_id>/items.json (T2)."""
    try:
        items = ingest_case(case_id, whatsapp_dir=case_dir, out_path=out, root=ROOT)
    except (FileNotFoundError, ValueError, ValidationError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "items.json")
    typer.echo(f"Ingested {len(items)} items for {case_id} -> {target}")


@app.command()
def classify(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    case_dir: Annotated[Path | None, typer.Option("--case-dir", help="Override WhatsApp folder path.")] = None,
    items: Annotated[Path | None, typer.Option("--items", help="Override input items.json path.")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output classified.json path.")] = None,
) -> None:
    """Classify ingested items into doc_type/intent in runs/<case_id>/classified.json (T3)."""
    try:
        classified = classify_case(case_id, whatsapp_dir=case_dir, items_path=items, out_path=out, root=ROOT)
    except (FileNotFoundError, TypeError, ValueError, ValidationError, SIEReplayMissing, RuntimeError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "classified.json")
    typer.echo(f"Classified {len(classified)} items for {case_id} -> {target}")


@app.command()
def ocr(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    case_dir: Annotated[Path | None, typer.Option("--case-dir", help="Override WhatsApp folder path.")] = None,
    classified: Annotated[Path | None, typer.Option("--classified", help="Override input classified.json path.")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output readings.json path.")] = None,
) -> None:
    """Run OCR on classified document images into runs/<case_id>/readings.json (T4)."""
    try:
        readings = ocr_case(
            case_id,
            whatsapp_dir=case_dir,
            classified_path=classified,
            out_path=out,
            root=ROOT,
        )
    except (FileNotFoundError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "readings.json")
    typer.echo(f"OCR read {len(readings)} documents for {case_id} -> {target}")


@app.command()
def translate(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    classified: Annotated[Path | None, typer.Option("--classified", help="Override input classified.json path.")] = None,
    readings: Annotated[Path | None, typer.Option("--readings", help="Override input readings.json path.")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output translations.json path.")] = None,
) -> None:
    """Detect languages and translate Hindi/Hinglish text to English into runs/<case_id>/translations.json (T5)."""
    try:
        translations = translate_case(
            case_id,
            classified_path=classified,
            readings_path=readings,
            out_path=out,
            root=ROOT,
        )
    except (FileNotFoundError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "translations.json")
    typer.echo(f"Translated/tagged {len(translations)} items for {case_id} -> {target}")


@app.command()
def redact(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    readings: Annotated[Path | None, typer.Option("--readings", help="Override input readings.json path.")] = None,
    translations: Annotated[
        Path | None, typer.Option("--translations", help="Override input translations.json path.")
    ] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output redaction_log.json path.")] = None,
) -> None:
    """Redact PII in memory and write safe audit log to runs/<case_id>/redaction_log.json (T6)."""
    try:
        masked = redact_case(
            case_id,
            readings_path=readings,
            translations_path=translations,
            out_path=out,
            root=ROOT,
        )
    except (FileNotFoundError, TypeError, ValueError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "redaction_log.json")
    typer.echo(f"Redacted {len(masked)} items for {case_id} -> {target}")


@app.command()
def extract(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    classified: Annotated[Path | None, typer.Option("--classified", help="Override input classified.json path.")] = None,
    readings: Annotated[Path | None, typer.Option("--readings", help="Override input readings.json path.")] = None,
    translations: Annotated[
        Path | None, typer.Option("--translations", help="Override input translations.json path.")
    ] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output fields.json path.")] = None,
) -> None:
    """Extract typed fields into runs/<case_id>/fields.json (T7)."""
    try:
        records = extract_case(
            case_id,
            classified_path=classified,
            readings_path=readings,
            translations_path=translations,
            out_path=out,
            root=ROOT,
        )
    except (FileNotFoundError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "fields.json")
    typer.echo(f"Extracted fields for {len(records)} items in {case_id} -> {target}")


def _parse_latlon(raw: str | None) -> tuple[float, float] | None:
    if not raw:
        return None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 2:
        raise ValueError(f"Expected 'lat,lon' for --site-latlon, got {raw!r}")
    return float(parts[0]), float(parts[1])


@app.command("photo-check")
def photo_check(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    case_dir: Annotated[Path | None, typer.Option("--case-dir", help="Override WhatsApp folder path.")] = None,
    classified: Annotated[Path | None, typer.Option("--classified", help="Override input classified.json path.")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output photo_checks.json path.")] = None,
    declared_count: Annotated[int | None, typer.Option("--declared-count", help="Override declared module count.")] = None,
    site_latlon: Annotated[str | None, typer.Option("--site-latlon", help="Override site coords 'lat,lon'.")] = None,
) -> None:
    """Inspect site photos into runs/<case_id>/photo_checks.json (T9–T10)."""
    try:
        checks = photo_check_case(
            case_id,
            whatsapp_dir=case_dir,
            classified_path=classified,
            out_path=out,
            declared_count=declared_count,
            site_latlon=_parse_latlon(site_latlon),
            root=ROOT,
        )
    except (FileNotFoundError, OSError, TypeError, ValueError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "photo_checks.json")
    typer.echo(f"Checked {len(checks)} site photos for {case_id} -> {target}")


@app.command()
def voice(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    case_dir: Annotated[Path | None, typer.Option("--case-dir", help="Override WhatsApp folder path.")] = None,
    classified: Annotated[Path | None, typer.Option("--classified", help="Override input classified.json path.")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output voice_notes.json path.")] = None,
) -> None:
    """Transcribe, gate, translate, and extract fields from voice notes into runs/<case_id>/voice_notes.json (T11)."""
    try:
        records = voice_case(
            case_id,
            whatsapp_dir=case_dir,
            classified_path=classified,
            out_path=out,
            root=ROOT,
        )
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "voice_notes.json")
    typer.echo(f"Processed {len(records)} voice notes for {case_id} -> {target}")


@app.command()
def match(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    fields: Annotated[Path | None, typer.Option("--fields", help="Override input fields.json path.")] = None,
    photo_checks: Annotated[
        Path | None, typer.Option("--photo-checks", help="Override input photo_checks.json path.")
    ] = None,
    readings: Annotated[Path | None, typer.Option("--readings", help="Override input readings.json path.")] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output matches.json path.")] = None,
) -> None:
    """Match messy names, consumer vs meter numbers, ALMM models, and serial sets into runs/<case_id>/matches.json (T12)."""
    try:
        records = match_case(
            case_id,
            fields_path=fields,
            photo_checks_path=photo_checks,
            readings_path=readings,
            out_path=out,
            root=ROOT,
        )
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "matches.json")
    typer.echo(f"Matched {len(records)} checks for {case_id} -> {target}")


@app.command()
def decide(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    changed: Annotated[
        list[str] | None,
        typer.Option("--changed", help="Changed input key(s) for incremental depends_on re-check."),
    ] = None,
    out: Annotated[Path | None, typer.Option("--out", help="Override output verdicts.json path.")] = None,
) -> None:
    """Evaluate cited rules into runs/<case_id>/verdicts.json (T14)."""
    try:
        if changed:
            verdicts = recheck_case(case_id, changed, out_path=out, root=ROOT)
        else:
            verdicts = decide_case(case_id, out_path=out, root=ROOT)
        readiness = compute_case_readiness(case_id, verdicts, root=ROOT)
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    target = out or (ROOT / "runs" / case_id / "verdicts.json")
    typer.echo(f"Decided {len(verdicts)} rules for {case_id} (readiness={readiness}) -> {target}")


@app.command()
def forms(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    out_dir: Annotated[Path | None, typer.Option("--out-dir", help="Override output forms directory.")] = None,
) -> None:
    """Fill MOCK subsidy + net-metering forms (JSON + PDF) into runs/<case_id>/forms/ (T15)."""
    try:
        docs = generate_forms(case_id, out_dir=out_dir, root=ROOT)
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    for d in docs:
        typer.echo(
            f"{d['form']}: missing={d['missing'] or 'none'} blocking={d['blocking_verdicts'] or 'none'}"
            f" -> {d['pdf_path']} [MOCK - not submitted]"
        )


@app.command()
def approve(
    case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")],
    approval_id: Annotated[str, typer.Argument(help="Approval ID from runs/<case_id>/approvals.json")],
    reject: Annotated[bool, typer.Option("--reject", help="Reject instead of approve.")] = False,
    amount: Annotated[float | None, typer.Option("--amount", help="Amount in INR (balance-payment request).")] = None,
) -> None:
    """Record the installer's approve/reject decision, then re-check the case (T18)."""
    from surya.approvals import record_decision
    from surya.pipeline import recheck_after_decision

    try:
        item = record_decision(case_id, approval_id, approve=not reject, amount_inr=amount, root=ROOT)
        recheck_after_decision(case_id, root=ROOT)
        verdicts = json.loads((ROOT / "runs" / case_id / "verdicts.json").read_text(encoding="utf-8"))
        readiness = compute_case_readiness(case_id, verdicts, root=ROOT)
    except (FileNotFoundError, KeyError, ValueError, TypeError, ValidationError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"{item['approval_id']}: {item['status']} at {item['decided_at']} -> readiness={readiness}")


@app.command()
def approvals(case_id: Annotated[str, typer.Argument(help="Case ID under data/cases/")]) -> None:
    """Rebuild and list the approval queue for a case (T18)."""
    from surya.approvals import approvals_case

    try:
        items = approvals_case(case_id, root=ROOT)
    except (FileNotFoundError, TypeError, ValidationError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if not items:
        typer.echo(f"No approvals waiting for {case_id}.")
    for a in items:
        flag = " [FRAUD FLAG]" if a.get("fraud_flag") else ""
        typer.echo(f"{a['approval_id']} [{a['status']}] {a['kind']}{flag}: {a['summary']}")


def _expected_readiness(case_id: str) -> str | None:
    path = ROOT / "data" / "cases" / case_id / "case.yaml"
    if not path.is_file():
        return None
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return (raw.get("expected") or {}).get("readiness")


def _run_cases(case_ids: list[str]) -> list[dict[str, Any]]:
    from surya.pipeline import run_case

    rows = []
    for cid in case_ids:
        out = run_case(cid, root=ROOT)
        rep = out["report"]
        rows.append({
            "case_id": cid,
            "readiness": rep["readiness"],
            "expected": _expected_readiness(cid),
            "seconds": round(sum(out["timings_s"].values()), 2),
            "calls": rep["sie_usage"]["calls"],
            "cost_usd": rep["sie_usage"]["cost_usd"],
            "approvals": sum(1 for a in rep["approvals"] if a["status"] == "pending"),
            "replies": f"{sum(1 for d in rep['replies'] if d.get('sendable'))}/{len(rep['replies'])}",
        })
    return rows


def _print_rows(rows: list[dict[str, Any]]) -> bool:
    ok = True
    for r in rows:
        match = r["expected"] is None or r["expected"] == r["readiness"]
        ok = ok and match
        mark = "OK " if match else "XX "
        typer.echo(
            f"{mark}{r['case_id']:<4} readiness={r['readiness']:<21} expected={r['expected'] or '-':<21} "
            f"replies sendable={r['replies']:<4} approvals waiting={r['approvals']} "
            f"SIE calls={r['calls']} cost=${r['cost_usd']:.4f} time={r['seconds']}s"
        )
    return ok


@app.command()
def run(case_id: str = typer.Argument(..., help="Case ID under data/cases/")) -> None:
    """Run the full pipeline for one case (stages 1-14) and write the HTML report."""
    try:
        rows = _run_cases([case_id])
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    _print_rows(rows)
    typer.echo(f"Report: {ROOT / 'runs' / 'report' / (case_id + '.html')}")


@app.command()
def report(
    case_id: str | None = typer.Argument(None, help="Case ID (defaults to every case with a verdicts.json)."),
) -> None:
    """Rebuild case_report.json and the static HTML report from existing artefacts (T19)."""
    from surya.report import build_case_report, render_index

    ids = [case_id] if case_id else sorted(p.parent.name for p in (ROOT / "runs").glob("*/verdicts.json"))
    try:
        for cid in ids:
            build_case_report(cid, root=ROOT)
        index = render_index(ROOT)
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Report for {len(ids)} case(s): {index}")


@app.command("eval")
def eval_cmd(
    ablate: bool = typer.Option(False, "--ablate", help="Also run the 5 model ablations (T21)."),
    cases: str | None = typer.Option(None, "--cases", help="Comma-separated case IDs (default C1-C5,E1-E11)."),
    mode: str | None = typer.Option(None, "--mode", help="SIE mode: replay | live | record (default: $SIE_MODE)."),
    no_log: bool = typer.Option(False, "--no-log", help="Do not append to docs/progress.md or docs/eval-latest.md."),
) -> None:
    """Run the eval harness (docs/eval-plan.md) and write runs/eval/<timestamp>.json (T20-T21)."""
    from surya.eval import run_eval, to_markdown

    effective = mode or os.getenv("SIE_MODE", "replay")
    if effective not in VALID_SIE_MODES:
        raise typer.BadParameter(f"Invalid mode {effective!r}; expected one of {', '.join(VALID_SIE_MODES)}.")
    ids = [c.strip() for c in cases.split(",") if c.strip()] if cases else None
    try:
        result = run_eval(ids, mode=effective, root=ROOT, ablate=ablate, log=not no_log)
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(to_markdown(result))
    typer.echo(f"Saved: {result['path']}")


@app.command()
def demo(
    all_cases: bool = typer.Option(False, "--all", help="Run the 5 demo cases C1–C5 (+ E10 guard bait) and their Design Studio quotes."),
) -> None:
    """Run the end-to-end demo on C1 (or C1–C5 with --all) and check readiness against the answer keys."""
    from surya.pipeline import DEMO_CASES

    mode = os.getenv("SIE_MODE", "replay")
    typer.echo(f"Surya Desk demo (SIE_MODE={mode}; synthetic data; MOCK forms and messages)")
    try:
        rows = _run_cases(list(DEMO_CASES) if all_cases else ["C1"])
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    ok = _print_rows(rows)
    if all_cases:
        from surya.designer import design_case
        from surya.report import render_index

        try:
            bait = _run_cases(["E10"])[0]  # guard-bait eval case, shown in the workbench's guardrails tab
            typer.echo(f"   guard bait E10: readiness={bait['readiness']} (answer key {bait['expected']}), "
                       f"replies sendable {bait['replies']}, approvals waiting {bait['approvals']}")
            for r in rows:
                d = design_case(r["case_id"], root=ROOT)
                rec = next(o for o in d["options"] if o["option_id"] == d["recommended"])
                q = d["quote"]
                typer.echo(f"   design {r['case_id']}: {rec['name']} {rec['kw']:.2f} kW, net Rs {rec['net_cost_inr']:,} after "
                           f"Rs {rec['cfa_inr']:,} CFA, payback {rec['payback_years']} y; quote EN+HI guard "
                           f"{'/'.join(x['guard']['verdict'] for x in q)}, held for approval")
            render_index(ROOT)
        except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
            typer.echo(f"Error (design studio): {exc}", err=True)
            raise typer.Exit(code=1) from exc
    typer.echo(f"HTML report: {ROOT / 'runs' / 'report' / 'index.html'}")
    if not ok:
        typer.echo("Readiness differs from the answer key for at least one case.", err=True)
        raise typer.Exit(code=1)


@app.command()
def design(
    case_id: str | None = typer.Argument(None, help="Case ID (bill fields from SIE extraction + data/design/briefs.yaml)."),
    bill_kwh: float | None = typer.Option(None, "--bill-kwh", help="Standalone: average monthly units (kWh)."),
    roof_sqft: float | None = typer.Option(None, "--roof-sqft", help="Standalone: shadow-free roof area (sq ft)."),
    load_kw: float | None = typer.Option(None, "--load-kw", help="Standalone: sanctioned load (kW)."),
    tariff: float | None = typer.Option(None, "--tariff", help="Standalone: tariff (Rs/kWh)."),
    city: str | None = typer.Option(None, "--city", help="Standalone: city or district (shown on the quote)."),
) -> None:
    """Surya Design Studio: three sized options, costs, subsidy, payback, roof schematic and a guarded EN + HI quote."""
    from surya.designer import build_design, design_case

    try:
        if case_id:
            d = design_case(case_id, root=ROOT)
        else:
            if bill_kwh is None or roof_sqft is None:
                raise typer.BadParameter("Give a case ID, or --bill-kwh and --roof-sqft for a standalone design.")
            inputs: dict[str, Any] = {"monthly_kwh": bill_kwh, "roof_sqft": roof_sqft, "city": city}
            if load_kw:
                inputs["sanctioned_load_kw"] = load_kw
            if tariff:
                inputs["tariff_inr_per_kwh"] = tariff
            d = build_design(inputs, root=ROOT)
            out = ROOT / "runs" / "design" / "standalone.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (FileNotFoundError, OSError, TypeError, ValueError, KeyError, ValidationError, SIEReplayMissing, RuntimeError, yaml.YAMLError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    m = d["module"]
    typer.echo(f"Design {d['design_id']} (estimate, MOCK): module {m.get('maker')} {m.get('model_code')} "
               f"[{m.get('ref_id')}, ALMM {m.get('decision')} {m.get('score')}]")
    for o in d["options"]:
        star = "*" if o["option_id"] == d["recommended"] else " "
        flags = "; ".join(f["code"] for f in o["flags"]) or "-"
        typer.echo(f" {star} {o['name']:<19} {o['kw']:>5.2f} kW {o['panels']:>2} panels  gross Rs {o['gross_cost_inr']:,}  "
                   f"CFA Rs {o['cfa_inr']:,}  net Rs {o['net_cost_inr']:,}  saves Rs {o['monthly_savings_inr']:,}/mo  "
                   f"payback {o['payback_years']} y  25y Rs {o['savings_25y_inr']:,}  CO2 {o['co2_tonnes_per_year']} t/y  flags {flags}")
    for q in d["quote"]:
        typer.echo(f"  quote [{q['language']}] {q['source']} guard={q['guard']['verdict']} -> {q['status']}")


@app.command()
def warmup(
    mode: str | None = typer.Option(None, "--mode", help="SIE mode override (replay|live|record)."),
    run: bool = typer.Option(False, "--run", help="live/record: run case C1 once to load every model (spends credits)."),
) -> None:
    """Verify configured models from config/models.yaml (network calls only with --run in live/record)."""
    effective_mode = mode or os.getenv("SIE_MODE", "replay")
    if effective_mode not in VALID_SIE_MODES:
        raise typer.BadParameter(
            f"Invalid SIE_MODE {effective_mode!r}; expected one of {', '.join(VALID_SIE_MODES)}."
        )
    models = _load_models()
    typer.echo(f"SIE warmup (mode={effective_mode})")
    for key, spec in models.items():
        if not isinstance(spec, dict) or "id" not in spec:
            continue
        verified = spec.get("verified", False)
        optional = " [optional]" if spec.get("optional") else ""
        typer.echo(f"  - {key}: {spec['id']} (verified={verified}){optional}")
    if effective_mode == "replay":
        typer.echo("Replay mode active: no live network calls made.")
        return
    if not os.getenv("SIE_API_KEY"):
        typer.echo(f"SIE_API_KEY is not set; cannot run {effective_mode} warmup.", err=True)
        raise typer.Exit(code=1)
    if not run:
        typer.echo(f"Model list checked; pending T0 probe (mode={effective_mode}). No network calls made; "
                   "add --run to warm every model by running C1 once.")
        return
    # Warm every serverless model the demo touches by running case C1 once (cold loads can take a minute).
    os.environ["SIE_MODE"] = effective_mode
    try:
        rows = _run_cases(["C1"])
    except Exception as exc:  # report and fail loudly: the first live call is where T0 shapes get confirmed
        typer.echo(f"Warmup failed ({type(exc).__name__}): {exc}", err=True)
        raise typer.Exit(code=1) from exc
    _print_rows(rows)
    typer.echo("Warmup done: every model the demo uses answered once.")


def _summarize_case_calls(path: Any) -> dict[str, Any]:
    """Aggregate call counts and USD costs for a single runs/<case>/sie_calls.jsonl."""
    case_total = 0.0
    case_calls = 0
    case_estimated = False
    by_model: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "cost_usd": 0.0, "estimated": False}
    )

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        model = entry.get("model", "unknown")
        method = entry.get("method", "")
        raw_cost = entry.get("cost_usd")
        if _is_number(raw_cost):
            call_cost = float(raw_cost)
            is_est = bool(entry.get("estimated", False))
        else:
            est = estimate_cost(model, method)
            call_cost = est if est is not None else 0.0
            is_est = True

        case_calls += 1
        case_total += call_cost
        case_estimated = case_estimated or is_est
        m_rec = by_model[model]
        m_rec["calls"] += 1
        m_rec["cost_usd"] += call_cost
        m_rec["estimated"] = m_rec["estimated"] or is_est

    return {
        "calls": case_calls,
        "cost_usd": round(case_total, 6),
        "estimated": case_estimated,
        "models": {
            m: {"calls": info["calls"], "cost_usd": round(info["cost_usd"], 6), "estimated": info["estimated"]}
            for m, info in sorted(by_model.items())
        },
    }


def _summarize_calls(paths: list[Any]) -> dict[str, Any]:
    """Summarize SIE call logs across one or more case files."""
    per_case: dict[str, dict[str, Any]] = {}
    agg_models: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "cost_usd": 0.0, "estimated": False}
    )
    grand_total = 0.0
    grand_calls = 0
    grand_estimated = False

    for path in paths:
        case_summary = _summarize_case_calls(path)
        per_case[path.parent.name] = case_summary
        grand_total += case_summary["cost_usd"]
        grand_calls += case_summary["calls"]
        grand_estimated = grand_estimated or case_summary["estimated"]
        for model, minfo in case_summary["models"].items():
            agg = agg_models[model]
            agg["calls"] += minfo["calls"]
            agg["cost_usd"] += minfo["cost_usd"]
            agg["estimated"] = agg["estimated"] or minfo["estimated"]

    return {
        "cases": per_case,
        "models": {
            m: {"calls": info["calls"], "cost_usd": round(info["cost_usd"], 6), "estimated": info["estimated"]}
            for m, info in sorted(agg_models.items())
        },
        "total_calls": grand_calls,
        "total_cost_usd": round(grand_total, 6),
        "grand_total_usd": round(grand_total, 6),
        "estimated": grand_estimated,
    }


def _render_cost_report(summary: dict[str, Any], json_out: bool) -> None:
    """Print summary as JSON or human-readable lines."""
    if json_out:
        typer.echo(json.dumps(summary, indent=2))
        return
    for cid, cinfo in sorted(summary["cases"].items()):
        est_tag = " (estimated)" if cinfo["estimated"] else ""
        typer.echo(f"Case {cid}: {cinfo['calls']} calls, ${cinfo['cost_usd']:.6f}{est_tag}")
        for model, minfo in cinfo["models"].items():
            m_est = " (estimated)" if minfo["estimated"] else ""
            typer.echo(f"  - {model}: {minfo['calls']} calls, ${minfo['cost_usd']:.6f}{m_est}")
    g_est = " (estimated)" if summary["estimated"] else ""
    typer.echo(f"Total: {summary['total_calls']} calls, ${summary['grand_total_usd']:.6f}{g_est}")


@app.command("cost-report")
def cost_report(
    case_id: str | None = typer.Argument(None, help="Case ID (defaults to all cases in runs/)."),
    json_out: bool = typer.Option(False, "--json", help="Emit JSON output."),
) -> None:
    """Summarize SIE call counts and USD costs from runs/<case>/sie_calls.jsonl."""
    runs_root = ROOT / "runs"
    paths = [runs_root / case_id / "sie_calls.jsonl"] if case_id else sorted(runs_root.glob("*/sie_calls.jsonl"))
    existing = [p for p in paths if p.exists()]
    if not existing:
        if json_out:
            empty = {"cases": {}, "models": {}, "grand_total_usd": 0.0, "estimated": True}
            typer.echo(json.dumps(empty, indent=2))
        else:
            typer.echo("No sie_calls.jsonl files found.")
        return

    summary = _summarize_calls(existing)
    _render_cost_report(summary, json_out)
