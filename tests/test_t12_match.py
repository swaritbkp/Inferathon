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


def _copy_runs_subset(case_id: str, tmp_path: Path) -> None:
    src_runs = ROOT / "runs" / case_id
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
