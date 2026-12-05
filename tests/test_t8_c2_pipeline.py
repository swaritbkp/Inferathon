"""Failing-first tests for T8: C2 messy names & module text pipeline."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_forge_c2_renders_per_doc_name_variants_and_crew_text(tmp_path: Path) -> None:
    from tools.forge_case import forge_case
    from tools.scan_pii import scan_repo

    case_yaml = ROOT / "data" / "cases" / "C2" / "case.yaml"
    assert case_yaml.exists(), "data/cases/C2/case.yaml must exist"

    out_dir = tmp_path / "C2" / "whatsapp"
    items = forge_case(case_yaml, out_dir=out_dir)
    assert len(items) == 8

    chat_txt = (out_dir / "_chat.txt").read_text(encoding="utf-8")
    assert "pentaray 540 mono half cut" in chat_txt
    assert "bill aur passbook bhej diya hai ji" in chat_txt
    assert (out_dir / "contacts.yaml").exists()

    schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for item in items:
        assert not list(validator.iter_errors(item))

    assert scan_repo(tmp_path) == []


def test_doc_pipeline_green_on_c1_and_c2(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.classify import classify_case
    from surya.extract import extract_case
    from surya.ingest import ingest_case
    from surya.ocr import ocr_case
    from surya.redact import redact_case
    from surya.translate import translate_case
    from tools.scan_pii import PATTERNS

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    item_schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    fields_schema = json.loads((ROOT / "schemas" / "document_fields.schema.json").read_text(encoding="utf-8"))
    item_val = Draft202012Validator(item_schema)
    fields_val = Draft202012Validator(fields_schema)

    for cid in ("C1", "C2"):
        src_wa = ROOT / "data" / "cases" / cid / "whatsapp"
        dst_wa = tmp_path / "data" / "cases" / cid / "whatsapp"
        dst_wa.mkdir(parents=True)
        for f in src_wa.iterdir():
            if f.is_file():
                (dst_wa / f.name).write_bytes(f.read_bytes())

        items = ingest_case(cid, root=tmp_path)
        classified = classify_case(cid, root=tmp_path)
        ocr_case(cid, root=tmp_path)
        translate_case(cid, root=tmp_path)
        redact_case(cid, root=tmp_path)
        fields = extract_case(cid, root=tmp_path)

        for rec in items + classified:
            assert not list(item_val.iter_errors(rec))
        for frec in fields:
            assert not list(fields_val.iter_errors(frec))

        for artefact in ("redaction_log.json", "fields.json"):
            raw = (tmp_path / "runs" / cid / artefact).read_text(encoding="utf-8")
            for rule, pattern in PATTERNS:
                assert not pattern.search(raw), f"{cid}/{artefact} leaked {rule}"

    c2_fields = json.loads((tmp_path / "runs" / "C2" / "fields.json").read_text(encoding="utf-8"))
    by_item = {rec["item_id"]: rec for rec in c2_fields}

    # Bill -> HARPRIT KAUR, Aadhaar -> Harpreet Kaur Sandhu, Passbook -> H. K. Sandhu
    assert by_item["C2-item-001"]["fields"]["name"]["normalized"] == "HARPRIT KAUR"
    assert by_item["C2-item-002"]["fields"]["name"]["normalized"] == "Harpreet Kaur Sandhu"
    assert by_item["C2-item-003"]["fields"]["holder_name"]["normalized"] == "H. K. Sandhu"
    # Crew text -> pentaray 540 mono half cut
    assert "pentaray 540 mono half cut" in by_item["C2-item-005"]["fields"]["module_model"]["normalized"].lower()


def test_c2_negative_invalid_ifsc_and_missing_fixture(tmp_path: Path, monkeypatch) -> None:
    import pytest

    from surya import sie_client
    from surya.classify import classify_case
    from surya.extract import DOC_SCHEMAS, extract_case

    runs_dir = tmp_path / "runs" / "C2NEG"
    runs_dir.mkdir(parents=True)
    bank_text = "Passbook\nAccount Holder: H. K. Sandhu\nIFSC Code: INVALID"
    classified = [
        {
            "item_id": "C2NEG-item-001",
            "case_id": "C2NEG",
            "role": "customer",
            "sent_at": "2026-11-22T10:08:00+05:30",
            "kind": "image",
            "doc_type": "bank_passbook",
        }
    ]
    translations = [
        {
            "item_id": "C2NEG-item-001",
            "original_text": bank_text,
            "english_text": bank_text,
            "language": "en",
            "language_conf": 0.95,
            "route": "passthrough",
        }
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")
    (runs_dir / "translations.json").write_text(json.dumps(translations), encoding="utf-8")

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    model = sie_client.model_id("extractor")
    k = sie_client._key("extract", model, {"text": bank_text, "labels": None, "schema": DOC_SCHEMAS["bank_passbook"]})
    (fx_dir / f"{k}.json").write_text(
        json.dumps(
            {
                "method": "extract",
                "model": model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": {"fields": {"holder_name": {"value": "H. K. Sandhu", "confidence": 0.9}, "ifsc": {"value": "INVALID", "confidence": 0.8}}},
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    recs = extract_case("C2NEG", root=tmp_path)
    assert recs[0]["fields"]["ifsc"]["normalized"] is None
    assert "consumer_no" not in recs[0]["fields"]

    # Missing fixture in replay mode raises SIEReplayMissing cleanly
    wa = tmp_path / "data" / "cases" / "C2MISS" / "whatsapp"
    wa.mkdir(parents=True)
    (wa / "IMG-1.jpg").write_bytes(b"unrecorded-image")
    miss_runs = tmp_path / "runs" / "C2MISS"
    miss_runs.mkdir(parents=True)
    (miss_runs / "items.json").write_text(
        json.dumps([{"item_id": "C2MISS-item-001", "case_id": "C2MISS", "role": "customer", "sent_at": "2026-11-22T10:00:00+05:30", "kind": "image", "path": "IMG-1.jpg"}]),
        encoding="utf-8",
    )
    with pytest.raises(sie_client.SIEReplayMissing):
        classify_case("C2MISS", root=tmp_path)


def test_forge_apply_overrides_deep_merge_no_mutation_and_c1_byte_identical(tmp_path: Path) -> None:
    import copy

    import pytest
    import yaml

    from tools.forge_case import _apply_overrides, forge_case

    base_truth = {
        "applicant": {"name": "Orig Name", "ifsc": "MOCK0001111"},
        "plant": {"module_count": 6, "inverter_serial": "INV-ORIG"},
        "site": {"district": "Ambala", "lat": 30.37, "lon": 76.77},
    }
    snapshot = copy.deepcopy(base_truth)

    merged_nested = _apply_overrides(
        base_truth,
        {
            "applicant": {"name": "Nested Name"},
            "plant": {"module_count": 8},
            "site": {"district": "Ludhiana"},
        },
    )
    assert base_truth == snapshot
    assert merged_nested["applicant"]["name"] == "Nested Name"
    assert merged_nested["applicant"]["ifsc"] == "MOCK0001111"
    assert merged_nested["plant"]["module_count"] == 8
    assert merged_nested["plant"]["inverter_serial"] == "INV-ORIG"
    assert merged_nested["site"]["district"] == "Ludhiana"

    merged_flat = _apply_overrides(base_truth, {"name": "Flat Name", "inverter_serial": "INV-ALT"})
    assert base_truth == snapshot
    assert merged_flat["applicant"]["name"] == "Flat Name"
    assert merged_flat["plant"]["inverter_serial"] == "INV-ALT"

    # Invalid/non-dict or None overrides do not mutate or crash
    assert _apply_overrides(base_truth, None) == snapshot
    assert _apply_overrides(base_truth, "bad-override") == snapshot  # type: ignore[arg-type]
    assert base_truth == snapshot

    # Regenerating C1 must be byte-identical to committed data/cases/C1/whatsapp/
    c1_regen = tmp_path / "C1_regen"
    forge_case(ROOT / "data" / "cases" / "C1" / "case.yaml", out_dir=c1_regen)
    c1_committed = ROOT / "data" / "cases" / "C1" / "whatsapp"
    committed_files = sorted(p.name for p in c1_committed.iterdir() if p.is_file())
    regen_files = sorted(p.name for p in c1_regen.iterdir() if p.is_file())
    assert regen_files == committed_files
    for fname in committed_files:
        assert (c1_regen / fname).read_bytes() == (c1_committed / fname).read_bytes(), f"Mismatch in {fname}"

    # Missing case.yaml and invalid case.yaml error paths
    with pytest.raises(FileNotFoundError):
        forge_case(tmp_path / "does_not_exist.yaml", out_dir=tmp_path / "out_miss")

    bad_yaml = tmp_path / "bad_case.yaml"
    bad_yaml.write_text("case_id: C_NO_TRUTH\n", encoding="utf-8")
    with pytest.raises(KeyError):
        forge_case(bad_yaml, out_dir=tmp_path / "out_bad")

    # Non-dict override in case.yaml item is tolerated cleanly
    non_dict_ovr_yaml = tmp_path / "nondict_ovr.yaml"
    non_dict_ovr_yaml.write_text(
        yaml.safe_dump(
            {
                "case_id": "CNDO",
                "contacts": {"Cust": "customer"},
                "truth": {
                    **base_truth,
                    "applicant": {
                        "name": "Test User",
                        "consumer_no": "3001000001",
                        "meter_no": "M1",
                        "category": "DS",
                        "sanctioned_load_kw": 3,
                        "aadhaar_last4": "0417",
                        "ifsc": "MOCK0001234",
                        "account_last4": "1111",
                    },
                    "plant": {
                        "capacity_kw": 3.0,
                        "module_count": 6,
                        "module_make_model": "MOCK",
                        "almm_ref": "MOCK-0417",
                        "inverter_serial": "INV-1",
                    },
                },
                "items": [{"from": "Cust", "at": "2026-11-20 09:00", "make": "bill", "overrides": "bad"}],
            }
        ),
        encoding="utf-8",
    )
    forged = forge_case(non_dict_ovr_yaml, out_dir=tmp_path / "out_nondict")
    assert len(forged) == 1


def test_c2_hindi_translation_and_missing_extract_fixture_negative(tmp_path: Path, monkeypatch) -> None:
    import pytest

    from surya import sie_client
    from surya.classify import classify_case
    from surya.extract import extract_case
    from surya.ingest import ingest_case
    from surya.ocr import ocr_case
    from surya.translate import translate_case

    src_wa = ROOT / "data" / "cases" / "C2" / "whatsapp"
    dst_wa = tmp_path / "data" / "cases" / "C2" / "whatsapp"
    dst_wa.mkdir(parents=True)
    for f in src_wa.iterdir():
        if f.is_file():
            (dst_wa / f.name).write_bytes(f.read_bytes())

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    ingest_case("C2", root=tmp_path)
    classify_case("C2", root=tmp_path)
    ocr_case("C2", root=tmp_path)
    translations = translate_case("C2", root=tmp_path)

    by_id = {t["item_id"]: t for t in translations}
    assert by_id["C2-item-004"]["language"] == "hi"
    assert by_id["C2-item-004"]["route"] == "translate"
    assert by_id["C2-item-004"]["english_text"]
    assert by_id["C2-item-005"]["language"] == "en"
    assert by_id["C2-item-005"]["route"] == "passthrough"

    # Missing extract fixture in replay mode raises SIEReplayMissing
    empty_fx = tmp_path / "empty_fx"
    empty_fx.mkdir()
    monkeypatch.setattr(sie_client, "FIXTURES", empty_fx)
    with pytest.raises(sie_client.SIEReplayMissing):
        extract_case("C2", root=tmp_path)
