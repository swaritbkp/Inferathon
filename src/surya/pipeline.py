"""End-to-end pipeline runner: one call per stage, in architecture order (docs/architecture.md)."""
from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from surya.sie_client import ROOT as DEFAULT_ROOT

DEMO_CASES = ("C1", "C2", "C3", "C4", "C5")
EVAL_VARIANTS = tuple(f"E{i}" for i in range(1, 12))


def _stages() -> list[tuple[str, Callable[..., Any]]]:
    # Imported lazily so `surya --help` stays fast and import cycles stay impossible.
    from surya.approvals import approvals_case
    from surya.classify import classify_case
    from surya.extract import extract_case
    from surya.forms import generate_forms
    from surya.guard import guard_case
    from surya.ingest import ingest_case
    from surya.match import match_case
    from surya.ocr import ocr_case
    from surya.photo_check import photo_check_case
    from surya.redact import redact_case
    from surya.replies import draft_case
    from surya.report import build_case_report
    from surya.rules import decide_case
    from surya.translate import translate_case
    from surya.voice import voice_case

    return [
        ("ingest", ingest_case),
        ("classify", classify_case),
        ("ocr", ocr_case),
        ("translate", translate_case),
        ("redact", redact_case),
        ("extract", extract_case),
        ("photo_check", photo_check_case),
        ("voice", voice_case),
        ("match", match_case),
        ("decide", decide_case),
        ("forms", generate_forms),
        ("replies", draft_case),
        ("guard", guard_case),
        ("approvals", approvals_case),
        ("decide_final", decide_case),
        ("report", build_case_report),
    ]


def run_case(case_id: str, *, root: Path | None = None, fresh_log: bool = True) -> dict[str, Any]:
    """Run every stage for `case_id`; returns {stage: seconds} plus the final case report."""
    base = root or DEFAULT_ROOT
    runs_dir = base / "runs" / case_id
    runs_dir.mkdir(parents=True, exist_ok=True)
    if fresh_log:
        log = runs_dir / "sie_calls.jsonl"
        if log.exists():
            log.unlink()
        # MSG-* rules read drafts; a rerun must not judge last run's drafts. Approvals are kept:
        # they hold the installer's recorded decisions, which the approvals stage merges.
        drafts = runs_dir / "drafts.json"
        if drafts.exists():
            drafts.unlink()
    timings: dict[str, float] = {}
    report: Any = None
    for name, fn in _stages():
        t0 = time.perf_counter()
        result = fn(case_id, root=base)
        timings[name] = round(time.perf_counter() - t0, 3)
        if name == "report":
            report = result
    return {"case_id": case_id, "timings_s": timings, "report": report}


RECHECK_STAGES = ("decide", "forms", "replies", "guard", "approvals", "decide_final", "report")


def recheck_after_decision(case_id: str, *, root: Path | None = None) -> dict[str, float]:
    """Re-run only the stages downstream of an installer decision (approve/reject)."""
    base = root or DEFAULT_ROOT
    stages = dict(_stages())
    timings: dict[str, float] = {}
    for name in RECHECK_STAGES:
        if name in stages:
            t0 = time.perf_counter()
            stages[name](case_id, root=base)
            timings[name] = round(time.perf_counter() - t0, 3)
    return timings
