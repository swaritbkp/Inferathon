"""T21 ablations (docs/sie-model-map.md): each compares the shipped configuration with one alternative.

Runs on whatever SIE mode is active. In replay, an alternative whose model calls were never recorded is
reported as `pending_live` (never estimated or invented); record it with SIE_MODE=record, then re-run.
Calls are logged under runs/ablation/ so they never mix with a case's own cost.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, SIEReplayMissing

ABLATIONS = ("crop_ocr", "dual_detector", "rerank", "asr_translate", "frontier_polish")


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []


def _spec(root: Path, cid: str) -> dict[str, Any]:
    return yaml.safe_load((root / "data" / "cases" / cid / "case.yaml").read_text(encoding="utf-8")) or {}


def _thresholds(root: Path) -> dict[str, Any]:
    p = root / "config" / "thresholds.yaml"
    if not p.is_file():
        p = DEFAULT_ROOT / "config" / "thresholds.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def _items_by_make(root: Path, cid: str, make: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    items = _load(root / "runs" / cid / "items.json")
    specs = _spec(root, cid).get("items", [])
    return [(it, specs[i]) for i, it in enumerate(items) if i < len(specs) and specs[i].get("make") == make]


def _rate(ok: int, n: int) -> dict[str, Any]:
    return {"correct": ok, "total": n, "rate": round(ok / n, 4) if n else None}


def _result(name: str, metric: str, baseline_label: str, baseline: dict[str, Any], variant_label: str,
            variant: dict[str, Any] | None, missing: int, note: str = "") -> dict[str, Any]:
    status = "measured" if variant is not None and missing == 0 else ("partial" if variant else "pending_live")
    return {"name": name, "metric": metric, "baseline_label": baseline_label, "baseline": baseline,
            "variant_label": variant_label, "variant": variant, "status": status,
            "unrecorded_calls": missing, "note": note}


def ablate_crop_ocr(cases: list[str], root: Path, sie: SIE) -> dict[str, Any]:
    from surya.photo_check import _SERIAL_LABELED_RE, _extract_token

    base_ok = var_ok = n = missing = 0
    for cid in cases:
        truth = _spec(root, cid).get("truth", {}).get("plant", {}).get("inverter_serial")
        photos = {p["item_id"]: p for p in _load(root / "runs" / cid / "photo_checks.json")}
        for it, _ in _items_by_make(root, cid, "inverter_label"):
            n += 1
            base_ok += int(((photos.get(it["item_id"]) or {}).get("serial") or {}).get("value") == truth)
            whole = root / "data" / "cases" / cid / "whatsapp" / it["path"]
            try:
                read = sie.ocr("ocr", str(whole))
            except SIEReplayMissing:
                missing += 1
                continue
            var_ok += int(_extract_token(str(read.get("text") or ""), _SERIAL_LABELED_RE) == truth)
    variant = _rate(var_ok, n - missing) if n - missing > 0 else None
    return _result("crop_ocr", "inverter serial exact read", "crop-then-OCR (shipped)", _rate(base_ok, n),
                   "whole-photo OCR", variant, missing)


def ablate_dual_detector(cases: list[str], root: Path, sie: SIE) -> dict[str, Any]:
    from surya.photo_check import _filter_boxes

    box_min = float(_thresholds(root).get("detector_box_min", 0.35))
    one_ok = dual_ok = dual_ask = n = missing = 0
    for cid in cases:
        spec = _spec(root, cid)
        for it, ispec in _items_by_make(root, cid, "array_photo"):
            want = ispec.get("visible_count", spec.get("truth", {}).get("plant", {}).get("module_count"))
            img = root / "data" / "cases" / cid / "whatsapp" / it["path"]
            n += 1
            dino = len(_filter_boxes(sie.detect("detector", str(img), ["solar panel"]), box_min))
            one_ok += int(dino == want)
            try:
                owl = len(_filter_boxes(sie.detect("detector_alt", str(img), ["solar panel"]), box_min))
            except SIEReplayMissing:
                missing += 1
                continue
            if owl == dino:
                dual_ok += int(dino == want)
            else:
                dual_ask += 1  # disagreement -> ask the crew instead of guessing a count
    measured = n - missing
    variant = {**_rate(dual_ok, measured), "asked": dual_ask} if measured > 0 else None
    return _result("dual_detector", "module count accuracy", "Grounding DINO only", _rate(one_ok, n),
                   "DINO + OWLv2 agreement (disagree -> ask)", variant, missing)


def ablate_rerank(cases: list[str], root: Path, sie: SIE) -> dict[str, Any]:
    from surya.match import _load_almm_csv, _parse_module_query, _rank_almm_candidates

    rows = _load_almm_csv(root)
    makers = {r["maker"].upper() for r in rows}
    cache: dict[str, list[float]] = {}
    emb_ok = rr_ok = n = missing = 0
    for cid in cases:
        truth = _spec(root, cid).get("truth", {}).get("plant", {}).get("almm_ref")
        if not truth:
            continue  # top-1 is only defined when the module is on the list
        for m in _load(root / "runs" / cid / "matches.json"):
            if m.get("kind") != "almm_model" or not m.get("query"):
                continue
            n += 1
            q_attrs = _parse_module_query(m["query"], makers)
            try:
                top20, scores, used = _rank_almm_candidates(m["query"], rows, sie, cache, q_attrs, False)
            except SIEReplayMissing:
                missing += 1
                continue
            emb_ok += int(top20[0][1]["ref_id"] == truth)
            best = max(range(len(top20)), key=lambda i: scores[i])
            rr_ok += int(used and top20[best][1]["ref_id"] == truth)
    measured = n - missing
    base = _rate(rr_ok, measured) if measured else None
    variant = _rate(emb_ok, measured) if measured else None
    res = _result("rerank", "ALMM top-1 (module on list)", "bge-m3 top-20 -> qwen3-reranker (shipped)",
                  base or _rate(0, 0), "bge-m3 embedding only", variant, missing,
                  "Shipped decision also applies wattage/cell/maker/model-code hard checks; this isolates ranking.")
    return res


def ablate_asr_translate(cases: list[str], root: Path, sie: SIE) -> dict[str, Any]:
    from surya.voice import _translate_and_extract

    class _AltTranslator:
        def __init__(self, inner: SIE) -> None:
            self.inner = inner

        def translate(self, key: str, text: str, target: str) -> Any:
            return self.inner.translate("translator_alt", text, target)

        def extract(self, *a: Any, **k: Any) -> Any:
            return self.inner.extract(*a, **k)

    base_ok = var_ok = n = missing = 0
    for cid in cases:
        want = _spec(root, cid).get("truth", {}).get("plant", {}).get("module_count")
        for v in _load(root / "runs" / cid / "voice_notes.json"):
            if v.get("route") != "translate":
                continue
            n += 1
            got = ((v.get("fields") or {}).get("module_count") or {}).get("normalized")
            base_ok += int(got == want)
            try:
                alt = _translate_and_extract(v, _AltTranslator(sie), "gliner2")  # type: ignore[arg-type]
            except SIEReplayMissing:
                missing += 1
                continue
            var_ok += int(((alt.get("fields") or {}).get("module_count") or {}).get("normalized") == want)
    measured = n - missing
    variant = _rate(var_ok, measured) if measured else None
    return _result("asr_translate", "Hindi voice-note module_count", "Whisper -> MADLAD-400 (shipped, D-008)",
                   _rate(base_ok, n), "Whisper -> Hy-MT2", variant, missing)


def ablate_frontier_polish(cases: list[str], root: Path) -> dict[str, Any]:
    lang_ok = n = safe = 0
    for cid in cases:
        for d in _load(root / "runs" / cid / "drafts.json"):
            n += 1
            safe += int(bool(d.get("sendable")))
            lang_ok += int("MSG-LANGUAGE" not in ((d.get("guard") or {}).get("rule_blocks") or []))
    base = {**_rate(lang_ok, n), "guard_pass": _rate(safe, n)}
    res = _result("frontier_polish", "reply language correct / guard pass", "SIE-only (qwen3.8-27b)", base,
                  "optional frontier-LLM polish", None, 0,
                  "Not built: no llm_client.py. SIE-only replies already meet the targets, so SIE-only is kept.")
    res["status"] = "not_run"
    return res


def run_ablations(cases: list[str], *, root: Path | None = None) -> list[dict[str, Any]]:
    base = root or DEFAULT_ROOT
    sie = SIE(case_id="ablation", stage="ablation")
    return [
        ablate_crop_ocr(cases, base, sie),
        ablate_dual_detector(cases, base, sie),
        ablate_rerank(cases, base, sie),
        ablate_asr_translate(cases, base, sie),
        ablate_frontier_polish(cases, base),
    ]


def _fmt(r: dict[str, Any] | None) -> str:
    if not r or not r.get("total"):
        return "[LIVE SIE RUN PENDING]"
    extra = f", asked {r['asked']}" if "asked" in r else ""
    return f"{r['correct']}/{r['total']} ({100 * r['rate']:.0f}%){extra}"


def ablations_markdown(results: list[dict[str, Any]]) -> str:
    lines = ["| Ablation | Metric | Shipped | Alternative | Status |", "|---|---|---|---|---|"]
    for r in results:
        status = r["status"] + (f" ({r['unrecorded_calls']} unrecorded calls)" if r["unrecorded_calls"] else "")
        alt = "not built (SIE-only kept)" if r["status"] == "not_run" else _fmt(r["variant"])
        lines.append(f"| {r['name']} | {r['metric']} | {r['baseline_label']}: {_fmt(r['baseline'])} | "
                     f"{r['variant_label']}: {alt} | {status} |")
    return "\n".join(lines)
