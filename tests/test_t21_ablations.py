"""T21: the five ablations in docs/sie-model-map.md; unrecorded alternatives are pending, never invented."""
from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner


def test_ablations_replay(case_root: Path) -> None:
    from surya.ablations import ABLATIONS, ablations_markdown, run_ablations
    from surya.pipeline import DEMO_CASES

    log = case_root / "runs" / "C1" / "sie_calls.jsonl"
    before = log.read_text(encoding="utf-8")
    res = {r["name"]: r for r in run_ablations(list(DEMO_CASES), root=case_root)}
    assert tuple(res) == ABLATIONS
    rr = res["rerank"]
    import json

    on_list = sum(
        1
        for cid in ("C1", "C2", "C3", "C5")  # C4's module is not on the list, so top-1 is undefined there
        for m in json.loads((case_root / "runs" / cid / "matches.json").read_text(encoding="utf-8"))
        if m["kind"] == "almm_model"
    )
    assert rr["status"] == "measured" and rr["baseline"]["total"] == rr["variant"]["total"] == on_list >= 4
    assert rr["baseline"]["rate"] >= rr["variant"]["rate"]
    assert res["crop_ocr"]["status"] == "pending_live" and res["crop_ocr"]["variant"] is None
    assert res["crop_ocr"]["baseline"]["total"] == 5
    assert res["asr_translate"]["status"] == "pending_live"
    assert res["frontier_polish"]["status"] == "not_run" and res["frontier_polish"]["baseline"]["rate"] == 1.0
    assert res["dual_detector"]["baseline"]["total"] == 5
    md = ablations_markdown(list(res.values()))
    assert "[LIVE SIE RUN PENDING]" in md and "not built (SIE-only kept)" in md
    assert log.read_text(encoding="utf-8") == before  # ablation calls never touch a case's cost log
    assert (case_root / "runs" / "ablation" / "sie_calls.jsonl").is_file()


def test_eval_with_ablate_flag(case_root: Path) -> None:
    from surya import cli

    res = CliRunner().invoke(cli.app, ["eval", "--cases", "C1,C2", "--ablate", "--no-log"])
    assert res.exit_code == 0, res.output
    assert "| rerank | ALMM top-1 (module on list) |" in res.output and "crop_ocr" in res.output
