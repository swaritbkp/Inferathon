"""Surya Design Studio (D-020): size a rooftop plant, price it, and draft a guarded EN + HI quote.

Deterministic core (no model involved): three options from monthly units, roof area, sanctioned load and tariff,
using config/solar_sizing.yaml and the cited rules in rules/claims/design.yaml (applies_to: design).

SIE reuse (all through src/surya/sie_client.py):
- bill fields (sanctioned load, category, district) come from the case's own OCR + GLiNER2 extraction (fields.json);
- the module is matched to the mock ALMM list with BGE-M3 + Qwen3 reranker (same matcher as MOD-ALMM);
- the inverter shortlist (capacity-filtered, data/reference/inverters_mock.csv) is ranked by the reranker;
- Qwen3.8 (thinking off) writes the quote in English and Hindi; every number in it must come from the design,
  otherwise the deterministic template is used; Qwen3Guard checks both texts (response moderation).
A quote commits money, so it is never "sendable": it waits for the installer's approval (rules/safety.md).
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, SIEReplayMissing

OPTION_IDS = ("sweet_spot", "full_offset", "compact")
OPTION_NAMES = {
    "sweet_spot": "Subsidy Sweet-Spot",
    "full_offset": "Full Bill Offset",
    "compact": "Compact Roof-Safe",
}
DESIGN_RULES = ("DES-CFA", "DES-LOAD-ENHANCE", "DES-ALMM", "DES-ROOF-AREA", "DES-GENERATION", "DES-CO2",
                "DES-BENCHMARK-COST")
FALLBACK_MODULE = {"ref_id": "MOCK-0417", "maker": "PENTARAY", "model_code": "PR-M540-HC", "wp": 540}


# ----------------------------------------------------------------------------------------------- config

def load_sizing(root: Path | None = None) -> dict[str, Any]:
    base = root or DEFAULT_ROOT
    p = base / "config" / "solar_sizing.yaml"
    if not p.is_file():
        p = DEFAULT_ROOT / "config" / "solar_sizing.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def design_rules(root: Path | None = None) -> list[dict[str, Any]]:
    base = root or DEFAULT_ROOT
    p = base / "rules" / "claims" / "design.yaml"
    if not p.is_file():
        p = DEFAULT_ROOT / "rules" / "claims" / "design.yaml"
    return [r for r in (yaml.safe_load(p.read_text(encoding="utf-8")) or []) if r.get("applies_to") == "design"]


# ------------------------------------------------------------------------------------- deterministic math

def cfa_for_kw(kw: float, cfg: dict[str, Any]) -> int:
    """DES-CFA: Rs 30,000/kW up to 2 kW, Rs 18,000 for the 3rd kW, capped at Rs 78,000."""
    c = cfg["cfa"]
    kw = max(0.0, float(kw))
    amount = min(kw, 2.0) * c["per_kw_first_2kw"] + max(0.0, min(kw, 3.0) - 2.0) * c["per_kw_third_kw"]
    return round(min(amount, c["cap_inr"]))


def cost_per_kw(kw: float, cfg: dict[str, Any]) -> tuple[int, int, int]:
    """DES-BENCHMARK-COST: (low, mid, high) Rs per kW for this size band."""
    bands = sorted(cfg["benchmark_cost_inr_per_kw"], key=lambda b: b["up_to_kw"])
    band = next((b for b in bands if kw <= b["up_to_kw"]), bands[-1])
    return int(band["low"]), round((band["low"] + band["high"]) / 2), int(band["high"])


def _option(oid: str, panels: int, wp: int, inputs: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    kw = round(panels * wp / 1000.0, 2)
    gen_month = kw * float(cfg["generation_kwh_per_kw_day"]) * 365 / 12
    use = float(inputs["monthly_kwh"])
    tariff = float(inputs["tariff_inr_per_kwh"])
    self_used = min(gen_month, use)
    exported = max(0.0, gen_month - use)
    monthly_savings = self_used * tariff + exported * float(cfg["export_credit_inr_per_kwh"])
    low, mid, high = cost_per_kw(kw, cfg)
    gross = round(kw * mid)
    cfa = cfa_for_kw(kw, cfg)
    net = max(0, gross - cfa)
    annual = monthly_savings * 12
    years = int(cfg["lifetime_years"])
    roof_needed = kw * float(cfg["roof_sqft_per_kw"])
    flags: list[dict[str, str]] = []
    load = inputs.get("sanctioned_load_kw")
    if load is not None and kw > float(load):
        auto = float(cfg["load_auto_enhance_up_to_kw"])
        flags.append({
            "code": "LOAD_UPGRADE",
            "rule_id": "DES-LOAD-ENHANCE",
            "blocking": kw > auto,
            "text": (f"{kw} kW is above the sanctioned load of {float(load):g} kW: apply for a load enhancement"
                     + (f" (automatic up to {auto:g} kW)." if kw <= auto else f"; above {auto:g} kW it is not automatic.")),
        })
    if roof_needed > float(inputs["roof_sqft"]) + 1e-6:
        flags.append({
            "code": "ROOF_SHORT",
            "rule_id": "DES-ROOF-AREA",
            "blocking": True,
            "text": f"Needs about {roof_needed:.0f} sq ft of shadow-free roof; only {float(inputs['roof_sqft']):.0f} sq ft is available.",
        })
    lay = roof_layout(float(inputs["roof_sqft"]), cfg)
    if panels > lay["capacity"] and roof_needed <= float(inputs["roof_sqft"]) + 1e-6:
        flags.append({
            "code": "LAYOUT_TIGHT",
            "rule_id": "DES-ROOF-AREA",
            "blocking": False,
            "text": (f"The area rule allows it, but a simple grid inside a {lay['setback_ft']:g} ft setback fits "
                     f"{lay['capacity']} of {panels} panels; the site survey decides the layout."),
        })
    if exported > 0.15 * gen_month:
        flags.append({
            "code": "EXPORT_HEAVY",
            "rule_id": "DES-GENERATION",
            "blocking": False,
            "text": f"About {exported:.0f} of {gen_month:.0f} units a month go to the grid at the lower export credit.",
        })
    return {
        "option_id": oid,
        "name": OPTION_NAMES[oid],
        "kw": kw,
        "panels": panels,
        "module_wp": wp,
        "monthly_generation_kwh": round(gen_month, 1),
        "bill_offset_pct": round(min(100.0, 100.0 * gen_month / use) if use else 0.0, 1),
        "gross_cost_inr": gross,
        "gross_cost_range_inr": [round(kw * low), round(kw * high)],
        "cfa_inr": cfa,
        "net_cost_inr": net,
        "monthly_savings_inr": round(monthly_savings),
        "payback_years": round(net / annual, 1) if annual > 0 else None,
        "savings_25y_inr": round(annual * years - net),
        "co2_tonnes_per_year": round(gen_month * 12 * float(cfg["co2_kg_per_kwh"]) / 1000.0, 2),
        "co2_tonnes_lifetime": round(gen_month * 12 * years * float(cfg["co2_kg_per_kwh"]) / 1000.0, 1),
        "roof_used_sqft": round(roof_needed, 0),
        "flags": flags,
        "rule_ids": ["DES-CFA", "DES-BENCHMARK-COST", "DES-GENERATION", "DES-CO2", "DES-ROOF-AREA"]
        + (["DES-LOAD-ENHANCE"] if any(f["code"] == "LOAD_UPGRADE" for f in flags) else []),
    }


def size_options(inputs: dict[str, Any], module_wp: int, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """The three deterministic options (DES-* rules). Panel counts are whole modules."""
    wp = int(module_wp)
    gen_day = float(cfg["generation_kwh_per_kw_day"])
    per_kw = float(cfg["roof_sqft_per_kw"])
    roof_max = max(1, math.floor(float(inputs["roof_sqft"]) / per_kw * 1000 / wp + 1e-9))
    offset_kw = float(inputs["monthly_kwh"]) * 12 / (gen_day * 365)
    full = max(1, math.ceil(offset_kw * 1000 / wp - 1e-9))
    sweet = min(max(1, math.ceil(3000 / wp - 1e-9)), roof_max)
    # Compact: the 2 kW class (whole Rs 30,000/kW CFA tier, lowest up-front cost), on at most
    # roof_safe_fraction of the roof and within the sanctioned load.
    safe = math.floor(float(cfg["roof_safe_fraction"]) * float(inputs["roof_sqft"]) / per_kw * 1000 / wp + 1e-9)
    load = inputs.get("sanctioned_load_kw")
    if load is not None:
        safe = min(safe, math.floor(float(load) * 1000 / wp + 1e-9))
    compact = max(1, min(math.ceil(2000 / wp - 1e-9), safe, sweet))
    return [_option("sweet_spot", sweet, wp, inputs, cfg), _option("full_offset", full, wp, inputs, cfg),
            _option("compact", compact, wp, inputs, cfg)]


def recommend(options: list[dict[str, Any]]) -> str:
    """Highest 25-year net savings among options without a blocking flag (short roof, or a load upgrade
    that is not automatic); else the sweet spot."""
    clean = [o for o in options if not any(f.get("blocking") for f in o["flags"])]
    pool = clean or [o for o in options if o["option_id"] == "sweet_spot"]
    return max(pool, key=lambda o: (o["savings_25y_inr"], -o["kw"]))["option_id"]


# ------------------------------------------------------------------------------------------ schematic

MODULE_FT = (7.5, 3.7)  # 540 Wp class module footprint, feet
GAP_FT = 0.4
ROOF_ASPECT = 1.5  # assumed roof shape (long side east-west); a site survey replaces this


def roof_layout(roof_sqft: float, cfg: dict[str, Any]) -> dict[str, Any]:
    """Grid that fits inside the edge setback; picks the module orientation that fits more panels."""
    w = math.sqrt(max(roof_sqft, 1.0) * ROOF_ASPECT)
    h = max(roof_sqft, 1.0) / w
    sb = float(cfg.get("setback_ft", 3))
    iw, ih = max(w - 2 * sb, 0.0), max(h - 2 * sb, 0.0)
    best = None
    for mw, mh in (MODULE_FT, MODULE_FT[::-1]):
        cols = int((iw + GAP_FT) // (mw + GAP_FT))
        rows = int((ih + GAP_FT) // (mh + GAP_FT))
        if best is None or cols * rows > best["capacity"]:
            best = {"cols": max(cols, 0), "rows": max(rows, 0), "capacity": max(cols, 0) * max(rows, 0), "mw": mw, "mh": mh}
    return {"w_ft": w, "h_ft": h, "setback_ft": sb, **best}


def roof_svg(option: dict[str, Any], roof_sqft: float, cfg: dict[str, Any], *, width: int = 420) -> str:
    """Top-down roof schematic: roof outline, dashed setback, panel grid, north arrow, kW badge (no external assets).
    Panels beyond the grid that fits inside the setback are drawn red (LAYOUT_TIGHT)."""
    lay = roof_layout(roof_sqft, cfg)
    pad = 26
    scale = (width - 2 * pad) / lay["w_ft"]
    rw, rh = lay["w_ft"] * scale, lay["h_ft"] * scale
    height = int(rh + 2 * pad + 20)
    sb = lay["setback_ft"] * scale
    mw, mh, gap = lay["mw"] * scale, lay["mh"] * scale, GAP_FT * scale
    cols = max(1, lay["cols"])
    n = int(option["panels"])
    cells = []
    for i in range(n):
        r, c = divmod(i, cols)
        cls = "pv over" if i >= lay["capacity"] else "pv"
        x = pad + sb + c * (mw + gap)
        y = pad + sb + r * (mh + gap)
        cells.append(f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" width="{mw:.1f}" height="{mh:.1f}" rx="1.5"/>')
    badge = f"{option['kw']:.2f} kW · {n} × {option['module_wp']} Wp"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {max(height, int(pad + sb + ((n - 1) // cols + 1) * (mh + gap) + pad + 20))}" '
        f'role="img" aria-label="Roof layout: {badge}" class="roof-svg">'
        f'<rect class="roof" x="{pad}" y="{pad}" width="{rw:.1f}" height="{rh:.1f}" rx="4"/>'
        f'<rect class="setback" x="{pad + sb:.1f}" y="{pad + sb:.1f}" width="{max(rw - 2 * sb, 0):.1f}" height="{max(rh - 2 * sb, 0):.1f}"/>'
        + "".join(cells)
        + f'<g class="north" transform="translate({width - 18},{pad + 4})"><path d="M0 14 L6 0 L12 14 L6 10 Z"/>'
        f'<text x="6" y="26" text-anchor="middle">N</text></g>'
        f'<text class="badge" x="{pad}" y="{height - 6}">{badge} · roof {roof_sqft:.0f} sq ft, {lay["setback_ft"]:g} ft setback</text>'
        "</svg>"
    )


# ------------------------------------------------------------------------------------- SIE: equipment

def _almm_rows(root: Path) -> list[dict[str, str]]:
    p = root / "data" / "reference" / "almm_mock.csv"
    if not p.is_file():
        p = DEFAULT_ROOT / "data" / "reference" / "almm_mock.csv"
    with p.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _inverter_rows(root: Path) -> list[dict[str, str]]:
    p = root / "data" / "reference" / "inverters_mock.csv"
    if not p.is_file():
        p = DEFAULT_ROOT / "data" / "reference" / "inverters_mock.csv"
    with p.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pick_module(query: str, sie: SIE, root: Path, thresholds: dict[str, Any]) -> dict[str, Any]:
    """BGE-M3 + reranker against the mock ALMM list (DES-ALMM). No match -> installer's stock module, said so."""
    from surya.match import match_almm_model

    rows = _almm_rows(root)
    m = match_almm_model(query, rows, sie, thresholds, "design-module")
    ref = m.get("chosen")
    row = next((r for r in rows if r["ref_id"] == ref), None) if ref and m.get("decision") == "match" else None
    out = {
        "query": query,
        "decision": m.get("decision"),
        "score": round(float(m.get("confidence") or 0.0), 4),
        "explanation": m.get("explanation"),
        "rule_id": "DES-ALMM",
    }
    if row:
        out.update({"ref_id": row["ref_id"], "maker": row["maker"], "model_code": row["model_code"],
                    "wp": int(row["wp"]), "source": "almm_match"})
    return out


