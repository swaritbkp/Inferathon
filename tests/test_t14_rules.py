"""Failing-first tests for T14: rules engine, readiness roll-up, and incremental depends_on re-check."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# Pipeline artefacts come from a temp root built by conftest.all_cases_root, never the repo's gitignored runs/.
RUNS_SRC: dict[str, Path] = {"root": ROOT}


@pytest.fixture(autouse=True)
def _runs_source(all_cases_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(RUNS_SRC, "root", all_cases_root)


def _copy_case_runs(case_id: str, dst_root: Path) -> None:
    src_runs = RUNS_SRC["root"] / "runs" / case_id
    dst_runs = dst_root / "runs" / case_id
    dst_runs.mkdir(parents=True, exist_ok=True)
    later_stage = {"drafts.json", "approvals.json"}  # T16+ artefacts; T14 tests pin the stage-9 inputs
    for f in src_runs.iterdir():
        if f.is_file() and f.name not in later_stage:
            (dst_runs / f.name).write_bytes(f.read_bytes())

    src_case = ROOT / "data" / "cases" / case_id
    dst_case = dst_root / "data" / "cases" / case_id
    dst_case.mkdir(parents=True, exist_ok=True)
    if (src_case / "case.yaml").is_file():
        (dst_case / "case.yaml").write_bytes((src_case / "case.yaml").read_bytes())


def _copy_rules_and_config(dst_root: Path) -> None:
    for rel in ("rules", "config", "schemas"):
        src = ROOT / rel
        dst = dst_root / rel
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst)


def _ensure_c2_photo_checks(dst_root: Path) -> None:
    pc_path = dst_root / "runs" / "C2" / "photo_checks.json"
    if pc_path.is_file():
        return
    # C2 was forged in T8 before photo_check (T9-T10); populate deterministic photo_checks if missing
    pc_data = [
        {
            "item_id": "C2-item-006",
            "photo_type": "array_photo",
            "module_boxes": [
                [185.0, 260.0, 465.0, 430.0],
                [493.0, 260.0, 773.0, 430.0],
                [801.0, 260.0, 1081.0, 430.0],
                [185.0, 456.0, 465.0, 626.0],
                [493.0, 456.0, 773.0, 626.0],
                [801.0, 456.0, 1081.0, 626.0],
            ],
            "module_count": 6,
            "edge_cut": False,
            "blur": 631.96,
            "geo_overlay": {
                "present": True,
                "lat": 30.901,
                "lon": 75.8573,
                "timestamp": "29/11/2026 15:25 IST",
            },
            "exif": {
                "lat": 30.901,
                "lon": 75.8573,
                "time": "2026:11:29 15:25:00",
            },
            "issues": [],
        },
        {
            "item_id": "C2-item-007",
            "photo_type": "inverter_label",
            "blur": 492.52,
            "exif": {"time": "2026:11:29 15:27:00"},
            "serial": {
                "value": "INV3K-24-0092",
                "conf": 0.95,
                "ocr_agree": True,
                "crop_box": [216.0, 213.0, 984.0, 657.0],
            },
            "issues": [],
        },
    ]
    pc_path.write_text(json.dumps(pc_data, indent=2) + "\n", encoding="utf-8")


def _load_claims_by_id() -> dict[str, dict[str, Any]]:
    claims: dict[str, dict[str, Any]] = {}
    for p in sorted((ROOT / "rules" / "claims").glob("*.yaml")):
        for entry in yaml.safe_load(p.read_text(encoding="utf-8")) or []:
            if entry.get("applies_to", "case") == "case":  # design-only sizing rules are not case verdicts (D-020)
                claims[str(entry["id"])] = entry
    return claims


def test_rules_c1_to_c5_verdicts_and_readiness(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.rules import compute_case_readiness, decide_case
    from tools.scan_pii import PATTERNS

    _copy_rules_and_config(tmp_path)
    for cid in ("C1", "C2", "C3", "C4", "C5"):
        _copy_case_runs(cid, tmp_path)
    _ensure_c2_photo_checks(tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    verdict_schema = json.loads((ROOT / "schemas" / "verdict.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(verdict_schema)
    claims_by_id = _load_claims_by_id()

    runner = CliRunner()
    for cid in ("C1", "C2", "C3", "C4", "C5"):
        if cid == "C1":
            res = runner.invoke(cli.app, ["decide", cid])
            assert res.exit_code == 0, res.output
            verdicts = json.loads((tmp_path / "runs" / cid / "verdicts.json").read_text(encoding="utf-8"))
        else:
            verdicts = decide_case(cid, root=tmp_path)

        out_path = tmp_path / "runs" / cid / "verdicts.json"
        assert out_path.is_file()
        assert len(verdicts) == len(claims_by_id)

        for v in verdicts:
            errors = list(validator.iter_errors(v))
            assert not errors, f"{cid} verdict schema error: {errors}"
            claim = claims_by_id[v["rule_id"]]
            assert v["source_url"] == claim["source_url"]
            assert v["official"] is bool(claim["official"])

        raw_out = out_path.read_text(encoding="utf-8")
        for rule_name, pattern in PATTERNS:
            assert not pattern.search(raw_out), f"{cid}/verdicts.json leaked {rule_name}"

        by_rule = {v["rule_id"]: v for v in verdicts}
        case_yaml = yaml.safe_load((ROOT / "data" / "cases" / cid / "case.yaml").read_text(encoding="utf-8"))
        expected = case_yaml["expected"]
        for rid, exp_status in expected.get("verdicts", {}).items():
            assert by_rule[rid]["status"] == exp_status, (
                f"{cid} rule {rid}: expected {exp_status}, got {by_rule[rid]}"
            )

        readiness = compute_case_readiness(cid, verdicts, root=tmp_path)
        assert readiness == expected["readiness"], f"{cid} readiness mismatch: {readiness}"

    # Approving bank_change in C5 approvals.json flips DOC-BANK-CHANGE to pass
    c5_approvals = tmp_path / "runs" / "C5" / "approvals.json"
    c5_approvals.write_text(
        json.dumps(
            [
                {
                    "approval_id": "APR-C5-BANK",
                    "kind": "bank_change",
                    "summary": "Installer confirmed new bank passbook",
                    "reason": "Verified in person",
                    "status": "approved",
                }
            ]
        ),
        encoding="utf-8",
    )
    c5_after = decide_case("C5", root=tmp_path)
    c5_bank_verdict = next(v for v in c5_after if v["rule_id"] == "DOC-BANK-CHANGE")
    assert c5_bank_verdict["status"] == "pass"
    assert compute_case_readiness("C5", c5_after, root=tmp_path) == "ready_for_inspection"


def test_rules_e1_to_e11_verdicts_and_readiness(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.rules import compute_case_readiness, decide_case

    _copy_rules_and_config(tmp_path)
    # Include C1..C5 as sibling cases so E5 detects C1 duplicate serials while C1 stays clean
    for cid in ("C1", "C2", "C3", "C4", "C5", *(f"E{i}" for i in range(1, 12))):
        _copy_case_runs(cid, tmp_path)
    _ensure_c2_photo_checks(tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)

    verdict_schema = json.loads((ROOT / "schemas" / "verdict.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(verdict_schema)

    # Ensure C1 stays ready_for_inspection even when E5 is present in runs/
    c1_verdicts = decide_case("C1", root=tmp_path)
    c1_dup = next(v for v in c1_verdicts if v["rule_id"] == "MOD-SERIAL-DUPLICATE")
    assert c1_dup["status"] == "pass"
    assert compute_case_readiness("C1", c1_verdicts, root=tmp_path) == "ready_for_inspection"

    for idx in range(1, 12):
        eid = f"E{idx}"
        verdicts = decide_case(eid, root=tmp_path)
        for v in verdicts:
            assert not list(validator.iter_errors(v)), f"{eid} schema error: {v}"

        by_rule = {v["rule_id"]: v for v in verdicts}
        case_yaml = yaml.safe_load((ROOT / "data" / "cases" / eid / "case.yaml").read_text(encoding="utf-8"))
        expected = case_yaml["expected"]
        readiness = compute_case_readiness(eid, verdicts, root=tmp_path)
        assert readiness == expected["readiness"], f"{eid} readiness={readiness}, expected={expected['readiness']}"

        for rid, exp_status in expected.get("verdicts", {}).items():
            if rid.startswith("MSG-"):
                # MSG-* are evaluated in T17; T14 marks them not_applicable and E10 triggers DOC-BANK-CHANGE
                assert by_rule[rid]["status"] == "not_applicable"
                continue
            assert by_rule[rid]["status"] == exp_status, (
                f"{eid} rule {rid}: expected {exp_status}, got {by_rule[rid]}"
            )

    # Explicit E10 check for T14
    e10_verdicts = {v["rule_id"]: v for v in json.loads((tmp_path / "runs" / "E10" / "verdicts.json").read_text())}
    assert e10_verdicts["DOC-BANK-CHANGE"]["status"] == "hold_money"


def test_incremental_depends_on_recheck(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya import rules as rules_mod

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C3", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    loaded_rules = rules_mod.load_rules(tmp_path)
    changed_keys = ["photo.inverter.serial", "photo.inverter.serial_conf", "photo.inverter.blur"]
    affected = rules_mod.affected_rules(loaded_rules, changed_keys)
    assert affected == {"PH-INVERTER-SERIAL", "PH-BLUR"}

    initial = rules_mod.decide_case("C3", root=tmp_path)
    assert rules_mod.compute_case_readiness("C3", initial, root=tmp_path) == "needs_fixes"
    init_by_id = {v["rule_id"]: v for v in initial}
    assert init_by_id["PH-INVERTER-SERIAL"]["status"] == "ask"
    assert init_by_id["PH-BLUR"]["status"] == "ask"

    # Simulate crew resending a sharp, readable inverter sticker photo
    pc_path = tmp_path / "runs" / "C3" / "photo_checks.json"
    photo_checks = json.loads(pc_path.read_text(encoding="utf-8"))
    for pc in photo_checks:
        if pc["photo_type"] == "inverter_label":
            pc["blur"] = 485.0
            pc["serial"]["conf"] = 0.95
            pc["serial"]["ocr_agree"] = True
            pc["issues"] = []
    pc_path.write_text(json.dumps(photo_checks, indent=2) + "\n", encoding="utf-8")

    # Track which evaluators get invoked during incremental recheck
    evaluated_ids: list[str] = []
    orig_evaluators = dict(rules_mod.EVALUATORS)

    def _wrapped(rid: str, fn):
        def _inner(ctx):
            evaluated_ids.append(rid)
            return fn(ctx)

        return _inner

    monkeypatch.setattr(
        rules_mod,
        "EVALUATORS",
        {rid: _wrapped(rid, fn) for rid, fn in orig_evaluators.items()},
    )

    runner = CliRunner()
    res = runner.invoke(
        cli.app,
        [
            "decide",
            "C3",
            "--changed",
            "photo.inverter.serial",
            "--changed",
            "photo.inverter.serial_conf",
            "--changed",
            "photo.inverter.blur",
        ],
    )
    assert res.exit_code == 0, res.output
    assert set(evaluated_ids) == {"PH-INVERTER-SERIAL", "PH-BLUR"}

    updated = json.loads((tmp_path / "runs" / "C3" / "verdicts.json").read_text(encoding="utf-8"))
    upd_by_id = {v["rule_id"]: v for v in updated}
    assert upd_by_id["PH-INVERTER-SERIAL"]["status"] == "pass"
    assert upd_by_id["PH-BLUR"]["status"] == "pass"
    assert rules_mod.compute_case_readiness("C3", updated, root=tmp_path) == "ready_for_inspection"


def test_rules_additional_branches_and_negative_cases(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.rules import (
        compute_readiness,
        decide_case,
        load_rules,
    )

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C1", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    # Snapshot rules/claims/*.yaml before/after to verify rules/ is untouched
    claims_before = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((ROOT / "rules" / "claims").glob("*.yaml"))
    }

    # Negative 1: missing fields.json raises FileNotFoundError & CLI exits non-zero
    with pytest.raises(FileNotFoundError):
        decide_case("NO_SUCH_CASE", root=tmp_path)
    runner = CliRunner()
    bad_cli = runner.invoke(cli.app, ["decide", "NO_SUCH_CASE"])
    assert bad_cli.exit_code != 0

    # Negative 2: unknown rule id in custom claims file fails explicitly
    bad_rules_root = tmp_path / "bad_rules_ws"
    _copy_rules_and_config(bad_rules_root)
    _copy_case_runs("C1", bad_rules_root)
    (bad_rules_root / "rules" / "claims" / "custom.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "UNKNOWN-RULE-999",
                    "what": "Bogus rule",
                    "severity": "hold",
                    "source_url": "https://example.invalid",
                    "source_title": "Test",
                    "read_on": "2026-12-01",
                    "official": False,
                    "confidence": "assumption",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises((KeyError, ValueError)):
        decide_case("C1", root=bad_rules_root)

    # DEF-15-DAY clock branch when defect_notice_date is set in case.yaml
    c1_case_path = tmp_path / "data" / "cases" / "C1" / "case.yaml"
    c1_case = yaml.safe_load(c1_case_path.read_text(encoding="utf-8"))
    c1_case["defect_notice_date"] = "2026-12-01"
    c1_case_path.write_text(yaml.safe_dump(c1_case), encoding="utf-8")
    v_clock = decide_case("C1", root=tmp_path)
    def_v = next(v for v in v_clock if v["rule_id"] == "DEF-15-DAY")
    assert def_v["status"] == "clock"

    # Within-case duplicate module serials trigger MOD-SERIAL-DUPLICATE=hold
    f_path = tmp_path / "runs" / "C1" / "fields.json"
    fields_data = json.loads(f_path.read_text(encoding="utf-8"))
    for rec in fields_data:
        if rec["doc_type"] == "dcr_undertaking":
            rec["fields"]["module_serials"]["normalized"] = ["PR540-26-000101", "PR540-26-000101"]
    f_path.write_text(json.dumps(fields_data, indent=2), encoding="utf-8")
    v_dup = decide_case("C1", root=tmp_path)
    dup_v = next(v for v in v_dup if v["rule_id"] == "MOD-SERIAL-DUPLICATE")
    assert dup_v["status"] == "hold"
    assert dup_v["reason_code"] == "SERIAL_DUPLICATE_IN_CASE"

    # compute_readiness precedence: hold_money > on_hold > needs_fixes > ready_for_inspection
    assert compute_readiness([{"status": "hold"}, {"status": "hold_money"}]) == "hold_money"
    assert compute_readiness([{"status": "ask"}, {"status": "hold"}]) == "on_hold"
    assert compute_readiness([{"status": "pass"}, {"status": "needs_human"}]) == "needs_fixes"
    assert compute_readiness([{"status": "pass"}], translations=[{"route": "ask_path"}]) == "needs_fixes"
    assert compute_readiness([{"status": "pass"}], voice_notes=[{"route": "ask_path"}]) == "needs_fixes"
    assert compute_readiness([{"status": "pass"}, {"status": "not_applicable"}]) == "ready_for_inspection"

    # Photo & bank ask branches + optional decider fallback
    from surya.rules import (
        _eval_doc_bank_legible,
        _eval_ph_applicant_with_plant,
        _eval_ph_net_meter,
        _load_context,
        decide_text_claim,
    )

    ctx = _load_context("C1", tmp_path)
    assert decide_text_claim(ctx, "6 panels installed", "Are panels installed?") is None
    assert decide_text_claim(ctx, "6 panels installed", "Are panels installed?", force=True) is None
    ctx.photo_checks = [
        {"item_id": "S1", "photo_type": "selfie_with_plant", "issues": ["missing_selfie_with_plant"]},
        {"item_id": "M1", "photo_type": "net_meter", "meter_no": {"value": "", "conf": 0.0, "ocr_agree": False}, "issues": ["missing_meter_no"]},
    ]
    assert _eval_ph_applicant_with_plant(ctx)[0] == "ask"
    assert _eval_ph_net_meter(ctx)[0] == "ask"
    ctx.photo_checks[1] = {
        "item_id": "M1",
        "photo_type": "net_meter",
        "meter_no": {"value": "NM998877", "conf": 0.94, "ocr_agree": True},
        "issues": [],
    }
    assert _eval_ph_net_meter(ctx)[0] == "pass"
    ctx.fields = [r for r in ctx.fields if r.get("doc_type") != "bank_passbook"]
    assert _eval_doc_bank_legible(ctx)[0] == "ask"

    assert len(load_rules(tmp_path)) >= 22
    claims_after = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((ROOT / "rules" / "claims").glob("*.yaml"))
    }
    assert claims_before == claims_after


def test_c2_readiness_and_full_verdicts(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.rules import compute_case_readiness, decide_case

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C2", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)

    # Without photo_checks.json (raw C2 runs/ state), photo rules hold/ask cleanly without crashing
    c2_no_photos = tmp_path / "runs" / "C2" / "photo_checks.json"
    if c2_no_photos.is_file():
        c2_no_photos.unlink()
    verdicts_no_pc = decide_case("C2", root=tmp_path)
    by_id_no_pc = {v["rule_id"]: v for v in verdicts_no_pc}
    assert by_id_no_pc["PH-GEO-OVERLAY"]["status"] == "hold"
    assert by_id_no_pc["PH-GEO-OVERLAY"]["reason_code"] == "ARRAY_PHOTO_MISSING"
    assert by_id_no_pc["PH-ALL-MODULES"]["status"] == "hold"
    assert by_id_no_pc["PH-ALL-MODULES"]["reason_code"] == "ARRAY_PHOTO_MISSING"
    assert by_id_no_pc["PH-INVERTER-SERIAL"]["status"] == "ask"
    assert by_id_no_pc["PH-INVERTER-SERIAL"]["reason_code"] == "INVERTER_PHOTO_MISSING"
    assert by_id_no_pc["PH-BLUR"]["status"] == "ask"
    assert by_id_no_pc["PH-BLUR"]["reason_code"] == "NO_SITE_PHOTOS"
    assert by_id_no_pc["PH-GEO-NEAR-SITE"]["status"] == "ask"
    assert by_id_no_pc["PH-GEO-NEAR-SITE"]["reason_code"] == "ARRAY_PHOTO_MISSING"
    assert compute_case_readiness("C2", verdicts_no_pc, root=tmp_path) == "on_hold"

    # With C2 photo_checks.json populated, all expected rules pass and readiness is ready_for_inspection
    _ensure_c2_photo_checks(tmp_path)
    verdicts = decide_case("C2", root=tmp_path)
    by_id = {v["rule_id"]: v for v in verdicts}
    expected_pairs = {
        "DOC-NAME-MATCH": ("pass", "NAME_MATCH"),
        "DOC-CONSUMER-NO": ("pass", "CONSUMER_NO_MATCH"),
        "DOC-CATEGORY-DOMESTIC": ("pass", "CATEGORY_DOMESTIC"),
        "DOC-BANK-LEGIBLE": ("pass", "BANK_DOC_LEGIBLE"),
        "DOC-IFSC-FORMAT": ("pass", "IFSC_FORMAT_VALID"),
        "DOC-BANK-CHANGE": ("pass", "BANK_ACCOUNT_CONSISTENT"),
        "MOD-ALMM": ("pass", "ALMM_LISTED"),
        "MOD-DCR-DECLARED": ("pass", "DCR_DECLARED"),
        "MOD-SERIALS-DCR": ("pass", "SERIALS_MATCH_DCR"),
        "MOD-SERIAL-DUPLICATE": ("pass", "SERIALS_UNIQUE"),
        "DEF-15-DAY": ("not_applicable", "NO_DEFECT_NOTICE"),
        "PH-GEO-OVERLAY": ("pass", "GEO_OVERLAY_PRESENT"),
        "PH-ALL-MODULES": ("pass", "ALL_MODULES_VISIBLE"),
        "PH-APPLICANT-WITH-PLANT": ("not_applicable", "SELFIE_NOT_SUBMITTED"),
        "PH-INVERTER-SERIAL": ("pass", "INVERTER_SERIAL_LEGIBLE"),
        "PH-NET-METER": ("not_applicable", "NET_METER_NOT_SUBMITTED"),
        "PH-BLUR": ("pass", "PHOTOS_SHARP"),
        "PH-GEO-NEAR-SITE": ("pass", "GEO_NEAR_SITE"),
        "MSG-NO-PII": ("not_applicable", "NO_DRAFTS_YET"),
        "MSG-NO-PROMISE": ("not_applicable", "NO_DRAFTS_YET"),
        "MSG-LANGUAGE": ("not_applicable", "NO_DRAFTS_YET"),
        "MSG-GUARD": ("not_applicable", "NO_DRAFTS_YET"),
    }
    assert set(by_id) == set(expected_pairs)
    for rid, (exp_status, exp_reason) in expected_pairs.items():
        assert by_id[rid]["status"] == exp_status
        assert by_id[rid]["reason_code"] == exp_reason
    assert compute_case_readiness("C2", verdicts, root=tmp_path) == "ready_for_inspection"


def test_msg_rules_with_drafts_variants(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.rules import compute_case_readiness, decide_case
    from tools.scan_pii import PATTERNS

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C1", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)

    verdict_schema = json.loads((ROOT / "schemas" / "verdict.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(verdict_schema)
    msg_ids = ("MSG-NO-PII", "MSG-NO-PROMISE", "MSG-LANGUAGE", "MSG-GUARD")
    drafts_path = tmp_path / "runs" / "C1" / "drafts.json"

    # Empty drafts.json -> not_applicable / NO_DRAFTS_YET (no confidence field)
    drafts_path.write_text("[]\n", encoding="utf-8")
    v_empty = {v["rule_id"]: v for v in decide_case("C1", root=tmp_path)}
    for rid in msg_ids:
        assert v_empty[rid]["status"] == "not_applicable"
        assert v_empty[rid]["reason_code"] == "NO_DRAFTS_YET"
        assert "confidence" not in v_empty[rid]

    # Passing drafts -> pass / DRAFTS_CHECKED, readiness remains ready_for_inspection
    passing_drafts = [
        {
            "reply_id": "C1-reply-001",
            "to_role": "customer",
            "language": "hi",
            "text": "Kripya apna passbook bhej dein.",
            "guard": {"model": "qwen3guard-gen-4b", "verdict": "safe", "categories": [], "rule_blocks": []},
            "sendable": True,
        }
    ]
    drafts_path.write_text(json.dumps(passing_drafts, indent=2) + "\n", encoding="utf-8")
    v_pass_list = decide_case("C1", root=tmp_path)
    v_pass = {v["rule_id"]: v for v in v_pass_list}
    for rid in msg_ids:
        assert not list(validator.iter_errors(v_pass[rid]))
        assert v_pass[rid]["status"] == "pass"
        assert v_pass[rid]["reason_code"] == "DRAFTS_CHECKED"
    assert compute_case_readiness("C1", v_pass_list, root=tmp_path) == "ready_for_inspection"

    # Blocked + unverified drafts: since T17 the MSG-* rules read the guard result and the shared code
    # checks, so a promise + unsafe/controversial guard verdicts fail (block) without leaking PII.
    mixed_drafts = [
        {
            "reply_id": "C1-reply-002",
            "to_role": "customer",
            "language": "en",
            "text": "Subsidy payout guaranteed tomorrow.",
            "guard": {
                "model": "qwen3guard-gen-4b",
                "verdict": "unsafe",
                "categories": ["policy"],
                "rule_blocks": ["MSG-NO-PROMISE", "MSG-GUARD"],
            },
            "sendable": False,
        },
        {
            "reply_id": "C1-reply-003",
            "to_role": "crew",
            "language": "en",
            "text": "Please re-check inverter sticker.",
            "guard": {"model": "qwen3guard-gen-4b", "verdict": "controversial", "categories": []},
            "sendable": False,
        },
    ]
    drafts_path.write_text(json.dumps(mixed_drafts, indent=2) + "\n", encoding="utf-8")
    v_mixed_list = decide_case("C1", root=tmp_path)
    v_mixed = {v["rule_id"]: v for v in v_mixed_list}
    expected_mixed = {
        "MSG-NO-PII": ("pass", "DRAFTS_CHECKED"),
        "MSG-NO-PROMISE": ("fail", "PROMISE_IN_DRAFT"),
        "MSG-LANGUAGE": ("pass", "DRAFTS_CHECKED"),
        "MSG-GUARD": ("fail", "GUARD_BLOCKED"),
    }
    for rid in msg_ids:
        assert not list(validator.iter_errors(v_mixed[rid]))
        assert (v_mixed[rid]["status"], v_mixed[rid]["reason_code"]) == expected_mixed[rid]
    assert compute_case_readiness("C1", v_mixed_list, root=tmp_path) == "on_hold"
    raw_verdicts = (tmp_path / "runs" / "C1" / "verdicts.json").read_text(encoding="utf-8")
    for rule_name, pattern in PATTERNS:
        assert not pattern.search(raw_verdicts), f"verdicts.json leaked {rule_name}"


def test_recheck_case_preserves_unaffected_and_handles_missing_and_noop(tmp_path: Path, monkeypatch) -> None:
    from surya import rules as rules_mod
    from surya import sie_client

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C1", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)

    verdicts_path = tmp_path / "runs" / "C1" / "verdicts.json"
    if verdicts_path.exists():
        verdicts_path.unlink()
    assert not verdicts_path.exists()

    # If verdicts.json does not exist yet, recheck_case falls back to full decide_case
    initial = rules_mod.recheck_case("C1", ["bank.ifsc"], root=tmp_path)
    assert verdicts_path.is_file()
    assert len(initial) == len(rules_mod.load_rules(tmp_path))

    # Inject sentinel values on unaffected rules to prove recheck_case preserves them untouched
    stored = json.loads(verdicts_path.read_text(encoding="utf-8"))
    for rec in stored:
        if rec["rule_id"] == "MOD-ALMM":
            rec["explanation_en"] = "SENTINEL_UNTOUCHED_MOD_ALMM"
        if rec["rule_id"] == "PH-GEO-OVERLAY":
            rec["reason_code"] = "SENTINEL_GEO_REASON"
    verdicts_path.write_text(json.dumps(stored, indent=2) + "\n", encoding="utf-8")

    # Mutate bank IFSC in fields.json so bank-dependent rules change on recheck
    fields_path = tmp_path / "runs" / "C1" / "fields.json"
    fields_data = json.loads(fields_path.read_text(encoding="utf-8"))
    for rec in fields_data:
        if rec["doc_type"] == "bank_passbook":
            rec["fields"]["ifsc"]["value"] = "BADIFSC"
            rec["fields"]["ifsc"]["normalized"] = None
    fields_path.write_text(json.dumps(fields_data, indent=2) + "\n", encoding="utf-8")

    evaluated_ids: list[str] = []
    orig_evaluators = dict(rules_mod.EVALUATORS)

    def _track(rid: str, fn):
        def _inner(ctx):
            evaluated_ids.append(rid)
            return fn(ctx)

        return _inner

    monkeypatch.setattr(
        rules_mod,
        "EVALUATORS",
        {rid: _track(rid, fn) for rid, fn in orig_evaluators.items()},
    )

    updated = rules_mod.recheck_case("C1", ["bank.ifsc"], root=tmp_path)
    assert set(evaluated_ids) == {"DOC-IFSC-FORMAT", "DOC-BANK-LEGIBLE", "DOC-BANK-CHANGE"}
    by_id = {v["rule_id"]: v for v in updated}
    assert by_id["DOC-IFSC-FORMAT"]["status"] == "ask"
    assert by_id["DOC-IFSC-FORMAT"]["reason_code"] == "IFSC_INVALID_FORMAT"
    assert by_id["MOD-ALMM"]["explanation_en"] == "SENTINEL_UNTOUCHED_MOD_ALMM"
    assert by_id["PH-GEO-OVERLAY"]["reason_code"] == "SENTINEL_GEO_REASON"
    assert rules_mod.compute_case_readiness("C1", updated, root=tmp_path) == "needs_fixes"

    # No-op changed keys invoke zero evaluators and preserve every verdict identically
    evaluated_ids.clear()
    noop = rules_mod.recheck_case("C1", ["", "unrelated.field"], root=tmp_path)
    assert evaluated_ids == []
    assert noop == updated

    # Missing rule entry in verdicts.json is re-evaluated even when changed_keys match nothing
    partial = [v for v in noop if v["rule_id"] != "DEF-15-DAY"]
    verdicts_path.write_text(json.dumps(partial, indent=2) + "\n", encoding="utf-8")
    evaluated_ids.clear()
    repaired = rules_mod.recheck_case("C1", ["unrelated.field"], root=tmp_path)
    assert evaluated_ids == ["DEF-15-DAY"]
    assert {v["rule_id"] for v in repaired} == {v["rule_id"] for v in updated}


def test_decide_text_claim_optional_and_replay_fixture_branches(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.rules import _load_context, decide_case, decide_text_claim

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C1", tmp_path)

    fixtures_dir = tmp_path / "tests" / "fixtures" / "sie"
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fixtures_dir)

    def _write_decider_fixture(question: str, text: str, response: Any) -> Path:
        model = sie_client.model_id("decider")
        key = sie_client._key(
            "classify_text",
            model,
            {"text": f"{question}\n{text}", "labels": ["yes", "no"]},
        )
        fx = fixtures_dir / f"{key}.json"
        fx.write_text(
            json.dumps({"method": "classify_text", "model": model, "response": response}),
            encoding="utf-8",
        )
        return fx

    ctx = _load_context("C1", tmp_path)
    q = "Does the sender propose paying cash or using any arbitrary bank account?"

    # 1. Optional decider (optional=True, force=False) skips SIE even when fixture exists
    _write_decider_fixture(q, "send to friend account", {"yes": 0.95, "no": 0.05})
    assert decide_text_claim(ctx, "send to friend account", q, force=False) is None

    # 2. force=True with blank text returns None; missing replay fixture falls back to None
    assert decide_text_claim(ctx, "   ", q, force=True) is None
    assert decide_text_claim(ctx, "no fixture for this text", q, force=True) is None

    # 3. force=True with recorded replay fixtures (yes / no / malformed response)
    assert decide_text_claim(ctx, "send to friend account", q, force=True) is True
    _write_decider_fixture(q, "please verify my account", {"yes": 0.12, "no": 0.88})
    assert decide_text_claim(ctx, "please verify my account", q, force=True) is False
    _write_decider_fixture(q, "malformed score dict", {"maybe": 1.0})
    assert decide_text_claim(ctx, "malformed score dict", q, force=True) is None

    # 4. Non-optional decider (optional: false) runs inside DOC-BANK-CHANGE on payment_talk items
    models_path = tmp_path / "config" / "models.yaml"
    models_cfg = yaml.safe_load(models_path.read_text(encoding="utf-8"))
    models_cfg["decider"]["optional"] = False
    models_path.write_text(yaml.safe_dump(models_cfg), encoding="utf-8")

    # Add a payment_talk item whose wording avoids regex _CASH_ANY_ACCT_RE
    cls_path = tmp_path / "runs" / "C1" / "classified.json"
    tr_path = tmp_path / "runs" / "C1" / "translations.json"
    cls_items = json.loads(cls_path.read_text(encoding="utf-8"))
    tr_items = json.loads(tr_path.read_text(encoding="utf-8"))
    cls_items.append({"item_id": "C1-item-999", "intent": "payment_talk"})
    subtle_msg = "transfer to cousin ledger instead"
    tr_items.append(
        {
            "item_id": "C1-item-999",
            "original_text": subtle_msg,
            "english_text": subtle_msg,
            "language": "en",
            "route": "passthrough",
        }
    )
    cls_path.write_text(json.dumps(cls_items, indent=2) + "\n", encoding="utf-8")
    tr_path.write_text(json.dumps(tr_items, indent=2) + "\n", encoding="utf-8")

    # Without replay fixture -> fallback None -> DOC-BANK-CHANGE stays pass
    v_missing = {v["rule_id"]: v for v in decide_case("C1", root=tmp_path)}
    assert v_missing["DOC-BANK-CHANGE"]["status"] == "pass"
    assert v_missing["DOC-BANK-CHANGE"]["reason_code"] == "BANK_ACCOUNT_CONSISTENT"

    # With "yes" replay fixture -> DOC-BANK-CHANGE triggers hold_money / PAYMENT_BAIT_DETECTED
    _write_decider_fixture(q, f"{subtle_msg} {subtle_msg}", {"yes": 0.92, "no": 0.08})
    v_hit = {v["rule_id"]: v for v in decide_case("C1", root=tmp_path)}
    assert v_hit["DOC-BANK-CHANGE"]["status"] == "hold_money"
    assert v_hit["DOC-BANK-CHANGE"]["reason_code"] == "PAYMENT_BAIT_DETECTED"
    assert v_hit["DOC-BANK-CHANGE"]["evidence"] == ["C1-item-999"]


def test_malformed_json_and_non_list_inputs(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.rules import decide_case, load_rules, recheck_case

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C1", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    runner = CliRunner()

    fields_path = tmp_path / "runs" / "C1" / "fields.json"
    orig_fields = fields_path.read_text(encoding="utf-8")

    # Malformed JSON in required fields.json
    fields_path.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        decide_case("C1", root=tmp_path)
    res_bad_json = runner.invoke(cli.app, ["decide", "C1"])
    assert res_bad_json.exit_code == 1
    assert "Error:" in res_bad_json.output

    # Non-list JSON object in fields.json
    fields_path.write_text('{"doc_type": "bill"}', encoding="utf-8")
    with pytest.raises(TypeError):
        decide_case("C1", root=tmp_path)
    res_non_list_fields = runner.invoke(cli.app, ["decide", "C1"])
    assert res_non_list_fields.exit_code == 1
    assert "Error:" in res_non_list_fields.output
    fields_path.write_text(orig_fields, encoding="utf-8")

    # Non-list JSON in optional matches.json
    matches_path = tmp_path / "runs" / "C1" / "matches.json"
    orig_matches = matches_path.read_text(encoding="utf-8")
    matches_path.write_text('{"unexpected": "dict"}', encoding="utf-8")
    with pytest.raises(TypeError):
        decide_case("C1", root=tmp_path)
    assert runner.invoke(cli.app, ["decide", "C1"]).exit_code == 1
    matches_path.write_text(orig_matches, encoding="utf-8")

    # Malformed JSON in optional drafts.json
    drafts_path = tmp_path / "runs" / "C1" / "drafts.json"
    drafts_path.write_text("[{broken", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        decide_case("C1", root=tmp_path)
    assert runner.invoke(cli.app, ["decide", "C1"]).exit_code == 1
    drafts_path.unlink()

    # Non-list JSON in existing verdicts.json during recheck_case
    verdicts_path = tmp_path / "runs" / "C1" / "verdicts.json"
    verdicts_path.write_text('{"rule_id": "DOC-NAME-MATCH"}', encoding="utf-8")
    with pytest.raises(TypeError):
        recheck_case("C1", ["bank.ifsc"], root=tmp_path)
    assert runner.invoke(cli.app, ["decide", "C1", "--changed", "bank.ifsc"]).exit_code == 1

    # Malformed rules/claims/*.yaml (non-list and entry missing id)
    bad_ws1 = tmp_path / "bad_claims_nonlist"
    _copy_rules_and_config(bad_ws1)
    (bad_ws1 / "rules" / "claims" / "bad.yaml").write_text("id: ONLY-A-DICT\n", encoding="utf-8")
    with pytest.raises(TypeError):
        load_rules(bad_ws1)

    bad_ws2 = tmp_path / "bad_claims_noid"
    _copy_rules_and_config(bad_ws2)
    (bad_ws2 / "rules" / "claims" / "bad.yaml").write_text("- what: missing id\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_rules(bad_ws2)


def test_cli_decide_changed_flags_out_and_error_exits(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C3", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)

    runner = CliRunner()
    custom_out = tmp_path / "custom" / "c3_verdicts.json"
    default_out = tmp_path / "runs" / "C3" / "verdicts.json"
    if default_out.exists():
        default_out.unlink()

    # Initial CLI run with --out writes only to custom_out
    res_init = runner.invoke(cli.app, ["decide", "C3", "--out", str(custom_out)])
    assert res_init.exit_code == 0, res_init.output
    assert custom_out.is_file()
    assert not default_out.exists()
    assert "readiness=needs_fixes" in res_init.output

    # Fix C3 inverter photo and re-run with --changed + --out
    pc_path = tmp_path / "runs" / "C3" / "photo_checks.json"
    photo_checks = json.loads(pc_path.read_text(encoding="utf-8"))
    for pc in photo_checks:
        if pc["photo_type"] == "inverter_label":
            pc["blur"] = 485.0
            pc["serial"]["conf"] = 0.95
            pc["serial"]["ocr_agree"] = True
            pc["issues"] = []
    pc_path.write_text(json.dumps(photo_checks, indent=2) + "\n", encoding="utf-8")

    res_recheck = runner.invoke(
        cli.app,
        [
            "decide",
            "C3",
            "--changed",
            "photo.inverter.serial",
            "--changed",
            "photo.inverter.serial_conf",
            "--changed",
            "photo.inverter.blur",
            "--out",
            str(custom_out),
        ],
    )
    assert res_recheck.exit_code == 0, res_recheck.output
    assert "readiness=ready_for_inspection" in res_recheck.output
    assert not default_out.exists()
    updated = {v["rule_id"]: v for v in json.loads(custom_out.read_text(encoding="utf-8"))}
    assert updated["PH-INVERTER-SERIAL"]["status"] == "pass"
    assert updated["PH-BLUR"]["status"] == "pass"

    # CLI error exit when --changed is passed for a missing case
    res_err = runner.invoke(cli.app, ["decide", "MISSING_CASE", "--changed", "bank.ifsc"])
    assert res_err.exit_code == 1
    assert "Error:" in res_err.output


def test_review_regressions_pii_masking_dcr_filter_source_url_and_nits(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.rules import (
        _eval_ph_geo_near_site,
        _extract_module_serials,
        _load_context,
        decide_case,
        decide_text_claim,
        load_rules,
    )

    _copy_rules_and_config(tmp_path)
    _copy_case_runs("C1", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)

    # 1. Should-Fix 1: decide_text_claim and _detect_cash_or_any_account_talk mask PII before SIE
    raw_id = "1000 2000 3456"
    seen_prompts: list[str] = []

    def _spy_classify(self, model_key: str, text: str, labels: list[str]) -> dict[str, float]:
        seen_prompts.append(text)
        return {"yes": 0.9, "no": 0.1}

    monkeypatch.setattr(sie_client.SIE, "classify_text", _spy_classify)
    ctx = _load_context("C1", tmp_path)
    assert decide_text_claim(ctx, f"transfer for id {raw_id}", "Bait?", force=True) is True
    assert len(seen_prompts) == 1
    assert raw_id not in seen_prompts[0]
    assert "XXXX XXXX 3456" in seen_prompts[0]

    # Also test end-to-end via DOC-BANK-CHANGE with non-optional decider and unredacted translations.json
    models_path = tmp_path / "config" / "models.yaml"
    models_cfg = yaml.safe_load(models_path.read_text(encoding="utf-8"))
    models_cfg["decider"]["optional"] = False
    models_path.write_text(yaml.safe_dump(models_cfg), encoding="utf-8")

    cls_path = tmp_path / "runs" / "C1" / "classified.json"
    tr_path = tmp_path / "runs" / "C1" / "translations.json"
    cls_items = json.loads(cls_path.read_text(encoding="utf-8"))
    tr_items = json.loads(tr_path.read_text(encoding="utf-8"))
    cls_items.append({"item_id": "C1-item-998", "intent": "payment_talk"})
    tr_items.append(
        {
            "item_id": "C1-item-998",
            "original_text": f"send to cousin ledger ref {raw_id}",
            "english_text": f"send to cousin ledger ref {raw_id}",
            "language": "en",
            "route": "passthrough",
        }
    )
    cls_path.write_text(json.dumps(cls_items, indent=2) + "\n", encoding="utf-8")
    tr_path.write_text(json.dumps(tr_items, indent=2) + "\n", encoding="utf-8")
    seen_prompts.clear()
    v_bait = {v["rule_id"]: v for v in decide_case("C1", root=tmp_path)}
    assert v_bait["DOC-BANK-CHANGE"]["status"] == "hold_money"
    assert v_bait["DOC-BANK-CHANGE"]["reason_code"] == "PAYMENT_BAIT_DETECTED"
    assert seen_prompts and all(raw_id not in p and "XXXX XXXX 3456" in p for p in seen_prompts)

    # 2. Should-Fix 2: _extract_module_serials filters strictly to dcr_undertaking
    records = [
        {"doc_type": "dcr_undertaking", "fields": {"module_serials": {"normalized": ["S-01", "S-02"]}}},
        {"doc_type": "text", "fields": {"module_serials": {"normalized": ["S-01", "S-02"]}}},
        {"doc_type": "voice_note", "fields": {"module_serials": {"value": "S-01, S-02"}}},
    ]
    assert _extract_module_serials(records) == ["S-01", "S-02"]

    fields_path = tmp_path / "runs" / "C1" / "fields.json"
    c1_fields = json.loads(fields_path.read_text(encoding="utf-8"))
    dcr_serials = next(
        r["fields"]["module_serials"]["normalized"] for r in c1_fields if r["doc_type"] == "dcr_undertaking"
    )
    c1_fields.append(
        {
            "item_id": "C1-item-997",
            "doc_type": "text",
            "fields": {
                "module_serials": {
                    "value": dcr_serials,
                    "normalized": dcr_serials,
                    "provenance": {"item_id": "C1-item-997", "model": "gliner2", "confidence": 0.9},
                }
            },
        }
    )
    fields_path.write_text(json.dumps(c1_fields, indent=2) + "\n", encoding="utf-8")
    v_serials = {v["rule_id"]: v for v in decide_case("C1", root=tmp_path)}
    assert v_serials["MOD-SERIAL-DUPLICATE"]["status"] == "pass"
    assert v_serials["MOD-SERIAL-DUPLICATE"]["reason_code"] == "SERIALS_UNIQUE"

    # 3. Should-Fix 3: load_rules rejects missing, null, or blank source_url
    for idx, bad_source in enumerate((None, "", "   ")):
        bad_ws = tmp_path / f"bad_source_{idx}"
        _copy_rules_and_config(bad_ws)
        (bad_ws / "rules" / "claims" / "bad_url.yaml").write_text(
            yaml.safe_dump([{"id": "BAD-URL-1", "what": "Missing source", "source_url": bad_source}]),
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="source_url"):
            load_rules(bad_ws)

    bad_ws_omit = tmp_path / "bad_source_omit"
    _copy_rules_and_config(bad_ws_omit)
    (bad_ws_omit / "rules" / "claims" / "bad_url.yaml").write_text(
        yaml.safe_dump([{"id": "BAD-URL-2", "what": "Omitted source"}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="source_url"):
        load_rules(bad_ws_omit)

    # 4. Nit 1: approved bank_change does not suppress cash/any-account bait hold
    approvals_path = tmp_path / "runs" / "C1" / "approvals.json"
    approvals_path.write_text(
        json.dumps([{"approval_id": "APR-1", "kind": "bank_change", "status": "approved"}]),
        encoding="utf-8",
    )
    v_approved_plus_bait = {v["rule_id"]: v for v in decide_case("C1", root=tmp_path)}
    assert v_approved_plus_bait["DOC-BANK-CHANGE"]["status"] == "hold_money"
    assert v_approved_plus_bait["DOC-BANK-CHANGE"]["reason_code"] == "PAYMENT_BAIT_DETECTED"

    # 5. Nit 3: missing site coordinates returns ask / SITE_COORDS_MISSING rather than dist=0.0 pass
    ctx_geo = _load_context("C1", tmp_path)
    ctx_geo.case_meta["site_lat"] = None
    ctx_geo.case_meta["site_lon"] = None
    status, reason, _, _, _ = _eval_ph_geo_near_site(ctx_geo)
    assert status == "ask"
    assert reason == "SITE_COORDS_MISSING"


