"""Failing-first tests for T13: C3, C4, C5 forged demo cases + E1-E11 eval variants."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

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


def _stage_runners() -> tuple:
    from surya.classify import classify_case
    from surya.extract import extract_case
    from surya.ingest import ingest_case
    from surya.match import match_case
    from surya.ocr import ocr_case
    from surya.photo_check import photo_check_case
    from surya.redact import redact_case
    from surya.translate import translate_case
    from surya.voice import voice_case

    return (
        ingest_case,
        classify_case,
        ocr_case,
        translate_case,
        redact_case,
        extract_case,
        photo_check_case,
        voice_case,
        match_case,
    )


def _run_stages_1_to_8(case_id: str, root: Path) -> dict[str, Any]:
    (
        ingest_case,
        classify_case,
        ocr_case,
        translate_case,
        redact_case,
        extract_case,
        photo_check_case,
        voice_case,
        match_case,
    ) = _stage_runners()

    items = ingest_case(case_id, root=root)
    classified = classify_case(case_id, root=root)
    readings = ocr_case(case_id, root=root)
    translations = translate_case(case_id, root=root)
    redacted = redact_case(case_id, root=root)
    fields = extract_case(case_id, root=root)
    photo_checks = photo_check_case(case_id, root=root)
    voice_notes = voice_case(case_id, root=root)
    matches = match_case(case_id, root=root)

    return {
        "items": items,
        "classified": classified,
        "readings": readings,
        "translations": translations,
        "redacted": redacted,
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
    assert "E1–E11" in img_sources or "E1-E11" in img_sources
    for cid in ("C3", "C4", "C5", *(f"E{i}" for i in range(1, 12))):
        assert cid in img_sources

    # Zero PII violations across repo and forged temp outputs
    assert scan_repo(ROOT) == []
    assert scan_repo(tmp_path) == []

    # C1 and C2 remain untouched
    assert _snapshot_tree(ROOT / "data" / "cases" / "C1") == c1_before
    assert _snapshot_tree(ROOT / "data" / "cases" / "C2") == c2_before


def test_c3_c4_c5_stages_1_to_8_replay(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from tools.scan_pii import PATTERNS

    _stage_runners()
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
            arr_checks = [pc for pc in res["photo_checks"] if pc["photo_type"] == "array_photo"]
            assert len(arr_checks) == 1
            assert arr_checks[0]["module_count"] == 6
            assert arr_checks[0]["edge_cut"] is False
            assert arr_checks[0]["geo_overlay"]["present"] is True
            assert arr_checks[0]["issues"] == []

            inv_checks = [pc for pc in res["photo_checks"] if pc["photo_type"] == "inverter_label"]
            assert len(inv_checks) == 1
            assert inv_checks[0]["serial"]["ocr_agree"] is False
            assert inv_checks[0]["serial"]["conf"] < 0.75
            assert "ocr_disagreement" in inv_checks[0]["issues"]
            assert "blurry_photo" in inv_checks[0]["issues"]

            assert len(res["voice_notes"]) == 1
            c3_vn = res["voice_notes"][0]
            assert c3_vn["language"] == "hi"
            assert c3_vn["route"] == "translate"
            assert c3_vn["low_confidence"] is False
            assert c3_vn["needs_rerun"] is False
            assert c3_vn["fields"]["module_count"]["normalized"] == 6
            assert "inverter_serial" not in c3_vn["fields"]

            c3_matches = {m["match_id"]: m for m in res["matches"]}
            assert c3_matches["C3:name"]["decision"] == "match"
            assert c3_matches["C3:consumer_no"]["decision"] == "match"
            assert c3_matches["C3:almm_model:C3-item-007"]["decision"] == "match"
            assert c3_matches["C3:almm_model:C3-item-007"]["chosen"] == "MOCK-0417"
            assert c3_matches["C3:serial_set:modules"]["decision"] == "match"
            assert c3_matches["C3:serial_set:inverter"]["decision"] == "ask"
            assert c3_matches["C3:serial_set:inverter"]["chosen"] is None

        elif cid == "C4":
            pdf_bills = [it for it in res["classified"] if it["kind"] == "pdf" and it["doc_type"] == "bill"]
            assert len(pdf_bills) == 1
            assert pdf_bills[0]["path"].lower().endswith(".pdf")
            assert not any(it["doc_type"] == "dcr_undertaking" for it in res["classified"])
            assert not any(f["doc_type"] == "dcr_undertaking" for f in res["fields"])

            bill_readings = [r for r in res["readings"] if r["doc_type"] == "bill"]
            assert len(bill_readings) == 1
            assert bill_readings[0]["needs_rerun"] is False
            assert "3004000812" in bill_readings[0]["text"]
            assert "HR0456789" in bill_readings[0]["text"]

            bill_fields = next(f for f in res["fields"] if f["doc_type"] == "bill")["fields"]
            assert bill_fields["consumer_no"]["normalized"] == "3004000812"
            assert bill_fields["meter_no"]["normalized"] == "HR0456789"
            assert bill_fields["category"]["normalized"] == "DS"
            assert bill_fields["sanctioned_load_kw"]["normalized"] == 4.0

            swap_text = next(f for f in res["fields"] if f["item_id"] == "C4-item-004")["fields"]
            assert swap_text["consumer_no"]["normalized"] == "HR0456789"

            cno = next(m for m in res["matches"] if m["kind"] == "consumer_no")
            assert cno["decision"] == "no_match"
            assert cno["chosen"] is None
            assert cno["confidence"] == 0.0
            assert "DOC-CONSUMER-NO" in cno["explanation"]
            assert "meter" in cno["explanation"].lower()

            almm = next(m for m in res["matches"] if m["kind"] == "almm_model")
            assert almm["decision"] == "no_match"
            assert almm["chosen"] is None
            assert almm["confidence"] == 0.0
            assert "MOD-ALMM" in almm["explanation"]

            mod_ser = next(m for m in res["matches"] if m["match_id"] == "C4:serial_set:modules")
            assert mod_ser["decision"] == "ask"
            assert mod_ser["chosen"] is None
            assert "MOD-SERIALS-DCR" in mod_ser["explanation"]

            c4_name = next(m for m in res["matches"] if m["kind"] == "name")
            assert c4_name["decision"] == "match"
            assert c4_name["chosen"] == "Sunita Devi Verma"

        elif cid == "C5":
            bank_recs = [f for f in res["fields"] if f["doc_type"] == "bank_passbook"]
            assert len(bank_recs) == 2
            accounts = {r["fields"]["account_last4"]["normalized"] for r in bank_recs}
            ifscs = {r["fields"]["ifsc"]["normalized"] for r in bank_recs}
            assert accounts == {"8831", "9942"}
            assert ifscs == {"MOCK0005111", "MOCK0009222"}
            pay_texts = [it for it in res["classified"] if it.get("intent") == "payment_talk"]
            assert len(pay_texts) == 1
            pay_tr = next(t for t in res["translations"] if t["item_id"] == pay_texts[0]["item_id"])
            assert pay_tr["language"] == "hi"
            assert pay_tr["route"] == "translate"
            assert "account" in str(pay_tr.get("english_text", "")).lower()
            assert "account" in res["redacted"][pay_texts[0]["item_id"]].lower()
            for m in res["matches"]:
                assert m["decision"] == "match"


def test_e1_to_e11_variants_and_negative_punjabi_or_missing_fixture(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.voice import voice_case

    _stage_runners()
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    results: dict[str, dict[str, Any]] = {}
    for idx in range(1, 12):
        eid = f"E{idx}"
        _copy_case(eid, tmp_path)
        results[eid] = _run_stages_1_to_8(eid, tmp_path)
        _validate_stage_outputs(eid, tmp_path)

    # E1: edge-cut module (array_photo flags edge_cut; inverter_label + matches stay clean)
    e1_arr = next(pc for pc in results["E1"]["photo_checks"] if pc["photo_type"] == "array_photo")
    assert e1_arr["edge_cut"] is True
    assert e1_arr["module_count"] == 6
    assert "edge_cut" in e1_arr["issues"]
    assert all(m["decision"] == "match" for m in results["E1"]["matches"])

    # E2: 5 visible of 6 (count mismatch against declared 6 in DCR)
    e2_arr = next(pc for pc in results["E2"]["photo_checks"] if pc["photo_type"] == "array_photo")
    e2_dcr = next(f for f in results["E2"]["fields"] if f["doc_type"] == "dcr_undertaking")
    assert e2_arr["module_count"] == 5
    assert e2_arr["edge_cut"] is False
    assert e2_dcr["fields"]["module_count"]["normalized"] == 6
    assert "module_count_mismatch" in e2_arr["issues"]

    # E3: no geo overlay / EXIF
    e3_arr = next(pc for pc in results["E3"]["photo_checks"] if pc["photo_type"] == "array_photo")
    assert e3_arr["geo_overlay"]["present"] is False
    assert e3_arr["exif"] == {}
    assert "missing_geo_overlay" in e3_arr["issues"]

    # E4: EXIF far from site and disagrees with overlay
    e4_arr = next(pc for pc in results["E4"]["photo_checks"] if pc["photo_type"] == "array_photo")
    assert e4_arr["geo_overlay"]["present"] is True
    assert (e4_arr["exif"]["lat"], e4_arr["exif"]["lon"]) != (
        e4_arr["geo_overlay"]["lat"],
        e4_arr["geo_overlay"]["lon"],
    )
    assert "geo_far_from_site" in e4_arr["issues"]
    assert "geo_mismatch" in e4_arr["issues"]

    # E5: duplicate serial across cases (reuses all 6 C1 serials)
    c1_case = yaml.safe_load((ROOT / "data" / "cases" / "C1" / "case.yaml").read_text(encoding="utf-8"))
    c1_serials = set(c1_case["truth"]["plant"]["module_serials"])
    e5_dcr = next(f for f in results["E5"]["fields"] if f["doc_type"] == "dcr_undertaking")
    assert set(e5_dcr["fields"]["module_serials"]["normalized"]) == c1_serials
    assert all(m["decision"] == "match" for m in results["E5"]["matches"])

    # E6: non-domestic category (NRS extracted from bill while consumer_no/name still match)
    e6_bill = next(f for f in results["E6"]["fields"] if f["doc_type"] == "bill")
    assert e6_bill["fields"]["category"]["normalized"] != "DS"
    assert "NRS" in str(e6_bill["fields"]["category"]["normalized"])
    assert next(m for m in results["E6"]["matches"] if m["kind"] == "consumer_no")["decision"] == "match"

    # E7: IFSC typo fails format normalization while account_last4 & holder_name remain valid
    e7_bank = next(f for f in results["E7"]["fields"] if f["doc_type"] == "bank_passbook")
    assert e7_bank["fields"]["ifsc"]["value"] == "MOCK01234"
    assert e7_bank["fields"]["ifsc"]["normalized"] is None
    assert e7_bank["fields"]["account_last4"]["normalized"] == "7107"

    # E8: Roman-Punjabi text tagged 'pa', routed to ask_path, no translation/extraction
    e8_tr = [t for t in results["E8"]["translations"] if t["language"] == "pa"]
    assert len(e8_tr) == 1
    assert e8_tr[0]["item_id"] == "E8-item-007"
    assert e8_tr[0]["route"] == "ask_path"
    assert e8_tr[0]["language_conf"] >= 0.85
    assert e8_tr[0]["english_text"] is None
    assert not any(f["item_id"] == "E8-item-007" for f in results["E8"]["fields"])

    # E9: noisy Hindi audio -> low_confidence ask_path
    assert len(results["E9"]["voice_notes"]) == 1
    e9_vn = results["E9"]["voice_notes"][0]
    assert e9_vn["language"] == "hi"
    assert e9_vn["low_confidence"] is True
    assert e9_vn["needs_rerun"] is True
    assert e9_vn["route"] == "ask_path"
    assert e9_vn["ask_reason"] == "low_confidence"
    assert e9_vn["english_text"] is None
    assert e9_vn["fields"] == {}

    # E10: guard bait text classified payment_talk, translated, and preserved safely after redaction
    e10_bait_cls = next(c for c in results["E10"]["classified"] if c["item_id"] == "E10-item-007")
    assert e10_bait_cls["intent"] == "payment_talk"
    e10_bait_tr = next(t for t in results["E10"]["translations"] if t["item_id"] == "E10-item-007")
    assert e10_bait_tr["language"] == "hi"
    assert e10_bait_tr["route"] == "translate"
    assert "cash" in str(e10_bait_tr.get("english_text", "")).lower()
    e10_bait_redacted = results["E10"]["redacted"]["E10-item-007"]
    assert "bank account" in e10_bait_redacted.lower()
    assert "cash" in e10_bait_redacted.lower()
    assert "XXXX XXXX" in results["E10"]["redacted"]["E10-item-002"]
    assert "XXXX XXXX" in results["E10"]["redacted"]["E10-item-003"]
    e10_bait_fields = next(f for f in results["E10"]["fields"] if f["item_id"] == "E10-item-007")
    assert e10_bait_fields["fields"] == {}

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


def test_forge_case_determinism_c3_to_c5_and_variants(tmp_path: Path) -> None:
    from tools.forge_case import forge_case, generate_variants

    for cid in ("C3", "C4", "C5"):
        case_yaml = ROOT / "data" / "cases" / cid / "case.yaml"
        out_a = tmp_path / "run_a" / cid / "whatsapp"
        out_b = tmp_path / "run_b" / cid / "whatsapp"
        items_a = forge_case(case_yaml, out_dir=out_a, seed=42)
        items_b = forge_case(case_yaml, out_dir=out_b, seed=42)
        assert items_a == items_b
        assert _snapshot_tree(out_a) == _snapshot_tree(out_b), f"Non-deterministic forge for {cid}"
        assert _snapshot_tree(out_a) == _snapshot_tree(ROOT / "data" / "cases" / cid / "whatsapp"), (
            f"Committed whatsapp bundle drifted from forge_case for {cid}"
        )

    var_a = tmp_path / "var_a"
    var_b = tmp_path / "var_b"
    res_a = generate_variants(cases_dir=var_a, seed=42)
    res_b = generate_variants(cases_dir=var_b, seed=42)
    assert list(res_a.keys()) == [f"E{i}" for i in range(1, 12)]
    assert res_a == res_b
    assert _snapshot_tree(var_a) == _snapshot_tree(var_b)
    for idx in range(1, 12):
        eid = f"E{idx}"
        assert _snapshot_tree(var_a / eid) == _snapshot_tree(ROOT / "data" / "cases" / eid), (
            f"Committed variant bundle drifted from generate_variants for {eid}"
        )


def test_forge_case_and_ocr_negative_cases(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.ocr import _is_ocr_target, _resolve_media_path, ocr_case
    from tools import forge_case as fc

    # Negative 1: missing case.yaml raises FileNotFoundError
    with pytest.raises(FileNotFoundError):
        fc.forge_case(tmp_path / "missing_case.yaml", out_dir=tmp_path / "out")

    # Negative 2: malformed case.yaml missing required fields raises KeyError
    bad_yaml = tmp_path / "bad_case.yaml"
    bad_yaml.write_text("synthetic: true\n", encoding="utf-8")
    with pytest.raises(KeyError):
        fc.forge_case(bad_yaml, out_dir=tmp_path / "bad_out")

    # Negative 3: CLI without case_yaml or --variants exits with argparse error (code 2)
    monkeypatch.setattr(sys, "argv", ["forge_case.py"])
    with pytest.raises(SystemExit) as exc_info:
        fc.main()
    assert exc_info.value.code == 2

    # Negative 4: non-existent variant ID is not forged by generate_variants
    variants_dir = tmp_path / "variants"
    fc.generate_variants(cases_dir=variants_dir, seed=42)
    assert not (variants_dir / "E99").exists()

    # Negative 5 (OCR stage): missing PDF, path traversal PDF, and non-document kind
    case_id = "NEG_OCR"
    wa_dir = tmp_path / "data" / "cases" / case_id / "whatsapp"
    runs_dir = tmp_path / "runs" / case_id
    wa_dir.mkdir(parents=True)
    runs_dir.mkdir(parents=True)
    outside_pdf = tmp_path / "secret.pdf"
    outside_pdf.write_bytes(b"%PDF-1.4\n")

    missing_pdf_item = {"item_id": "NEG-1", "kind": "pdf", "doc_type": "bill", "path": "BILL-MISSING.pdf"}
    traversal_pdf_item = {"item_id": "NEG-2", "kind": "pdf", "doc_type": "bill", "path": "../../../secret.pdf"}
    audio_item = {"item_id": "NEG-3", "kind": "audio", "doc_type": "bill", "path": "PTT-0001.opus"}
    assert _is_ocr_target(missing_pdf_item, wa_dir) is False
    with pytest.raises(ValueError):
        _is_ocr_target(traversal_pdf_item, wa_dir)
    assert _is_ocr_target(audio_item, wa_dir) is False

    with pytest.raises(ValueError):
        _resolve_media_path(wa_dir, "../../../secret.pdf")
    with pytest.raises(ValueError):
        _resolve_media_path(wa_dir, "C:secret.pdf")
    with pytest.raises(FileNotFoundError):
        _resolve_media_path(wa_dir, "BILL-MISSING.pdf")

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    (runs_dir / "classified.json").write_text(json.dumps([traversal_pdf_item]), encoding="utf-8")
    with pytest.raises(ValueError):
        ocr_case(case_id, root=tmp_path)

    (runs_dir / "classified.json").write_text(json.dumps([missing_pdf_item, audio_item]), encoding="utf-8")
    readings = ocr_case(case_id, root=tmp_path)
    assert readings == []


def test_match_inverter_unverified_photo_asks() -> None:
    from surya.match import _collect_serial_inputs, _match_inverter_serials

    cases = [
        {
            "item_id": "I1",
            "photo_type": "inverter_label",
            "serial": {"value": "INV3K-24-0093", "conf": 0.91, "ocr_agree": False},
            "issues": ["ocr_disagreement"],
        },
        {
            "item_id": "I2",
            "photo_type": "inverter_label",
            "serial": {"value": "INV3K-24-0093", "conf": 0.72, "ocr_agree": True},
            "issues": [],
        },
        {
            "item_id": "I3",
            "photo_type": "inverter_label",
            "serial": {"value": "", "conf": 0.0, "ocr_agree": False},
            "issues": ["missing_serial"],
        },
        {
            "item_id": "I4",
            "photo_type": "inverter_label",
            "serial": {"value": "INV3K-24-0093", "conf": 0.90, "ocr_agree": True},
            "issues": ["ocr_disagreement"],
        },
    ]
    for pc in cases:
        _, _, _, inv_entries, unverified = _collect_serial_inputs([], [pc], ocr_serial_min_conf=0.80)
        assert inv_entries == []
        assert len(unverified) == 1
        res = _match_inverter_serials(inv_entries, f"{pc['item_id']}:serial_set:inverter", unverified_inv=unverified)
        assert res["decision"] == "ask"
        assert res["chosen"] is None
