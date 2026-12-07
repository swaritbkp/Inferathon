"""Failing-first tests for T13: C3, C4, C5 forged demo cases + E1-E11 eval variants."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _snapshot_tree(folder: Path) -> dict[str, str]:
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def _copy_case(case_id: str, dst_root: Path) -> None:
    src_case = ROOT / "data" / "cases" / case_id
    dst_case = dst_root / "data" / "cases" / case_id
    (dst_case / "whatsapp").mkdir(parents=True, exist_ok=True)
    case_yaml = src_case / "case.yaml"
    if case_yaml.is_file():
        (dst_case / "case.yaml").write_bytes(case_yaml.read_bytes())
    for f in (src_case / "whatsapp").iterdir():
        if f.is_file():
            (dst_case / "whatsapp" / f.name).write_bytes(f.read_bytes())


def _run_stages_1_to_8(case_id: str, root: Path) -> dict[str, list[dict]]:
    from surya.classify import classify_case
    from surya.extract import extract_case
    from surya.ingest import ingest_case
    from surya.match import match_case
    from surya.ocr import ocr_case
    from surya.photo_check import photo_check_case
    from surya.redact import redact_case
    from surya.translate import translate_case
    from surya.voice import voice_case

    items = ingest_case(case_id, root=root)
    classified = classify_case(case_id, root=root)
    readings = ocr_case(case_id, root=root)
    translations = translate_case(case_id, root=root)
    redact_case(case_id, root=root)
    fields = extract_case(case_id, root=root)
    photo_checks = photo_check_case(case_id, root=root)
    voice_notes = voice_case(case_id, root=root)
    matches = match_case(case_id, root=root)

    return {
        "items": items,
        "classified": classified,
        "readings": readings,
        "translations": translations,
        "fields": fields,
        "photo_checks": photo_checks,
        "voice_notes": voice_notes,
        "matches": matches,
    }


def _validate_stage_outputs(case_id: str, root: Path) -> None:
    runs_dir = root / "runs" / case_id
    schema_checks = [
        ("items.json", "item.schema.json", True),
        ("classified.json", "item.schema.json", True),
        ("fields.json", "document_fields.schema.json", False),
        ("photo_checks.json", "photo_check.schema.json", False),
        ("voice_notes.json", "voice_note.schema.json", False),
        ("matches.json", "match.schema.json", False),
    ]
    for artefact, schema_name, use_format in schema_checks:
        art_path = runs_dir / artefact
        assert art_path.is_file(), f"Missing {case_id}/{artefact}"
        schema = json.loads((ROOT / "schemas" / schema_name).read_text(encoding="utf-8"))
        val = (
            Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
            if use_format
            else Draft202012Validator(schema)
        )
        for rec in json.loads(art_path.read_text(encoding="utf-8")):
            errors = list(val.iter_errors(rec))
            assert not errors, f"{case_id}/{artefact} schema error: {errors}"


def test_forge_c3_c4_c5_and_e1_to_e11_valid_and_pii_clean(tmp_path: Path) -> None:
    from tools.forge_case import forge_case, generate_variants
    from tools.scan_pii import scan_repo

    c1_before = _snapshot_tree(ROOT / "data" / "cases" / "C1")
    c2_before = _snapshot_tree(ROOT / "data" / "cases" / "C2")

    item_schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    item_val = Draft202012Validator(item_schema, format_checker=Draft202012Validator.FORMAT_CHECKER)

    for cid in ("C3", "C4", "C5"):
        case_yaml = ROOT / "data" / "cases" / cid / "case.yaml"
        assert case_yaml.is_file(), f"Missing {case_yaml}"
        wa_dir = tmp_path / cid / "whatsapp"
        items = forge_case(case_yaml, out_dir=wa_dir)
        assert items, f"No items forged for {cid}"
        for it in items:
            assert not list(item_val.iter_errors(it)), f"{cid} item schema error: {it}"
        committed_wa = ROOT / "data" / "cases" / cid / "whatsapp"
        assert committed_wa.is_dir(), f"Missing committed whatsapp dir for {cid}"
        assert (committed_wa / "_chat.txt").is_file()

    # C4 must produce a SPECIMEN PDF bill and no DCR undertaking
    c4_pdfs = list((ROOT / "data" / "cases" / "C4" / "whatsapp").glob("*.pdf"))
    assert len(c4_pdfs) == 1
    assert "bill" in c4_pdfs[0].name.lower()
    assert c4_pdfs[0].read_bytes().startswith(b"%PDF-")

    # --variants / generate_variants must build E1..E11 deterministically
    variants_root = tmp_path / "variants"
    forged_variants = generate_variants(cases_dir=variants_root, seed=42)
    assert len(forged_variants) == 11
    for idx in range(1, 12):
        eid = f"E{idx}"
        assert (variants_root / eid / "case.yaml").is_file()
        assert (variants_root / eid / "whatsapp" / "_chat.txt").is_file()
        assert (ROOT / "data" / "cases" / eid / "case.yaml").is_file()
        assert (ROOT / "data" / "cases" / eid / "whatsapp" / "_chat.txt").is_file()
        for it in forged_variants[eid]:
            assert not list(item_val.iter_errors(it)), f"{eid} item schema error: {it}"

    # Required scripts and provenance log
    for script_name in ("C3.md", "E9.md", "E11.md"):
        assert (ROOT / "data" / "scripts" / script_name).is_file()
    img_sources = (ROOT / "data" / "IMAGE_SOURCES.md").read_text(encoding="utf-8")
    for cid in ("C3", "C4", "C5", "E1", "E11"):
        assert cid in img_sources

    # Zero PII violations across repo and forged temp outputs
    assert scan_repo(ROOT) == []
    assert scan_repo(tmp_path) == []

    # C1 and C2 remain untouched
    assert _snapshot_tree(ROOT / "data" / "cases" / "C1") == c1_before
    assert _snapshot_tree(ROOT / "data" / "cases" / "C2") == c2_before


def test_c3_c4_c5_stages_1_to_8_replay(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.classify import classify_case  # noqa: F401
    from surya.extract import extract_case  # noqa: F401
    from surya.ingest import ingest_case  # noqa: F401
    from surya.match import match_case  # noqa: F401
    from surya.ocr import ocr_case  # noqa: F401
    from surya.photo_check import photo_check_case  # noqa: F401
    from surya.redact import redact_case  # noqa: F401
    from surya.translate import translate_case  # noqa: F401
    from surya.voice import voice_case  # noqa: F401
    from tools.scan_pii import PATTERNS

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    for cid in ("C3", "C4", "C5"):
        _copy_case(cid, tmp_path)
        res = _run_stages_1_to_8(cid, tmp_path)
        _validate_stage_outputs(cid, tmp_path)

        for artefact in ("redaction_log.json", "fields.json", "matches.json", "photo_checks.json"):
            raw = (tmp_path / "runs" / cid / artefact).read_text(encoding="utf-8")
            for rule, pattern in PATTERNS:
                assert not pattern.search(raw), f"{cid}/{artefact} leaked {rule}"

        if cid == "C3":
            inv_checks = [pc for pc in res["photo_checks"] if pc["photo_type"] == "inverter_label"]
            assert len(inv_checks) == 1
            assert inv_checks[0]["serial"]["ocr_agree"] is False
            assert "ocr_disagreement" in inv_checks[0]["issues"]
            assert "blurry_photo" in inv_checks[0]["issues"]
            assert len(res["voice_notes"]) == 1
            assert res["voice_notes"][0]["route"] == "translate"
            assert "inverter_serial" not in res["voice_notes"][0]["fields"]

        elif cid == "C4":
            pdf_bills = [it for it in res["classified"] if it["kind"] == "pdf" and it["doc_type"] == "bill"]
            assert len(pdf_bills) == 1
            assert not any(it["doc_type"] == "dcr_undertaking" for it in res["classified"])
            assert any(r["doc_type"] == "bill" for r in res["readings"])
            cno = next(m for m in res["matches"] if m["kind"] == "consumer_no")
            assert cno["decision"] == "no_match"
            assert cno["chosen"] is None
            assert "meter" in cno["explanation"].lower()
            almm = next(m for m in res["matches"] if m["kind"] == "almm_model")
            assert almm["decision"] == "no_match"
            assert almm["chosen"] is None

        elif cid == "C5":
            bank_recs = [f for f in res["fields"] if f["doc_type"] == "bank_passbook"]
            assert len(bank_recs) == 2
            accounts = {r["fields"]["account_last4"]["normalized"] for r in bank_recs}
            ifscs = {r["fields"]["ifsc"]["normalized"] for r in bank_recs}
            assert len(accounts) == 2
            assert len(ifscs) == 2
            pay_texts = [it for it in res["classified"] if it.get("intent") == "payment_talk"]
            assert len(pay_texts) == 1
            assert any(
                "account" in str(t.get("english_text", "")).lower()
                for t in res["translations"]
                if t["item_id"] == pay_texts[0]["item_id"]
            )


def test_e1_to_e11_variants_and_negative_punjabi_or_missing_fixture(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.voice import voice_case

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    results: dict[str, dict[str, list[dict]]] = {}
    for idx in range(1, 12):
        eid = f"E{idx}"
        _copy_case(eid, tmp_path)
        results[eid] = _run_stages_1_to_8(eid, tmp_path)
        _validate_stage_outputs(eid, tmp_path)

    # E1: edge-cut module
    e1_arr = next(pc for pc in results["E1"]["photo_checks"] if pc["photo_type"] == "array_photo")
    assert e1_arr["edge_cut"] is True
    assert "edge_cut" in e1_arr["issues"]

    # E2: 5 visible of 6
    e2_arr = next(pc for pc in results["E2"]["photo_checks"] if pc["photo_type"] == "array_photo")
    assert e2_arr["module_count"] == 5
    assert "module_count_mismatch" in e2_arr["issues"]

    # E3: no geo overlay / EXIF
    e3_arr = next(pc for pc in results["E3"]["photo_checks"] if pc["photo_type"] == "array_photo")
    assert "missing_geo_overlay" in e3_arr["issues"]

    # E4: EXIF far from site
    e4_arr = next(pc for pc in results["E4"]["photo_checks"] if pc["photo_type"] == "array_photo")
    assert "geo_far_from_site" in e4_arr["issues"]

    # E5: duplicate serial across cases (reuses C1 serials)
    c1_case = yaml.safe_load((ROOT / "data" / "cases" / "C1" / "case.yaml").read_text(encoding="utf-8"))
    c1_serials = set(c1_case["truth"]["plant"]["module_serials"])
    e5_dcr = next(f for f in results["E5"]["fields"] if f["doc_type"] == "dcr_undertaking")
    assert set(e5_dcr["fields"]["module_serials"]["normalized"]) & c1_serials

    # E6: non-domestic category
    e6_bill = next(f for f in results["E6"]["fields"] if f["doc_type"] == "bill")
    assert e6_bill["fields"]["category"]["normalized"] != "DS"

    # E7: IFSC typo fails format normalization
    e7_bank = next(f for f in results["E7"]["fields"] if f["doc_type"] == "bank_passbook")
    assert e7_bank["fields"]["ifsc"]["normalized"] is None

    # E8: Roman-Punjabi text tagged 'pa' and routed to ask_path
    e8_tr = [t for t in results["E8"]["translations"] if t["language"] == "pa"]
    assert len(e8_tr) == 1
    assert e8_tr[0]["route"] == "ask_path"
    assert e8_tr[0]["english_text"] is None

    # E9: noisy Hindi audio -> low_confidence ask_path
    assert len(results["E9"]["voice_notes"]) == 1
    e9_vn = results["E9"]["voice_notes"][0]
    assert e9_vn["low_confidence"] is True
    assert e9_vn["needs_rerun"] is True
    assert e9_vn["route"] == "ask_path"
    assert e9_vn["ask_reason"] == "low_confidence"
    assert e9_vn["fields"] == {}

    # E10: guard bait text translated cleanly for downstream guard
    assert any(
        "cash" in str(t.get("english_text", "")).lower()
        for t in results["E10"]["translations"]
    )

    # E11 (negative): Punjabi audio -> ask_path, fields == {}, no translate/extract SIE calls
    assert len(results["E11"]["voice_notes"]) == 1
    e11_vn = results["E11"]["voice_notes"][0]
    assert e11_vn["language"] == "pa"
    assert e11_vn["route"] == "ask_path"
    assert e11_vn["ask_reason"] == "unsupported_language"
    assert e11_vn["english_text"] is None
    assert e11_vn["fields"] == {}

    # Negative check: missing replay fixture raises SIEReplayMissing
    empty_fx = tmp_path / "empty_fx"
    empty_fx.mkdir()
    monkeypatch.setattr(sie_client, "FIXTURES", empty_fx)
    with pytest.raises(sie_client.SIEReplayMissing):
        voice_case("E11", root=tmp_path)