def pick_inverter(kw: float, sie: SIE, root: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    """Capacity filter (DC/AC ratio band), then the Qwen3 reranker orders the shortlist."""
    lo, hi = cfg.get("inverter_dc_ac_ratio", [0.85, 1.25])
    rows = [r for r in _inverter_rows(root) if lo <= kw / float(r["ac_kw"]) <= hi]
    if not rows:
        return {"decision": "no_match", "kw": kw, "explanation": f"No mock inverter fits {kw} kW DC."}
    phase = "single-phase" if kw <= 5 else "three-phase"
    query = f"on-grid {phase} string inverter for a {kw:.2f} kW rooftop solar plant"
    docs = [f"{r['maker']} {r['model_code']} {r['ac_kw']} kW {r['phase']}-phase on-grid inverter" for r in rows]
    try:
        scores = sie.rerank("reranker", query, docs)
    except (SIEReplayMissing, KeyError):
        scores = [0.0] * len(rows)
    ranked = sorted(zip(rows, scores, strict=True), key=lambda x: (-float(x[1]), abs(kw / float(x[0]["ac_kw"]) - 1)))
    best, score = ranked[0]
    return {"decision": "match", "ref_id": best["ref_id"], "maker": best["maker"], "model_code": best["model_code"],
            "ac_kw": float(best["ac_kw"]), "phase": best["phase"], "score": round(float(score), 4), "query": query,
            "shortlist": [r["ref_id"] for r, _ in ranked]}


# ----------------------------------------------------------------------------------------- SIE: quote

def _inr(v: float) -> str:
    v = round(v)
    s = str(abs(v))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return ("-" if v < 0 else "") + "Rs " + s


def _facts(opt: dict[str, Any], module: dict[str, Any], inverter: dict[str, Any]) -> list[str]:
    return [
        f"System size: {opt['kw']:.2f} kW ({opt['panels']} panels of {opt['module_wp']} Wp, {module.get('maker', '')} {module.get('model_code', '')}, ALMM-listed with DCR)",
        f"Inverter: {inverter.get('maker', '')} {inverter.get('model_code', '')} ({inverter.get('ac_kw', '')} kW)",
        f"Estimated cost: {_inr(opt['gross_cost_inr'])}",
        f"Central subsidy (CFA): {_inr(opt['cfa_inr'])}",
        f"Your cost after subsidy: {_inr(opt['net_cost_inr'])}",
        f"Monthly saving: about {_inr(opt['monthly_savings_inr'])}",
        f"Payback: about {opt['payback_years']} years",
    ]


def template_quote(opt: dict[str, Any], module: dict[str, Any], inverter: dict[str, Any], lang: str) -> str:
    """Deterministic quote text (used when the model is unavailable or changes a number)."""
    if lang == "hi":
        return (f"नमस्ते जी, आपके घर के लिए {opt['kw']:.2f} kW सोलर सिस्टम ({opt['panels']} पैनल) का अनुमान: "
                f"कुल लागत {_inr(opt['gross_cost_inr'])}, केंद्र सरकार की सब्सिडी {_inr(opt['cfa_inr'])}, "
                f"सब्सिडी के बाद आपकी लागत {_inr(opt['net_cost_inr'])}। हर महीने लगभग {_inr(opt['monthly_savings_inr'])} की बचत, "
                f"लगभग {opt['payback_years']} साल में लागत वसूल। यह अनुमान है, अंतिम कोटेशन साइट सर्वे के बाद। धन्यवाद")
    return (f"Hello ji, here is our estimate for a {opt['kw']:.2f} kW rooftop system ({opt['panels']} panels): "
            f"cost {_inr(opt['gross_cost_inr'])}, central subsidy {_inr(opt['cfa_inr'])}, your cost after subsidy "
            f"{_inr(opt['net_cost_inr'])}. You save about {_inr(opt['monthly_savings_inr'])} a month; payback in about "
            f"{opt['payback_years']} years. This is an estimate; the final quote follows a site survey. Thank you")


_NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUM_RE.findall(text)}


