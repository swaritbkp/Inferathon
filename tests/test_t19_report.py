"""T19: case_report.json (final structured output) + static HTML report per case and an index."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {"C1": "ready_for_inspection", "C2": "ready_for_inspection", "C3": "needs_fixes",
            "C4": "on_hold", "C5": "hold_money"}


@pytest.mark.parametrize("cid", list(EXPECTED))
def test_case_report_json(pipeline_root: Path, cid: str) -> None:
    from surya.report import _schema_validator

    rep = json.loads((pipeline_root / "runs" / cid / "case_report.json").read_text(encoding="utf-8"))
    _schema_validator(ROOT).validate(rep)
    assert rep["readiness"] == EXPECTED[cid] and rep["synthetic"] is True
    assert len(rep["verdicts"]) == 22 and len(rep["forms"]) == 2 and rep["replies"]
    u = rep["sie_usage"]
    assert u["calls"] > 0 and u["cost_usd"] > 0 and u["cost_is_estimate"] is True and u["mode"] == "replay"


@pytest.mark.parametrize("cid", list(EXPECTED))
def test_case_page_shows_everything(pipeline_root: Path, cid: str) -> None:
    html = (pipeline_root / "runs" / "report" / f"{cid}.html").read_text(encoding="utf-8")
    rep = json.loads((pipeline_root / "runs" / cid / "case_report.json").read_text(encoding="utf-8"))
    assert "Synthetic data" in html and "MOCK — not submitted" in html
    for v in rep["verdicts"]:
        assert v["rule_id"] in html and v["reason_code"] in html
    assert "https://jbvnl.co.in/" in html  # cited sources are linked
    for section in ("Approval queue", "Checks (rules with sources)", "Drafted replies (guarded)", "Mock forms",
                    "Matches", "Inputs (WhatsApp trail)", "Provenance", "SIE usage and cost"):
        assert section in html
    assert "<script" not in html.lower() and not re.search(r"""src=["']https?://""", html)
    for d in rep["replies"]:
        assert d["text"] in html


def test_pages_specific_to_demo_story(pipeline_root: Path) -> None:
    page = {c: (pipeline_root / "runs" / "report" / f"{c}.html").read_text(encoding="utf-8") for c in EXPECTED}
    assert "uv run surya approve C5 C5-A-bank-change" in page["C5"] and "fraud flag" in page["C5"]
    assert "two OCRs disagree" in page["C3"] and "इन्वर्टर" in page["C3"]
    assert "no_match" in page["C4"]
    index = (pipeline_root / "runs" / "report" / "index.html").read_text(encoding="utf-8")
    for cid in EXPECTED:
        assert f'href="{cid}.html"' in index
    assert "synthetic" in index


def test_html_escapes_untrusted_text(case_root: Path) -> None:
    from surya.report import build_case_report

    path = case_root / "runs" / "C1" / "drafts.json"
    drafts = json.loads(path.read_text(encoding="utf-8"))
    drafts[0]["text"] = "<script>alert(1)</script> & <b>hi</b>"
    path.write_text(json.dumps(drafts, ensure_ascii=False), encoding="utf-8")
    build_case_report("C1", root=case_root)
    html = (case_root / "runs" / "report" / "C1.html").read_text(encoding="utf-8")
    assert "<script>" not in html and "&lt;script&gt;alert(1)&lt;/script&gt; &amp; &lt;b&gt;hi&lt;/b&gt;" in html


def test_cli_run_report_and_demo(case_root: Path) -> None:
    from surya import cli

    runner = CliRunner()
    res = runner.invoke(cli.app, ["report", "C1"])
    assert res.exit_code == 0, res.output
    res = runner.invoke(cli.app, ["run", "C3"])
    assert res.exit_code == 0 and "OK C3" in res.output, res.output
    res = runner.invoke(cli.app, ["demo", "--all"])
    assert res.exit_code == 0, res.output
    assert res.output.count("OK ") == 5 and "XX " not in res.output


def test_missing_verdicts_raises(case_root: Path) -> None:
    from surya.report import build_case_report

    (case_root / "runs" / "C2" / "verdicts.json").unlink()
    with pytest.raises(FileNotFoundError):
        build_case_report("C2", root=case_root)
