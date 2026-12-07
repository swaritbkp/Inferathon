"""T20: eval harness scores the pipeline against case.yaml truth (docs/eval-plan.md)."""
from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner


def test_full_eval_replay_meets_targets(case_root: Path) -> None:
    from surya.eval import run_eval, to_markdown

    (case_root / "docs").mkdir()
    (case_root / "docs" / "progress.md").write_text("# Progress\n", encoding="utf-8")
    r = run_eval(mode="replay", root=case_root)
    m = r["metrics"]
    assert len(r["cases"]) == 16 and r["demo_readiness"] == "5/5"
    assert m["readiness"]["correct"] == m["readiness"]["total"] == 16
    assert r["false_accepts"] == 0 and m["match"]["total"] > 0
    assert m["guard_catch"]["correct"] == m["guard_catch"]["total"] == 1  # E10 bait caught
    assert m["guard_clean"]["correct"] == m["guard_clean"]["total"]  # 0 false blocks
    assert m["reply_lang"]["rate"] == 1.0 and m["hold"]["rate"] == 1.0
    assert m["verdict"]["rate"] >= 0.95 and m["field_doc"]["rate"] >= 0.90 and m["type"]["rate"] >= 0.95
    assert r["cost"]["demo_avg_calls"] > 0 and r["cost"]["cost_is_estimate"] is True
    saved = json.loads(Path(r["path"]).read_text(encoding="utf-8"))
    assert saved["mode"] == "replay" and saved["fixtures"] == "synthetic_offline_fixture_D008"
    md = to_markdown(r)
    assert "| Readiness | 16/16 (100%)" in md and "| E10 | hold_money | hold_money |" in md
    assert "Eval (replay)" in (case_root / "docs" / "progress.md").read_text(encoding="utf-8")
    assert (case_root / "docs" / "eval-latest.md").read_text(encoding="utf-8") == md


def test_scoring_catches_wrong_fields_and_false_accepts(case_root: Path) -> None:
    from surya.eval import METRIC_ROWS, Tally, score_case

    runs = case_root / "runs" / "C1"
    fields = json.loads((runs / "fields.json").read_text(encoding="utf-8"))
    bill = next(f for f in fields if f["doc_type"] == "bill")
    bill["fields"]["consumer_no"]["normalized"] = "9999999999"
    (runs / "fields.json").write_text(json.dumps(fields), encoding="utf-8")
    rep = json.loads((runs / "case_report.json").read_text(encoding="utf-8"))
    for mt in rep["matches"]:
        if mt["kind"] == "almm_model":
            mt["chosen"] = "MOCK-0001"  # a wrong "match"
    rep["readiness"] = "needs_fixes"
    (runs / "case_report.json").write_text(json.dumps(rep), encoding="utf-8")

    t = {k: Tally() for k, _, _ in METRIC_ROWS}
    t["match"] = Tally()
    out = score_case("C1", case_root, t, {})
    assert any(x.endswith(":consumer_no") for x in t["field_doc"].misses)
    assert out["false_accepts"] == ["C1:almm_model:C1-item-009"]
    assert t["readiness"].misses == ["C1:needs_fixes"]


def test_cli_eval(case_root: Path) -> None:
    from surya import cli

    res = CliRunner().invoke(cli.app, ["eval", "--cases", "C1,C4", "--no-log"])
    assert res.exit_code == 0, res.output
    assert "Mode: **replay**" in res.output and "| C4 | on_hold | on_hold |" in res.output
    assert not (case_root / "docs" / "eval-latest.md").exists()
    bad = CliRunner().invoke(cli.app, ["eval", "--mode", "prod"])
    assert bad.exit_code != 0