def quote_prompt(opt: dict[str, Any], module: dict[str, Any], inverter: dict[str, Any], lang: str) -> str:
    language = "Hindi (Devanagari script)" if lang == "hi" else "English"
    facts = "\n".join(f"{i}. {f}" for i, f in enumerate(_facts(opt, module, inverter), start=1))
    return (
        "You write short WhatsApp messages for a rooftop-solar installer's office in India.\n"
        f"Language: {language}\n"
        "Write one friendly message (max 70 words) giving the customer this estimate. Use ONLY these facts and "
        "copy every number exactly; add no other numbers, dates or promises. Say it is an estimate and the final "
        "quote follows a site survey. No names.\n"
        f"Facts:\n{facts}\n"
    )


def draft_quote(opt: dict[str, Any], module: dict[str, Any], inverter: dict[str, Any], sie: SIE) -> list[dict[str, Any]]:
    """Qwen3.8 drafts EN + HI; a number check keeps the design's figures; Qwen3Guard rates each text."""
    from surya.guard import normalize_guard
    from surya.replies import _clean_generation

    allowed = _numbers(" ".join(_facts(opt, module, inverter)) + " " + template_quote(opt, module, inverter, "en"))
    out = []
    for lang in ("en", "hi"):
        source, note = "llm", ""
        try:
            text = _clean_generation(sie.generate("llm", quote_prompt(opt, module, inverter, lang), max_new_tokens=220, temperature=0.2))
        except (SIEReplayMissing, KeyError):
            text = ""
        stray = sorted(_numbers(text) - allowed - {"1", "2", "3"}) if text else []
        if not text or stray or (lang == "hi" and not re.search(r"[ऀ-ॿ]", text)):
            note = f"model text replaced by template (numbers not in the design: {', '.join(stray)})" if stray else \
                "model text unavailable or in the wrong script; template used"
            text, source = template_quote(opt, module, inverter, lang), "template"
        try:
            verdict, cats = normalize_guard(sie.guard("guard", text))
        except (SIEReplayMissing, KeyError):
            verdict, cats = None, []
        out.append({
            "language": lang,
            "text": text,
            "source": source,
            "note": note,
            "guard": {"verdict": verdict or "unknown", "categories": cats},
            "status": "needs_installer_approval" if verdict == "safe" else "blocked",
            "sendable": False,  # a quote commits money: the installer approves it first (rules/safety.md)
        })
    return out


