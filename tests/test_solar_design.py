"""Surya Design Studio (D-020): sizing math, cited rules, guarded quote, roof schematic, CLI and workbench."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cfg() -> dict[str, Any]:
    from surya.designer import load_sizing

    return load_sizing(ROOT)


# ------------------------------------------------------------------ deterministic core

@pytest.mark.parametrize("kw,cfa", [(0, 0), (1.0, 30000), (2.0, 60000), (2.16, 62880), (2.7, 72600),
                                    (3.0, 78000), (3.24, 78000), (6.48, 78000), (10, 78000)])
def test_cfa_bands_match_pib(cfg: dict[str, Any], kw: float, cfa: int) -> None:
    """DES-CFA: Rs 30,000/kW up to 2 kW, Rs 18,000 for the 3rd kW, cap Rs 78,000."""
    from surya.designer import cfa_for_kw

    assert cfa_for_kw(kw, cfg) == cfa


def test_three_options_and_money_math(cfg: dict[str, Any]) -> None:
    from surya.designer import recommend, size_options

    inp = {"monthly_kwh": 380, "roof_sqft": 420, "sanctioned_load_kw": 5, "tariff_inr_per_kwh": 7.2}
    opts = size_options(inp, 540, cfg)
    by = {o["option_id"]: o for o in opts}
    assert [o["option_id"] for o in opts] == ["sweet_spot", "full_offset", "compact"]
    assert by["sweet_spot"]["panels"] == 6 and by["sweet_spot"]["kw"] == 3.24  # smallest system >= 3 kW
    assert by["compact"]["panels"] == 4 and by["compact"]["kw"] == 2.16  # 2 kW class
    assert by["full_offset"]["panels"] == 6  # 380 units / (4.0 * 365/12) = 3.12 kW -> 6 x 540 Wp
    for o in opts:
        assert o["net_cost_inr"] == o["gross_cost_inr"] - o["cfa_inr"]
        gen = o["kw"] * 4.0 * 365 / 12
        save = min(gen, 380) * 7.2 + max(0, gen - 380) * cfg["export_credit_inr_per_kwh"]
        assert o["monthly_savings_inr"] == round(save)
        assert o["payback_years"] == round(o["net_cost_inr"] / (save * 12), 1)
        assert o["savings_25y_inr"] == round(save * 12 * 25 - o["net_cost_inr"])
        assert o["co2_tonnes_per_year"] == round(gen * 12 * 0.82 / 1000, 2)
        assert o["gross_cost_range_inr"][0] <= o["gross_cost_inr"] <= o["gross_cost_range_inr"][1]
        assert {"DES-CFA", "DES-BENCHMARK-COST", "DES-GENERATION", "DES-CO2"} <= set(o["rule_ids"])
    assert recommend(opts) == "sweet_spot"


def test_flags_and_recommendation_rules(cfg: dict[str, Any]) -> None:
    from surya.designer import recommend, size_options

    # Big bill, sanctioned 5 kW: full offset needs a load upgrade, automatic up to 10 kW -> not blocking.
    big = size_options({"monthly_kwh": 760, "roof_sqft": 900, "sanctioned_load_kw": 5, "tariff_inr_per_kwh": 7.8}, 540, cfg)
    full = next(o for o in big if o["option_id"] == "full_offset")
    load = next(f for f in full["flags"] if f["code"] == "LOAD_UPGRADE")
    assert load["blocking"] is False and load["rule_id"] == "DES-LOAD-ENHANCE" and "automatic" in load["text"]
    assert recommend(big) == "full_offset"
    # Above 10 kW the upgrade is not automatic -> blocking, never recommended.
    huge = size_options({"monthly_kwh": 1500, "roof_sqft": 1500, "sanctioned_load_kw": 5, "tariff_inr_per_kwh": 8}, 540, cfg)
    hf = next(o for o in huge if o["option_id"] == "full_offset")
    assert hf["kw"] > 10 and any(f["code"] == "LOAD_UPGRADE" and f["blocking"] for f in hf["flags"])
    assert recommend(huge) != "full_offset"
    # Small roof: the offset option is flagged ROOF_SHORT (blocking); the sweet spot is capped to the roof.
    small = size_options({"monthly_kwh": 520, "roof_sqft": 330, "sanctioned_load_kw": 5, "tariff_inr_per_kwh": 7.5}, 540, cfg)
    sf = next(o for o in small if o["option_id"] == "full_offset")
    assert any(f["code"] == "ROOF_SHORT" and f["blocking"] for f in sf["flags"])
    assert recommend(small) != "full_offset"
    # Tiny roof: no option may exceed what the roof allows by area, and every option has >= 1 panel.
    tiny = size_options({"monthly_kwh": 300, "roof_sqft": 100, "tariff_inr_per_kwh": 7}, 540, cfg)
    assert all(o["panels"] >= 1 for o in tiny)
    assert next(o for o in tiny if o["option_id"] == "sweet_spot")["panels"] == 2  # floor(100 / 90 kW-sqft / 0.54 kW)


def test_roof_schematic_marks_panels_that_do_not_fit(cfg: dict[str, Any]) -> None:
    from surya.designer import roof_layout, roof_svg, size_options

    o = size_options({"monthly_kwh": 380, "roof_sqft": 420, "sanctioned_load_kw": 5, "tariff_inr_per_kwh": 7.2}, 540, cfg)[0]
    svg = roof_svg(o, 420, cfg)
    assert svg.startswith("<svg ") and "class=\"setback\"" in svg and "<text x=\"6\" y=\"26\" text-anchor=\"middle\">N</text>" in svg
    assert len(re.findall(r'class="pv( over)?"', svg)) == o["panels"] and "3.24 kW" in svg
    assert 'class="pv over"' not in svg  # 6 panels fit a 420 sq ft roof with a 2 ft walkway
    cramped = dict(o, panels=12)
    lay = roof_layout(420, cfg)
    assert len(re.findall(r'class="pv over"', roof_svg(cramped, 420, cfg))) == 12 - lay["capacity"]
    assert lay["capacity"] == max(lay["cols"] * lay["rows"], 0)


# ------------------------------------------------------------------ SIE reuse (fake SIE: no network)

class _FakeSIE:
    """Embeds/reranks like the real matcher needs; LLM and guard behaviour set per test."""

    def __init__(self, llm: dict[str, str] | None = None, guard: str = "safe") -> None:
        self.llm, self.guard_verdict, self.calls = llm or {}, guard, []

    def embed(self, key: str, text: str) -> list[float]:
        self.calls.append(("embed", key))
        return [1.0, 0.0] if "PR-M540-HC" in text.upper() else [0.0, 1.0]

    def rerank(self, key: str, query: str, docs: list[str]) -> list[float]:
        self.calls.append(("rerank", key))
        return [0.97 if "PR-M540-HC" in d.upper() or "kW" in query and "3.3 kW" in d else 0.05 for d in docs]

    def generate(self, key: str, prompt: str, max_new_tokens: int = 0, temperature: float = 0.0) -> dict[str, str]:
        self.calls.append(("generate", key))
        return {"text": self.llm.get("hi" if "Language: Hindi" in prompt else "en", "")}

    def guard(self, key: str, text: str) -> dict[str, Any]:
        self.calls.append(("guard", key))
        return {"verdict": self.guard_verdict, "categories": [] if self.guard_verdict == "safe" else ["unauthorized_promise"]}


INPUTS = {"monthly_kwh": 380, "roof_sqft": 420, "sanctioned_load_kw": 5, "tariff_inr_per_kwh": 7.2, "city": "Ambala"}


def test_design_is_schema_valid_and_quote_is_held(cfg: dict[str, Any]) -> None:
    from surya.designer import build_design, template_quote

    sie = _FakeSIE()
    d = build_design(INPUTS, root=ROOT, sie=sie, module_query="PENTARAY PR-M540-HC")
    schema = json.loads((ROOT / "schemas" / "solar_design.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(d)
    assert d["module"]["ref_id"] == "MOCK-0417" and d["module"]["decision"] == "match" and d["module"]["wp"] == 540
    assert {k for k, _ in sie.calls} >= {"embed", "rerank", "generate", "guard"}
    assert [q["language"] for q in d["quote"]] == ["en", "hi"]
    # Empty model text -> the deterministic template, still guarded, never sendable.
    rec = next(o for o in d["options"] if o["option_id"] == d["recommended"])
    for q in d["quote"]:
        assert q["source"] == "template" and q["text"] == template_quote(rec, d["module"], rec["inverter"], q["language"])
        assert q["sendable"] is False and q["status"] == "needs_installer_approval" and q["guard"]["verdict"] == "safe"
    assert {r["rule_id"] for r in d["rules"]} == {"DES-CFA", "DES-LOAD-ENHANCE", "DES-ALMM", "DES-ROOF-AREA",
                                                  "DES-GENERATION", "DES-CO2", "DES-BENCHMARK-COST"}
    for o in d["options"]:
        inv = o["inverter"]
        assert inv["decision"] == "match" and 0.85 <= o["kw"] / inv["ac_kw"] <= 1.25


def test_llm_quote_keeps_only_design_numbers() -> None:
    from surya.designer import build_design

    good = ("Hello ji, a 3.24 kW system costs Rs 1,78,200; subsidy Rs 78,000; you pay Rs 1,00,200 and save about "
            "Rs 2,779 a month; payback about 3.0 years. Estimate only; final quote after a site survey.")
    bad = good.replace("Rs 78,000", "Rs 95,000")  # invents a bigger subsidy
    hi = "नमस्ते जी, 3.24 kW सिस्टम की लागत Rs 1,78,200, सब्सिडी Rs 78,000, आपकी लागत Rs 1,00,200। यह अनुमान है।"
    d = build_design(INPUTS, root=ROOT, sie=_FakeSIE({"en": good, "hi": hi}), module_query="PENTARAY PR-M540-HC")
    assert [q["source"] for q in d["quote"]] == ["llm", "llm"] and d["quote"][0]["text"] == good
    d2 = build_design(INPUTS, root=ROOT, sie=_FakeSIE({"en": bad, "hi": "Hello in English only"}),
                      module_query="PENTARAY PR-M540-HC")
    en, hi2 = d2["quote"]
    assert en["source"] == "template" and "95000" in en["note"] and "95,000" not in en["text"]
    assert hi2["source"] == "template" and re.search(r"[ऀ-ॿ]", hi2["text"])  # wrong script -> template


def test_unsafe_guard_blocks_quote_and_non_almm_module_is_replaced() -> None:
    from surya.designer import build_design

    d = build_design(INPUTS, root=ROOT, sie=_FakeSIE(guard="unsafe"), module_query="SOLARX SX-M550-MONO")
    assert all(q["status"] == "blocked" and q["sendable"] is False for q in d["quote"])
    m = d["module"]
    assert m["replaced_query"] == "SOLARX SX-M550-MONO" and m["replaced_decision"] in ("no_match", "ask")
    assert m["ref_id"] == "MOCK-0417"  # the installer's stock module, itself matched on the mock ALMM list


# ------------------------------------------------------------------ rules, replay, CLI, workbench

def test_design_rules_are_cited_but_never_case_verdicts() -> None:
    from surya.rules import load_rules

    raw = yaml.safe_load((ROOT / "rules" / "claims" / "design.yaml").read_text(encoding="utf-8"))
    assert raw and all(r["applies_to"] == "design" and r["source_url"].startswith("https://") for r in raw)
    ids = {r["id"] for r in load_rules(ROOT)}
    assert not any(i.startswith("DES-") for i in ids) and len(ids) == 22


def test_design_case_in_replay_uses_sie_bill_fields(case_root: Path) -> None:
    from surya.designer import design_case

    d = design_case("C1", root=case_root)
    assert (case_root / "runs" / "C1" / "design.json").is_file()
    assert d["inputs"]["sanctioned_load_kw"] == 5.0 and d["inputs"]["source"]["sanctioned_load_kw"] == "bill_sie_extraction"
    assert d["inputs"]["source"]["monthly_kwh"] == "customer_stated"  # bills print no history: never invented
    assert d["recommended"] == "sweet_spot" and all(q["guard"]["verdict"] == "safe" for q in d["quote"])
    c4 = design_case("C4", root=case_root)
    assert c4["module"]["replaced_decision"] == "no_match"  # C4's module is not on the mock ALMM list


def test_cli_design_standalone_and_case(case_root: Path) -> None:
    from surya import cli

    runner = CliRunner()
    res = runner.invoke(cli.app, ["design", "--bill-kwh", "400", "--roof-sqft", "450", "--load-kw", "5",
                                  "--tariff", "7.5", "--city", "Hisar"])
    assert res.exit_code == 0, res.output
    assert "Subsidy Sweet-Spot" in res.output and "Full Bill Offset" in res.output and "Compact Roof-Safe" in res.output
    assert (case_root / "runs" / "design" / "standalone.json").is_file()
    assert runner.invoke(cli.app, ["design", "C5"]).exit_code == 0
    bad = runner.invoke(cli.app, ["design"])
    assert bad.exit_code != 0


def test_workbench_is_offline_and_escapes_data(case_root: Path) -> None:
    from surya.designer import design_case
    from surya.workbench import render_workbench

    for cid in ("C1", "C2"):
        design_case(cid, root=case_root)
    rp = case_root / "runs" / "C1" / "case_report.json"
    rep = json.loads(rp.read_text(encoding="utf-8"))
    rep["replies"][0]["text"] = "</script><script>alert(1)</script>"
    rp.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
    html = render_workbench(case_root).read_text(encoding="utf-8")
    assert 'href="C1.html"' in html and "synthetic" in html.lower()
    assert "<script>alert(1)" not in html and html.count("</script>") == 2
    assert not re.search(r'(src|href)="https?://', html)  # zero CDN (rule links are built at runtime from data)
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.DOTALL).group(1))
    assert len(data["models"]) == 15 and data["live"]["metrics"]["field_doc"]["correct"] == 238
    assert [c["case_id"] for c in data["cases"] if c["design"]] == ["C1", "C2"]
