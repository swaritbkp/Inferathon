"""Failing-first tests for T12: messy document & reference matching."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _det_vec(text: str, dim: int = 16) -> list[float]:
    """Deterministic unit vector for isolated unit-test fixtures."""
    import hashlib

    tokens = [t for t in text.lower().replace("-", " ").replace(".", " ").split() if t]
    vec = [0.0] * dim
    for tok in tokens:
        h = hashlib.sha256(tok.encode("utf-8")).digest()
        for i in range(dim):
            vec[i] += (h[i] / 255.0) * 2.0 - 1.0
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [round(x / norm, 6) for x in vec]


def _write_fx(fx_dir: Path, method: str, model: str, payload: dict, resp: object) -> None:
    from surya import sie_client

    k = sie_client._key(method, model, payload)
    (fx_dir / f"{k}.json").write_text(
        json.dumps(
            {
                "method": method,
                "model": model,
                "replay_source": "synthetic_offline_fixture_D008",
                "response": resp,
            }
        ),
        encoding="utf-8",
    )


# Pipeline artefacts come from a temp root built by conftest.all_cases_root, never the repo's gitignored runs/.
RUNS_SRC: dict[str, Path] = {"root": ROOT}


@pytest.fixture(autouse=True)
def _runs_source(all_cases_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(RUNS_SRC, "root", all_cases_root)


def _copy_runs_subset(case_id: str, tmp_path: Path) -> None:
    src_runs = RUNS_SRC["root"] / "runs" / case_id
    dst_runs = tmp_path / "runs" / case_id
    dst_runs.mkdir(parents=True, exist_ok=True)
    for fname in ("fields.json", "photo_checks.json", "readings.json"):
        src = src_runs / fname
        if src.is_file():
            (dst_runs / fname).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def _prov(item_id: str) -> dict:
    return {"item_id": item_id, "model": "gliner2", "confidence": 0.95}


def test_match_c1_and_c2_messy_names_and_almm(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.match import match_case
    from tools.scan_pii import PATTERNS

    _copy_runs_subset("C1", tmp_path)
    _copy_runs_subset("C2", tmp_path)

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    schema = json.loads((ROOT / "schemas" / "match.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)

    # C1 via CLI
    runner = CliRunner()
    res1 = runner.invoke(cli.app, ["match", "C1"])
    assert res1.exit_code == 0, res1.output
    c1_out = tmp_path / "runs" / "C1" / "matches.json"
    assert c1_out.is_file()
    c1_matches = json.loads(c1_out.read_text(encoding="utf-8"))
    for rec in c1_matches:
        assert not list(validator.iter_errors(rec)), f"C1 schema error: {rec}"

    c1_by_kind = {m["kind"]: m for m in c1_matches}
    assert c1_by_kind["name"]["decision"] == "match"
    assert c1_by_kind["consumer_no"]["decision"] == "match"
    assert c1_by_kind["consumer_no"]["chosen"] == "3001000123"
    assert c1_by_kind["almm_model"]["decision"] == "match"
    assert c1_by_kind["almm_model"]["chosen"] == "MOCK-0417"

    # C2 via match_case + CLI
    c2_matches = match_case("C2", root=tmp_path)
    for rec in c2_matches:
        assert not list(validator.iter_errors(rec)), f"C2 schema error: {rec}"

    c2_names = [m for m in c2_matches if m["kind"] == "name"]
    assert len(c2_names) == 1
    assert c2_names[0]["decision"] == "match"
    assert c2_names[0]["confidence"] >= 0.90

    c2_almm = [m for m in c2_matches if m["kind"] == "almm_model"]
    assert len(c2_almm) >= 1
    crew_almm = [m for m in c2_almm if "pentaray 540 mono half cut" in m["query"].lower()]
    assert crew_almm, f"Expected crew ALMM query in {c2_almm}"
    assert crew_almm[0]["decision"] == "match"
    assert crew_almm[0]["chosen"] == "MOCK-0417"
    assert all(m["decision"] == "match" and m["chosen"] == "MOCK-0417" for m in c2_almm)

    res2 = runner.invoke(cli.app, ["match", "C2"])
    assert res2.exit_code == 0, res2.output

    for cid in ("C1", "C2"):
        raw = (tmp_path / "runs" / cid / "matches.json").read_text(encoding="utf-8")
        for rule, pattern in PATTERNS:
            assert not pattern.search(raw), f"{cid}/matches.json leaked {rule}"
        sie_log = (tmp_path / "runs" / cid / "sie_calls.jsonl").read_text(encoding="utf-8")
        assert '"stage": "match"' in sie_log


def test_match_consumer_vs_meter_number_negative(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.match import match_case

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    emb_model = sie_client.model_id("embedder")
    _write_fx(fx_dir, "encode", emb_model, {"text": "Gurpreet Singh Gill"}, {"dense": _det_vec("Gurpreet Singh Gill")})

    runs_dir = tmp_path / "runs" / "CSWAP"
    runs_dir.mkdir(parents=True)
    fields = [
        {
            "item_id": "CSWAP-item-001",
            "doc_type": "bill",
            "fields": {
                "name": {"value": "Gurpreet Singh Gill", "normalized": "Gurpreet Singh Gill", "provenance": _prov("CSWAP-item-001")},
                "consumer_no": {"value": "3001000123", "normalized": "3001000123", "provenance": _prov("CSWAP-item-001")},
                "meter_no": {"value": "HR0099887", "normalized": "HR0099887", "provenance": _prov("CSWAP-item-001")},
            },
        },
        {
            "item_id": "CSWAP-item-002",
            "doc_type": "aadhaar",
            "fields": {
                "name": {"value": "Gurpreet Singh Gill", "normalized": "Gurpreet Singh Gill", "provenance": _prov("CSWAP-item-002")},
            },
        },
        {
            "item_id": "CSWAP-item-003",
            "doc_type": "dcr_undertaking",
            "fields": {
                "name": {"value": "Gurpreet Singh Gill", "normalized": "Gurpreet Singh Gill", "provenance": _prov("CSWAP-item-003")},
                # Meter number mistakenly entered in consumer_no field!
                "consumer_no": {"value": "HR0099887", "normalized": "HR0099887", "provenance": _prov("CSWAP-item-003")},
            },
        },
    ]
    (runs_dir / "fields.json").write_text(json.dumps(fields), encoding="utf-8")

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    matches = match_case("CSWAP", root=tmp_path)
    cno = next(m for m in matches if m["kind"] == "consumer_no")
    assert cno["decision"] == "no_match"
    assert cno["chosen"] is None
    assert "DOC-CONSUMER-NO" in cno["explanation"]
    assert "meter" in cno["explanation"].lower()


def test_match_serial_edit_distance_one_asks(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.match import match_case

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    emb_model = sie_client.model_id("embedder")
    _write_fx(fx_dir, "encode", emb_model, {"text": "Gurpreet Singh Gill"}, {"dense": _det_vec("Gurpreet Singh Gill")})

    runs_dir = tmp_path / "runs" / "CSER"
    runs_dir.mkdir(parents=True)
    fields = [
        {
            "item_id": "CSER-item-001",
            "doc_type": "bill",
            "fields": {
                "name": {"value": "Gurpreet Singh Gill", "normalized": "Gurpreet Singh Gill", "provenance": _prov("CSER-item-001")},
                "consumer_no": {"value": "3001000123", "normalized": "3001000123", "provenance": _prov("CSER-item-001")},
                "meter_no": {"value": "HR0099887", "normalized": "HR0099887", "provenance": _prov("CSER-item-001")},
            },
        },
        {
            "item_id": "CSER-item-002",
            "doc_type": "dcr_undertaking",
            "fields": {
                "module_count": {"value": "1", "normalized": 1, "provenance": _prov("CSER-item-002")},
                "module_serials": {
                    "value": ["PR540-26-000101"],
                    "normalized": ["PR540-26-000101"],
                    "provenance": _prov("CSER-item-002"),
                },
            },
        },
        {
            "item_id": "CSER-item-003",
            "doc_type": "text",
            "fields": {
                "module_serials": {
                    "value": ["PR540-26-00010I"],
                    "normalized": ["PR540-26-00010I"],
                    "provenance": _prov("CSER-item-003"),
                },
                "inverter_serial": {
                    "value": "INV3K-24-009I",
                    "normalized": "INV3K-24-009I",
                    "provenance": _prov("CSER-item-003"),
                },
            },
        },
    ]
    photo_checks = [
        {
            "item_id": "CSER-item-004",
            "photo_type": "inverter_label",
            "serial": {"value": "INV3K-24-0091", "conf": 0.94, "ocr_agree": True},
            "issues": [],
        }
    ]
    (runs_dir / "fields.json").write_text(json.dumps(fields), encoding="utf-8")
    (runs_dir / "photo_checks.json").write_text(json.dumps(photo_checks), encoding="utf-8")

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    matches = match_case("CSER", root=tmp_path)
    serial_matches = [m for m in matches if m["kind"] == "serial_set"]
    assert len(serial_matches) >= 2
    for sm in serial_matches:
        assert sm["decision"] == "ask"
        assert sm["chosen"] is None
        assert "edit distance" in sm["explanation"].lower() or "ocr" in sm["explanation"].lower()


def test_match_almm_wattage_mismatch_no_match(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.match import match_almm_model

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    emb_model = sie_client.model_id("embedder")
    rerank_model = sie_client.model_id("reranker")

    query = "PENTARAY PR-M550-HC"
    cand_doc = "PENTARAY PR-M540-HC 540W MONO-PERC"
    _write_fx(fx_dir, "encode", emb_model, {"text": query}, {"dense": _det_vec(query)})
    _write_fx(fx_dir, "encode", emb_model, {"text": cand_doc}, {"dense": _det_vec(cand_doc)})
    _write_fx(fx_dir, "score", rerank_model, {"query": query, "items": [cand_doc]}, {"scores": [0.97]})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    sie = sie_client.SIE(case_id="CWATT", stage="match")
    rows = [
        {
            "ref_id": "MOCK-0417",
            "maker": "PENTARAY",
            "model_code": "PR-M540-HC",
            "wp": "540",
            "cell_type": "MONO-PERC",
        }
    ]
    res = match_almm_model(
        query=query,
        almm_rows=rows,
        sie=sie,
        thresholds={"match_accept": 0.85, "match_ask": 0.60},
        match_id="CWATT:almm_model:item-1",
    )
    assert res["decision"] == "no_match"
    assert res["chosen"] is None
    assert "550" in res["explanation"] or "watt" in res["explanation"].lower()


def test_sie_rerank_normalization_and_devanagari_name_safety(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.match import match_names

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    rerank_model = sie_client.model_id("reranker")
    emb_model = sie_client.model_id("embedder")

    docs = ["doc-zero", "doc-one", "doc-two"]
    _write_fx(
        fx_dir,
        "score",
        rerank_model,
        {"query": "q1", "items": docs},
        {"results": [{"index": 2, "score": 0.91}, {"index": 0, "score": 0.12}, {"index": 1, "score": 0.55}]},
    )
    _write_fx(fx_dir, "encode", emb_model, {"text": "गुरप्रीत सिंह गिल"}, {"dense": [1.0, 0.0, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Gurpreet Singh Gill"}, {"dense": [0.98, 0.2, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Harpreet Kaur Sandhu"}, {"dense": [0.7, 0.7, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Harpreet Kaur Gill"}, {"dense": [0.7, 0.65, 0.2, 0.0]})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    sie = sie_client.SIE(case_id="CRERANK", stage="match")
    scores = sie.rerank("reranker", "q1", docs)
    assert scores == pytest.approx([0.12, 0.55, 0.91])

    # Devanagari transliteration matches English name
    deva_res = match_names(
        [("i1", "text", "गुरप्रीत सिंह गिल"), ("i2", "bill", "Gurpreet Singh Gill")],
        sie=sie,
        thresholds={"name_match_accept": 0.90, "match_ask": 0.60},
        match_id="CRERANK:name:deva",
    )
    assert deva_res["decision"] == "match"

    # Surname conflict (Sandhu vs Gill) must NOT auto-match
    conflict_res = match_names(
        [("i1", "bill", "Harpreet Kaur Sandhu"), ("i2", "bank_passbook", "Harpreet Kaur Gill")],
        sie=sie,
        thresholds={"name_match_accept": 0.90, "match_ask": 0.60},
        match_id="CRERANK:name:conflict",
    )
    assert conflict_res["decision"] != "match"

    # CLI exits non-zero when fields.json is missing
    runner = CliRunner()
    miss_res = runner.invoke(cli.app, ["match", "MISSING_CASE"])
    assert miss_res.exit_code != 0


def test_match_empty_fields_and_photo_checks(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.match import match_case, match_names

    runs_dir = tmp_path / "runs" / "CEMPTY"
    runs_dir.mkdir(parents=True)
    (runs_dir / "fields.json").write_text("[]", encoding="utf-8")
    (runs_dir / "photo_checks.json").write_text("[]", encoding="utf-8")

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", tmp_path / "empty_fx")

    matches = match_case("CEMPTY", root=tmp_path)
    schema = json.loads((ROOT / "schemas" / "match.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in matches:
        assert not list(validator.iter_errors(rec)), f"Schema error on empty case: {rec}"

    by_id = {m["match_id"]: m for m in matches}
    assert by_id["CEMPTY:name"]["decision"] == "no_match"
    assert by_id["CEMPTY:name"]["chosen"] is None
    assert by_id["CEMPTY:name"]["confidence"] == 0.0

    assert by_id["CEMPTY:consumer_no"]["decision"] == "no_match"
    assert by_id["CEMPTY:consumer_no"]["chosen"] is None
    assert "DOC-CONSUMER-NO" in by_id["CEMPTY:consumer_no"]["explanation"]

    assert by_id["CEMPTY:almm_model"]["decision"] == "ask"
    assert by_id["CEMPTY:almm_model"]["chosen"] is None

    assert by_id["CEMPTY:serial_set:modules"]["decision"] == "ask"
    assert by_id["CEMPTY:serial_set:inverter"]["decision"] == "ask"

    # Malformed non-dict fields entry is safely skipped and single name routes to ask
    (runs_dir / "fields.json").write_text(
        json.dumps([{"item_id": "i1", "doc_type": "bill", "fields": "not-a-dict"}]),
        encoding="utf-8",
    )
    matches2 = match_case("CEMPTY", root=tmp_path)
    assert len(matches2) == 5

    sie = sie_client.SIE(case_id="CEMPTY", stage="match")
    single_name = match_names(
        [("i1", "bill", "Gurpreet Singh Gill")],
        sie=sie,
        thresholds={"name_match_accept": 0.90, "match_ask": 0.60},
        match_id="CEMPTY:name:single",
    )
    assert single_name["decision"] == "ask"
    assert single_name["chosen"] is None


def test_match_completely_different_names_no_match(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.match import match_names

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    emb_model = sie_client.model_id("embedder")
    _write_fx(fx_dir, "encode", emb_model, {"text": "Ramesh Kumar Sharma"}, {"dense": [1.0, 0.0, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Sukhdev Singh Bajwa"}, {"dense": [0.0, 1.0, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Smt. Harpreet Kaur W/O Baljit Singh"}, {"dense": [0.5, 0.5, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Harpreet Kaur"}, {"dense": [0.5, 0.5, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Mr."}, {"dense": [0.1, 0.0, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Shri"}, {"dense": [0.1, 0.0, 0.0, 0.0]})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)
    sie = sie_client.SIE(case_id="CDIFFNAME", stage="match")
    thresholds = {"name_match_accept": 0.90, "match_ask": 0.60}

    diff_res = match_names(
        [("i1", "bill", "Ramesh Kumar Sharma"), ("i2", "aadhaar", "Sukhdev Singh Bajwa")],
        sie=sie,
        thresholds=thresholds,
        match_id="CDIFFNAME:name:diff",
    )
    assert diff_res["decision"] == "no_match"
    assert diff_res["chosen"] is None
    assert diff_res["confidence"] < 0.60

    # Honorific + relation suffix stripped properly -> match
    rel_res = match_names(
        [("i1", "aadhaar", "Smt. Harpreet Kaur W/O Baljit Singh"), ("i2", "bill", "Harpreet Kaur")],
        sie=sie,
        thresholds=thresholds,
        match_id="CDIFFNAME:name:rel",
    )
    assert rel_res["decision"] == "match"

    # Honorific-only inputs normalize to empty tokens -> no_match
    empty_tok_res = match_names(
        [("i1", "bill", "Mr."), ("i2", "aadhaar", "Shri")],
        sie=sie,
        thresholds=thresholds,
        match_id="CDIFFNAME:name:empty_tok",
    )
    assert empty_tok_res["decision"] == "no_match"
    assert empty_tok_res["chosen"] is None
    assert empty_tok_res["confidence"] == 0.0


def test_match_almm_cell_type_mismatch_and_reranker_fallback(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.match import match_almm_model

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    emb_model = sie_client.model_id("embedder")
    rerank_model = sie_client.model_id("reranker")

    rows = [
        {
            "ref_id": "MOCK-0417",
            "maker": "PENTARAY",
            "model_code": "PR-M540-HC",
            "wp": "540",
            "cell_type": "MONO-PERC",
        },
        {
            "ref_id": "MOCK-0024",
            "maker": "SOLVEDA",
            "model_code": "SO-M540-BF",
            "wp": "540",
            "cell_type": "MONO-PERC",
        },
    ]
    docs = ["PENTARAY PR-M540-HC 540W MONO-PERC", "SOLVEDA SO-M540-BF 540W MONO-PERC"]
    for doc in docs:
        _write_fx(fx_dir, "encode", emb_model, {"text": doc}, {"dense": _det_vec(doc)})

    # 1. Cell-type mismatch: TOPCON vs MONO-PERC (same maker & wattage, high reranker score)
    q_cell = "PENTARAY PR-T540-HC 540W TOPCON"
    _write_fx(fx_dir, "encode", emb_model, {"text": q_cell}, {"dense": _det_vec(q_cell)})
    _write_fx(fx_dir, "score", rerank_model, {"query": q_cell, "items": docs}, {"scores": [0.98, 0.10]})

    # 2. Maker mismatch: SOLVEDA vs PENTARAY and model_code mismatch vs SO-M540-BF
    q_maker = "SOLVEDA PR-M540-HC"
    _write_fx(fx_dir, "encode", emb_model, {"text": q_maker}, {"dense": _det_vec(q_maker)})
    _write_fx(fx_dir, "score", rerank_model, {"query": q_maker, "items": docs}, {"scores": [0.95, 0.80]})

    # 3. Model code edit-distance 1 slip: PR-M540-HD vs PR-M540-HC -> ask (never match)
    q_slip = "PENTARAY PR-M540-HD 540W MONO-PERC"
    _write_fx(fx_dir, "encode", emb_model, {"text": q_slip}, {"dense": _det_vec(docs[0])})
    _write_fx(fx_dir, "score", rerank_model, {"query": q_slip, "items": docs}, {"scores": [0.99, 0.10]})

    # 4. Reranker optional fallback (no score fixture for q_fallback)
    q_fallback = "PENTARAY PR-M540-HC 540W MONO-PERC"
    _write_fx(fx_dir, "encode", emb_model, {"text": q_fallback}, {"dense": _det_vec(docs[0])})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)
    sie = sie_client.SIE(case_id="CALMM", stage="match")
    thresholds = {"match_accept": 0.85, "match_ask": 0.60}

    cell_res = match_almm_model(
        query=q_cell, almm_rows=rows, sie=sie, thresholds=thresholds, match_id="CALMM:cell"
    )
    assert cell_res["decision"] == "no_match"
    assert cell_res["chosen"] is None
    assert cell_res["confidence"] == 0.0
    assert "cell_type" in cell_res["explanation"].lower()

    maker_res = match_almm_model(
        query=q_maker, almm_rows=rows, sie=sie, thresholds=thresholds, match_id="CALMM:maker"
    )
    assert maker_res["decision"] == "no_match"
    assert maker_res["chosen"] is None

    slip_res = match_almm_model(
        query=q_slip, almm_rows=rows, sie=sie, thresholds=thresholds, match_id="CALMM:slip"
    )
    assert slip_res["decision"] == "ask"
    assert slip_res["chosen"] is None

    fb_res = match_almm_model(
        query=q_fallback,
        almm_rows=rows,
        sie=sie,
        thresholds=thresholds,
        match_id="CALMM:fallback",
        reranker_optional=True,
    )
    assert fb_res["decision"] == "match"
    assert fb_res["chosen"] == "MOCK-0417"
    assert "fallback" in fb_res["explanation"].lower()


def test_match_serial_set_missing_extra_and_edit_distance_gt_one() -> None:
    from surya.match import _match_inverter_serials, _match_module_serials

    # Missing serial in crew list -> no_match
    missing_res = _match_module_serials(
        [
            ("i1", "dcr_undertaking", ["PR540-26-000101", "PR540-26-000102"]),
            ("i2", "text", ["PR540-26-000101"]),
        ],
        declared_count=2,
        match_id="CSER2:missing",
    )
    assert missing_res["decision"] == "no_match"
    assert missing_res["chosen"] is None

    # Extra serial in crew list -> no_match
    extra_res = _match_module_serials(
        [
            ("i1", "dcr_undertaking", ["PR540-26-000101"]),
            ("i2", "text", ["PR540-26-000101", "PR540-26-000999"]),
        ],
        declared_count=1,
        match_id="CSER2:extra",
    )
    assert extra_res["decision"] == "no_match"
    assert extra_res["chosen"] is None

    # Edit distance > 1 -> no_match
    ed_gt1_res = _match_module_serials(
        [
            ("i1", "dcr_undertaking", ["PR540-26-000101", "PR540-26-000102"]),
            ("i2", "text", ["PR540-26-000101", "PR540-26-000999"]),
        ],
        declared_count=2,
        match_id="CSER2:ed_gt1",
    )
    assert ed_gt1_res["decision"] == "no_match"
    assert ed_gt1_res["chosen"] is None

    # Duplicate serial inside single source -> no_match with MOD-SERIAL-DUPLICATE
    dup_res = _match_module_serials(
        [("i1", "dcr_undertaking", ["PR540-26-000101", "PR540-26-000101"])],
        declared_count=2,
        match_id="CSER2:dup",
    )
    assert dup_res["decision"] == "no_match"
    assert "MOD-SERIAL-DUPLICATE" in dup_res["explanation"]

    # Single source serial count != declared module_count -> no_match
    count_mismatch = _match_module_serials(
        [("i1", "dcr_undertaking", ["PR540-26-000101"])],
        declared_count=4,
        match_id="CSER2:count",
    )
    assert count_mismatch["decision"] == "no_match"
    assert count_mismatch["chosen"] is None

    # Inverter serial edit distance > 1 -> no_match
    inv_mismatch = _match_inverter_serials(
        [("i1", "text", "INV3K-24-0091"), ("i2", "inverter_label", "INV3K-24-9999")],
        match_id="CSER2:inv_gt1",
    )
    assert inv_mismatch["decision"] == "no_match"
    assert inv_mismatch["chosen"] is None


def test_match_consumer_vs_meter_label_disambiguation_on_bill_text() -> None:
    from surya.match import match_consumer_no

    bill_reading = [
        {
            "item_id": "CBILL-item-001",
            "doc_type": "bill",
            "text": "DHBVN Electricity Bill\nConsumer Number: 3001000123\nMeter Number: HR0099887\nLoad: 3 kW",
        }
    ]

    # Disambiguated consumer_no matches cleanly when fields.json lacks meter_no
    ok_fields = [
        {
            "item_id": "CBILL-item-001",
            "doc_type": "bill",
            "fields": {
                "consumer_no": {"value": "3001000123", "normalized": "3001000123", "provenance": _prov("CBILL-item-001")},
            },
        }
    ]
    ok_res = match_consumer_no(ok_fields, [], bill_reading, {}, "CBILL:ok")
    assert ok_res["decision"] == "match"
    assert ok_res["chosen"] == "3001000123"
    assert "HR0099887" in ok_res["explanation"]

    # Swapped meter_no entered into consumer_no is caught via bill text "Meter Number:" label
    swapped_fields = [
        {
            "item_id": "CBILL-item-002",
            "doc_type": "dcr_undertaking",
            "fields": {
                "consumer_no": {"value": "HR0099887", "normalized": "HR0099887", "provenance": _prov("CBILL-item-002")},
            },
        }
    ]
    swap_res = match_consumer_no(swapped_fields, [], bill_reading, {}, "CBILL:swap")
    assert swap_res["decision"] == "no_match"
    assert swap_res["chosen"] is None
    assert "DOC-CONSUMER-NO" in swap_res["explanation"]
    assert "bill_reading_meter" in swap_res["explanation"]

    # Consumer number edit distance 1 across docs -> ask
    ed1_fields = [
        {
            "item_id": "CBILL-item-001",
            "doc_type": "bill",
            "fields": {"consumer_no": {"value": "3001000123", "normalized": "3001000123"}},
        },
        {
            "item_id": "CBILL-item-002",
            "doc_type": "dcr_undertaking",
            "fields": {"consumer_no": {"value": "3001000128", "normalized": "3001000128"}},
        },
    ]
    ed1_res = match_consumer_no(ed1_fields, [], [], {}, "CBILL:ed1")
    assert ed1_res["decision"] == "ask"
    assert ed1_res["chosen"] is None

    # Consumer number edit distance > 1 across docs -> no_match
    ed3_fields = [
        {
            "item_id": "CBILL-item-001",
            "doc_type": "bill",
            "fields": {"consumer_no": {"value": "3001000123", "normalized": "3001000123"}},
        },
        {
            "item_id": "CBILL-item-002",
            "doc_type": "dcr_undertaking",
            "fields": {"consumer_no": {"value": "9991000123", "normalized": "9991000123"}},
        },
    ]
    ed3_res = match_consumer_no(ed3_fields, [], [], {}, "CBILL:ed3")
    assert ed3_res["decision"] == "no_match"
    assert ed3_res["chosen"] is None


def test_sie_embed_and_rerank_boolean_non_numeric_edge_cases(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client

    assert sie_client._normalize_embed_response([True, 0.25, "bad", False, 0.75]) == [0.25, 0.75]
    assert sie_client._normalize_embed_response({"embedding": [False, 0.5, None]}) == [0.5]
    assert sie_client._normalize_embed_response({"data": [{"vector": [True, 0.8, 0.2]}]}) == [0.8, 0.2]
    with pytest.raises(ValueError, match="Unexpected encode response shape"):
        sie_client._normalize_embed_response({"unexpected": [0.1, 0.2]})

    assert sie_client._normalize_rerank_response({"scores": [True, 0.85, "oops", False]}, 4) == [0.0, 0.85, 0.0, 0.0]
    assert sie_client._normalize_rerank_response(
        {
            "results": [
                {"index": 0, "score": True},
                {"index": True, "score": 0.99},
                {"index": False, "score": 0.88},
                {"index": 1, "score": "bad", "relevance_score": 0.65},
                {"index": 99, "score": 0.9},
                {"index": 2, "similarity": 0.4},
            ]
        },
        3,
    ) == [0.0, 0.65, 0.4]
    assert sie_client._normalize_rerank_response({"scores": "bad"}, 2) == [0.0, 0.0]

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    emb_model = sie_client.model_id("embedder")
    rerank_model = sie_client.model_id("reranker")
    _write_fx(fx_dir, "encode", emb_model, {"text": "q"}, {"dense": [True, 0.6, "nan", 0.8]})
    _write_fx(fx_dir, "score", rerank_model, {"query": "q", "items": ["d0", "d1"]}, {"scores": [False, 0.72]})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)
    sie = sie_client.SIE(case_id="CNUM", stage="match")

    assert sie.embed("embedder", "q") == [0.6, 0.8]
    assert sie.rerank("reranker", "q", ["d0", "d1"]) == [0.0, 0.72]
    assert sie.rerank("reranker", "q", []) == []


def test_match_cli_error_exits_missing_files_and_missing_replay_fixture(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", tmp_path / "empty_fx")

    runner = CliRunner()

    # 1. Missing fields.json
    res_missing_fields = runner.invoke(cli.app, ["match", "NO_SUCH_CASE"])
    assert res_missing_fields.exit_code == 1

    # 2. Missing explicit --photo-checks / --readings
    runs_dir = tmp_path / "runs" / "CCLI"
    runs_dir.mkdir(parents=True)
    (runs_dir / "fields.json").write_text("[]", encoding="utf-8")

    res_missing_pc = runner.invoke(
        cli.app, ["match", "CCLI", "--photo-checks", str(tmp_path / "no_pc.json")]
    )
    assert res_missing_pc.exit_code == 1

    res_missing_rd = runner.invoke(
        cli.app, ["match", "CCLI", "--readings", str(tmp_path / "no_rd.json")]
    )
    assert res_missing_rd.exit_code == 1

    # 3. Malformed fields.json (dict instead of list)
    (runs_dir / "fields.json").write_text("{}", encoding="utf-8")
    res_bad_json = runner.invoke(cli.app, ["match", "CCLI"])
    assert res_bad_json.exit_code == 1

    # 4. Missing replay fixture (SIEReplayMissing -> exit code 1)
    (runs_dir / "fields.json").write_text(
        json.dumps(
            [
                {"item_id": "i1", "doc_type": "bill", "fields": {"name": {"value": "Asha Devi"}}},
                {"item_id": "i2", "doc_type": "aadhaar", "fields": {"name": {"value": "Asha Devi"}}},
            ]
        ),
        encoding="utf-8",
    )
    res_missing_fx = runner.invoke(cli.app, ["match", "CCLI"])
    assert res_missing_fx.exit_code == 1
    assert "No fixture" in res_missing_fx.output


def test_match_almm_unlisted_non_almm_maker_and_negative_rerank_clamp(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.match import _parse_module_query, match_almm_model, match_case

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    emb_model = sie_client.model_id("embedder")
    rerank_model = sie_client.model_id("reranker")

    rows = [
        {
            "ref_id": "MOCK-0417",
            "maker": "PENTARAY",
            "model_code": "PR-M540-HC",
            "wp": "540",
            "cell_type": "MONO-PERC",
        },
        {
            "ref_id": "MOCK-0024",
            "maker": "SOLVEDA",
            "model_code": "SO-M540-BF",
            "wp": "540",
            "cell_type": "MONO-PERC",
        },
    ]
    docs = ["PENTARAY PR-M540-HC 540W MONO-PERC", "SOLVEDA SO-M540-BF 540W MONO-PERC"]
    for doc in docs:
        _write_fx(fx_dir, "encode", emb_model, {"text": doc}, {"dense": _det_vec(doc)})

    q_china = "CHINAMODULE CM-540-HC 540W MONO-PERC"
    _write_fx(fx_dir, "encode", emb_model, {"text": q_china}, {"dense": _det_vec(docs[0])})
    _write_fx(fx_dir, "score", rerank_model, {"query": q_china, "items": docs}, {"scores": [0.99, 0.90]})

    q_sunx = "SUNX 540W MONO-PERC"
    _write_fx(fx_dir, "encode", emb_model, {"text": q_sunx}, {"dense": _det_vec(docs[0])})
    _write_fx(fx_dir, "score", rerank_model, {"query": q_sunx, "items": docs}, {"scores": [0.98, 0.85]})

    q_neg = "PENTARAY PR-M540-HC 540W MONO-PERC"
    _write_fx(fx_dir, "encode", emb_model, {"text": q_neg}, {"dense": _det_vec(docs[0])})
    _write_fx(fx_dir, "score", rerank_model, {"query": q_neg, "items": docs}, {"scores": [-5.0, -3.0]})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)
    sie = sie_client.SIE(case_id="CNONALMM", stage="match")
    thresholds = {"match_accept": 0.85, "match_ask": 0.60}

    # Unlisted maker + model code -> no_match (never guesses an ALMM row)
    res_china = match_almm_model(q_china, rows, sie, thresholds, "CNONALMM:china")
    assert res_china["decision"] == "no_match"
    assert res_china["chosen"] is None
    assert "MOD-ALMM" in res_china["explanation"]

    # Unlisted maker without model code -> no_match
    res_sunx = match_almm_model(q_sunx, rows, sie, thresholds, "CNONALMM:sunx")
    assert res_sunx["decision"] == "no_match"
    assert res_sunx["chosen"] is None

    # Word-boundary maker check does not match substring inside another word
    parsed_sub = _parse_module_query("HYPERPENTARAY 540W MONO-PERC", {"PENTARAY"})
    assert parsed_sub["maker"] == "HYPERPENTARAY"

    # Negative reranker logit is clamped to >= 0.0
    res_neg = match_almm_model(q_neg, rows, sie, thresholds, "CNONALMM:neg")
    assert res_neg["confidence"] >= 0.0
    assert all(c["score"] >= 0.0 for c in res_neg["candidates"])

    # End-to-end match_case preserves explicit module_make / module_model and rejects unlisted maker
    ref_dir = tmp_path / "data" / "reference"
    ref_dir.mkdir(parents=True)
    (ref_dir / "almm_mock.csv").write_text(
        "ref_id,maker,model_code,wp,cell_type,note\n"
        "MOCK-0417,PENTARAY,PR-M540-HC,540,MONO-PERC,MOCK\n"
        "MOCK-0024,SOLVEDA,SO-M540-BF,540,MONO-PERC,MOCK\n",
        encoding="utf-8",
    )
    runs_dir = tmp_path / "runs" / "CUNLISTED"
    runs_dir.mkdir(parents=True)
    fields = [
        {
            "item_id": "CUNLISTED-1",
            "doc_type": "dcr_undertaking",
            "fields": {
                "module_make": {"value": "CHINAMODULE", "normalized": "CHINAMODULE"},
                "module_model": {"value": "CM-540-HC 540W MONO-PERC", "normalized": "CM-540-HC 540W MONO-PERC"},
            },
        }
    ]
    (runs_dir / "fields.json").write_text(json.dumps(fields), encoding="utf-8")
    case_matches = match_case("CUNLISTED", root=tmp_path)
    almm_m = next(m for m in case_matches if m["kind"] == "almm_model")
    assert almm_m["decision"] == "no_match"
    assert almm_m["chosen"] is None

    # Force-inclusion of exact model_code row when >20 rows rank higher by cosine
    many_rows = [
        {"ref_id": f"MOCK-{i:04d}", "maker": "SOLVEDA", "model_code": f"SO-M540-{i:02d}", "wp": "540", "cell_type": "MONO-PERC"}
        for i in range(21)
    ] + [
        {"ref_id": "MOCK-9999", "maker": "PENTARAY", "model_code": "PR-M540-ZZ", "wp": "540", "cell_type": "MONO-PERC"}
    ]
    q_force = "PENTARAY PR-M540-ZZ"
    _write_fx(fx_dir, "encode", emb_model, {"text": q_force}, {"dense": [1.0, 0.0, 0.0, 0.0]})
    for r in many_rows[:-1]:
        doc_s = f"{r['maker']} {r['model_code']} {r['wp']}W {r['cell_type']}"
        _write_fx(fx_dir, "encode", emb_model, {"text": doc_s}, {"dense": [1.0, 0.0, 0.0, 0.0]})
    force_doc = "PENTARAY PR-M540-ZZ 540W MONO-PERC"
    _write_fx(fx_dir, "encode", emb_model, {"text": force_doc}, {"dense": [0.9, 0.43589, 0.0, 0.0]})
    res_force = match_almm_model(q_force, many_rows, sie, thresholds, "CNONALMM:force", reranker_optional=True)
    assert res_force["decision"] == "match"
    assert res_force["chosen"] == "MOCK-9999"


def test_match_multi_source_serial_count_mismatch_and_no_ed1_short_circuit() -> None:
    from surya.match import _match_module_serials

    # Two agreeing serial lists (each length 2) when declared_count == 3 -> no_match (MOD-SERIALS-DCR)
    agreeing_incomplete = _match_module_serials(
        [
            ("i1", "dcr_undertaking", ["PR540-26-000101", "PR540-26-000102"]),
            ("i2", "text", ["PR540-26-000101", "PR540-26-000102"]),
        ],
        declared_count=3,
        match_id="CMULTI:count_mismatch",
    )
    assert agreeing_incomplete["decision"] == "no_match"
    assert agreeing_incomplete["chosen"] is None
    assert "MOD-SERIALS-DCR" in agreeing_incomplete["explanation"]

    # Source 2 is edit-distance-1 from anchor, but Source 3 is a full mismatch -> no_match (no short-circuit)
    no_short_circuit = _match_module_serials(
        [
            ("i1", "dcr_undertaking", ["PR540-26-000101", "PR540-26-000102"]),
            ("i2", "text", ["PR540-26-00010I", "PR540-26-000102"]),
            ("i3", "photo", ["PR540-26-000101", "PR540-26-000999"]),
        ],
        declared_count=2,
        match_id="CMULTI:no_short_circuit",
    )
    assert no_short_circuit["decision"] == "no_match"
    assert no_short_circuit["chosen"] is None
    assert "MOD-SERIALS-DCR" in no_short_circuit["explanation"]


def test_match_single_token_name_asks_and_malformed_fields_are_safe(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.match import match_case, match_consumer_no, match_names

    fx_dir = tmp_path / "fx"
    fx_dir.mkdir()
    emb_model = sie_client.model_id("embedder")
    _write_fx(fx_dir, "encode", emb_model, {"text": "Harpreet"}, {"dense": [0.9, 0.1, 0.0, 0.0]})
    _write_fx(fx_dir, "encode", emb_model, {"text": "Harpreet Kaur"}, {"dense": [0.9, 0.1, 0.0, 0.0]})

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)
    sie = sie_client.SIE(case_id="CSINGLE", stage="match")
    thresholds = {"name_match_accept": 0.90, "match_ask": 0.60}

    # Single-token name vs "Harpreet Kaur" must ask, never auto-match
    res_single = match_names(
        [("i1", "text", "Harpreet"), ("i2", "aadhaar", "Harpreet Kaur")],
        sie=sie,
        thresholds=thresholds,
        match_id="CSINGLE:name",
    )
    assert res_single["decision"] == "ask"
    assert res_single["chosen"] is None
    assert "DOC-NAME-MATCH" in res_single["explanation"]

    # Spaced meter ID in bill reading is preserved without truncation
    bill_reading = [
        {"item_id": "b1", "doc_type": "bill", "text": "Meter Number: HR 0099887\nLoad: 3 kW"}
    ]
    swap_fields = [
        {"item_id": "d1", "doc_type": "dcr_undertaking", "fields": {"consumer_no": {"value": "HR0099887"}}}
    ]
    swap_res = match_consumer_no(swap_fields, [], bill_reading, {}, "CSINGLE:spaced_meter")
    assert swap_res["decision"] == "no_match"

    # Malformed non-dict field entries and bool module_count do not crash match_case
    runs_dir = tmp_path / "runs" / "CMAL"
    runs_dir.mkdir(parents=True)
    malformed_fields = [
        {
            "item_id": "m1",
            "doc_type": "bill",
            "fields": {
                "name": None,
                "consumer_no": "not-a-dict",
                "meter_no": 42,
                "module_count": {"normalized": True},
                "module_serials": "not-a-dict",
                "inverter_serial": None,
            },
        }
    ]
    (runs_dir / "fields.json").write_text(json.dumps(malformed_fields), encoding="utf-8")
    mal_matches = match_case("CMAL", root=tmp_path)
    assert len(mal_matches) == 5