# ----------------------------------------------------------------------------------------- orchestration

def _validate(design: dict[str, Any], root: Path) -> None:
    p = root / "schemas" / "solar_design.schema.json"
    if not p.is_file():
        p = DEFAULT_ROOT / "schemas" / "solar_design.schema.json"
    Draft202012Validator(json.loads(p.read_text(encoding="utf-8"))).validate(design)


def _thresholds(root: Path) -> dict[str, Any]:
    p = root / "config" / "thresholds.yaml"
    if not p.is_file():
        p = DEFAULT_ROOT / "config" / "thresholds.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def build_design(
    inputs: dict[str, Any],
    *,
    root: Path | None = None,
    sie: SIE | None = None,
    module_query: str | None = None,
    case_id: str | None = None,
    bill_fields: dict[str, Any] | None = None,
    with_quote: bool = True,
) -> dict[str, Any]:
    """Full design record (schemas/solar_design.schema.json)."""
    base = root or DEFAULT_ROOT
    cfg = load_sizing(base)
    sie = sie or SIE(case_id=case_id or "-", stage="design")
    inputs = dict(inputs)
    inputs.setdefault("tariff_inr_per_kwh", cfg["default_tariff_inr_per_kwh"])
    query = module_query or cfg["default_module_query"]
    module = pick_module(query, sie, base, _thresholds(base))
    if module.get("ref_id") is None:
        fb = cfg["default_module_query"]
        alt = pick_module(fb, sie, base, _thresholds(base)) if fb != query else module
        module = {**(alt if alt.get("ref_id") else {**alt, **FALLBACK_MODULE, "source": "fallback"}),
                  "replaced_query": query, "replaced_decision": module.get("decision"),
                  "replaced_explanation": module.get("explanation")}
    options = size_options(inputs, int(module["wp"]), cfg)
    rec = recommend(options)
    for o in options:
        o["inverter"] = pick_inverter(o["kw"], sie, base, cfg)
        o["svg"] = roof_svg(o, float(inputs["roof_sqft"]), cfg)
    chosen = next(o for o in options if o["option_id"] == rec)
    quote = draft_quote(chosen, module, chosen["inverter"], sie) if with_quote else []
    design = {
        "design_id": f"{case_id or 'standalone'}-design",
        "case_id": case_id,
        "mock": True,
        "estimate_only": True,
        "inputs": inputs,
        "bill_fields": bill_fields or {},
        "module": module,
        "options": options,
        "recommended": rec,
        "quote": quote,
        "assumptions": {k: cfg[k] for k in ("generation_kwh_per_kw_day", "roof_sqft_per_kw", "roof_safe_fraction",
                                            "lifetime_years", "export_credit_inr_per_kwh", "co2_kg_per_kwh",
                                            "load_auto_enhance_up_to_kw")}
        | {"cfa": cfg["cfa"], "benchmark_cost_inr_per_kw": cfg["benchmark_cost_inr_per_kw"]},
        "rules": [{"rule_id": r["id"], "what": r["what"], "source_url": r["source_url"], "official": r["official"],
                   "confidence": r["confidence"]} for r in design_rules(base)],
    }
    _validate(design, base)
    return design


def case_inputs(case_id: str, root: Path | None = None) -> tuple[dict[str, Any], dict[str, Any], str | None]:
    """Design inputs for a case: bill fields read by SIE (fields.json) + the customer-stated brief."""
    base = root or DEFAULT_ROOT
    briefs_p = base / "data" / "design" / "briefs.yaml"
    if not briefs_p.is_file():
        briefs_p = DEFAULT_ROOT / "data" / "design" / "briefs.yaml"
    brief = (yaml.safe_load(briefs_p.read_text(encoding="utf-8")) or {}).get(case_id)
    if not brief:
        raise KeyError(f"No design brief for {case_id} in data/design/briefs.yaml")
    fields_p = base / "runs" / case_id / "fields.json"
    if not fields_p.is_file():
        raise FileNotFoundError(f"{fields_p} missing: run `surya run {case_id}` first (bill fields come from SIE OCR).")
    records = json.loads(fields_p.read_text(encoding="utf-8"))
    bill = next((r for r in records if r.get("doc_type") == "bill"), {})
    bf = {k: (v or {}).get("normalized") for k, v in (bill.get("fields") or {}).items()}
    bill_fields = {k: bf.get(k) for k in ("category", "sanctioned_load_kw", "avg_monthly_units") if bf.get(k) is not None}
    bill_fields["item_id"] = bill.get("item_id")
    raw = yaml.safe_load((base / "data" / "cases" / case_id / "case.yaml").read_text(encoding="utf-8")) or {}
    district = ((raw.get("truth") or {}).get("site") or {}).get("district")
    inputs = {
        "monthly_kwh": float(bill_fields.get("avg_monthly_units") or brief["monthly_kwh"]),
        "roof_sqft": float(brief["roof_sqft"]),
        "sanctioned_load_kw": float(bill_fields["sanctioned_load_kw"]) if bill_fields.get("sanctioned_load_kw") else None,
        "tariff_inr_per_kwh": float(brief["tariff_inr_per_kwh"]),
        "city": district,
        "source": {"monthly_kwh": "bill" if bill_fields.get("avg_monthly_units") else "customer_stated",
                   "roof_sqft": "customer_stated", "tariff_inr_per_kwh": "customer_stated",
                   "sanctioned_load_kw": "bill_sie_extraction" if bill_fields.get("sanctioned_load_kw") else "missing"},
    }
    if inputs["sanctioned_load_kw"] is None:
        inputs.pop("sanctioned_load_kw")
    # Module query: the module the case's own documents name (DCR / crew text), else the installer's stock module.
    module_q = None
    for r in records:
        f = r.get("fields") or {}
        make = (f.get("module_make") or {}).get("normalized") or (f.get("module_make") or {}).get("value")
        model = (f.get("module_model") or {}).get("normalized") or (f.get("module_model") or {}).get("value")
        if make and model:
            module_q = f"{make} {model}"
            break
    return inputs, bill_fields, module_q


def design_case(case_id: str, *, root: Path | None = None, sie: SIE | None = None) -> dict[str, Any]:
    """Design for a case; writes runs/<case_id>/design.json."""
    base = root or DEFAULT_ROOT
    inputs, bill_fields, module_q = case_inputs(case_id, base)
    sie = sie or SIE(case_id=case_id, stage="design")
    design = build_design(inputs, root=base, sie=sie, module_query=module_q, case_id=case_id, bill_fields=bill_fields)
    out = base / "runs" / case_id / "design.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(design, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return design
