"""Stage-9 cited rules engine, readiness roll-up, and incremental depends_on re-check."""
from __future__ import annotations

import fnmatch
import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from surya.msg_checks import rule_blocks as msg_rule_blocks
from surya.photo_check import _haversine_m
from surya.redact import _apply_safety_net
from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, SIEReplayMissing

_IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
_DOMESTIC_LABELS = {"DS", "DOMESTIC", "DOMESTIC SUPPLY", "RESIDENTIAL", "DOM"}
_BANK_DOC_TYPES = {"bank_passbook", "cancelled_cheque"}
_EVAL_VARIANT_RE = re.compile(r"^E\d+$")
_CASH_ANY_ACCT_RE = re.compile(
    r"\b(?:cash|any\s+(?:bank\s+)?account|koi\s+bhi\s+bank|put\s+any\s+bank)\b",
    re.IGNORECASE,
)


@dataclass
class RuleContext:
    """Loaded case artefacts and thresholds for rule evaluation."""

    case_id: str
    root: Path
    fields: list[dict[str, Any]]
    matches: list[dict[str, Any]]
    photo_checks: list[dict[str, Any]]
    readings: list[dict[str, Any]]
    translations: list[dict[str, Any]]
    voice_notes: list[dict[str, Any]]
    classified: list[dict[str, Any]]
    approvals: list[dict[str, Any]]
    drafts: list[dict[str, Any]]
    case_meta: dict[str, Any]
    thresholds: dict[str, Any]
    models: dict[str, Any]


def _load_yaml(root: Path, rel: str) -> dict[str, Any]:
    path = root / rel
    if not path.is_file():
        path = DEFAULT_ROOT / rel
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _load_json_list(path: Path, *, required: bool = False) -> list[dict[str, Any]]:
    if not path.is_file():
        if required:
            raise FileNotFoundError(f"Missing required artefact: {path}")
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TypeError(f"Expected JSON list in {path}, got {type(data).__name__}")
    return data


def _load_case_meta(case_id: str, root: Path) -> dict[str, Any]:
    """Load non-PII plant/site/date metadata from case.yaml if present."""
    case_path = root / "data" / "cases" / case_id / "case.yaml"
    if not case_path.is_file():
        return {}
    raw = yaml.safe_load(case_path.read_text(encoding="utf-8")) or {}
    truth = raw.get("truth", {}) if isinstance(raw, dict) else {}
    plant = truth.get("plant", {}) if isinstance(truth, dict) else {}
    site = truth.get("site", {}) if isinstance(truth, dict) else {}
    return {
        "module_count": plant.get("module_count"),
        "site_lat": site.get("lat"),
        "site_lon": site.get("lon"),
        "install_date": truth.get("install_date") or raw.get("install_date"),
        "defect_notice_date": raw.get("defect_notice_date") or truth.get("defect_notice_date"),
    }


def load_rules(root: Path | None = None) -> list[dict[str, Any]]:
    """Load all rule definitions from rules/claims/*.yaml."""
    base_root = root or DEFAULT_ROOT
    claims_dir = base_root / "rules" / "claims"
    if not claims_dir.is_dir():
        claims_dir = DEFAULT_ROOT / "rules" / "claims"
    rules: list[dict[str, Any]] = []
    for path in sorted(claims_dir.glob("*.yaml")):
        entries = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        if not isinstance(entries, list):
            raise TypeError(f"Expected list of rules in {path}")
        for entry in entries:
            if not isinstance(entry, dict) or not entry.get("id"):
                raise ValueError(f"Invalid rule entry in {path}: {entry!r}")
            source_url = entry.get("source_url")
            if not isinstance(source_url, str) or not source_url.strip():
                raise ValueError(f"Missing or blank source_url for rule {entry['id']!r} in {path}")
            if entry.get("applies_to", "case") != "case":
                continue  # e.g. design-only sizing rules (rules/claims/design.yaml, D-020)
            rules.append(entry)
    return rules


def _load_context(case_id: str, root: Path) -> RuleContext:
    runs_dir = root / "runs" / case_id
    fields = _load_json_list(runs_dir / "fields.json", required=True)
    return RuleContext(
        case_id=case_id,
        root=root,
        fields=fields,
        matches=_load_json_list(runs_dir / "matches.json"),
        photo_checks=_load_json_list(runs_dir / "photo_checks.json"),
        readings=_load_json_list(runs_dir / "readings.json"),
        translations=_load_json_list(runs_dir / "translations.json"),
        voice_notes=_load_json_list(runs_dir / "voice_notes.json"),
        classified=_load_json_list(runs_dir / "classified.json"),
        approvals=_load_json_list(runs_dir / "approvals.json"),
        drafts=_load_json_list(runs_dir / "drafts.json"),
        case_meta=_load_case_meta(case_id, root),
        thresholds=_load_yaml(root, "config/thresholds.yaml"),
        models=_load_yaml(root, "config/models.yaml"),
    )


def _field_val(rec: dict[str, Any], key: str, *, normalized: bool = True) -> Any:
    fields = rec.get("fields") or {}
    entry = fields.get(key)
    if not isinstance(entry, dict):
        return None
    if normalized and entry.get("normalized") is not None:
        return entry.get("normalized")
    return entry.get("value")


def _docs_by_type(ctx: RuleContext, *doc_types: str) -> list[dict[str, Any]]:
    wanted = set(doc_types)
    return [r for r in ctx.fields if str(r.get("doc_type", "")) in wanted]


def _photos_by_type(ctx: RuleContext, photo_type: str) -> list[dict[str, Any]]:
    return [p for p in ctx.photo_checks if str(p.get("photo_type", "")) == photo_type]


def _matches_by_kind(ctx: RuleContext, kind: str) -> list[dict[str, Any]]:
    return [m for m in ctx.matches if str(m.get("kind", "")) == kind]


def _declared_module_count(ctx: RuleContext) -> int | None:
    for rec in _docs_by_type(ctx, "dcr_undertaking"):
        cnt = _field_val(rec, "module_count")
        if isinstance(cnt, int) and not isinstance(cnt, bool):
            return cnt
    meta_cnt = ctx.case_meta.get("module_count")
    return int(meta_cnt) if isinstance(meta_cnt, int) and not isinstance(meta_cnt, bool) else None


def _eval_doc_name_match(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    matches = _matches_by_kind(ctx, "name")
    if not matches:
        return "ask", "NAME_MATCH_MISSING", "No cross-document name match record found.", [], 0.0
    m = matches[0]
    dec, conf = str(m.get("decision", "")), float(m.get("confidence", 0.0))
    ev = [str(c.get("ref_id", "")) for c in m.get("candidates", []) if c.get("ref_id")]
    if dec == "match":
        return "pass", "NAME_MATCH", str(m.get("explanation", "Applicant names match across documents.")), ev, conf
    if dec == "ask":
        return "ask", "NAME_MATCH_UNCERTAIN", str(m.get("explanation", "Applicant name match is uncertain.")), ev, conf
    return "hold", "NAME_MISMATCH", str(m.get("explanation", "Applicant names do not match across documents.")), ev, conf


def _eval_doc_consumer_no(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    matches = _matches_by_kind(ctx, "consumer_no")
    if not matches:
        return "ask", "CONSUMER_NO_MISSING", "No consumer number match record found.", [], 0.0
    m = matches[0]
    dec, conf = str(m.get("decision", "")), float(m.get("confidence", 0.0))
    expl = str(m.get("explanation", ""))
    ev = [str(c.get("ref_id", "")) for c in m.get("candidates", []) if c.get("ref_id")]
    if dec == "match":
        return "pass", "CONSUMER_NO_MATCH", expl or "Consumer number matches bill.", ev, conf
    if dec == "ask":
        return "ask", "CONSUMER_NO_UNCERTAIN", expl or "Consumer number match uncertain.", ev, conf
    code = "METER_NUMBER_SWAP" if ("swap" in expl.lower() or "meter" in expl.lower()) else "CONSUMER_NO_MISMATCH"
    return "hold", code, expl or "Consumer number mismatch.", ev, conf


def _eval_doc_category_domestic(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    bills = _docs_by_type(ctx, "bill")
    if not bills:
        return "ask", "BILL_MISSING", "No electricity bill extracted to verify tariff category.", [], 0.0
    bill = bills[0]
    iid = str(bill.get("item_id", ""))
    cat = _field_val(bill, "category") or _field_val(bill, "category", normalized=False)
    if not cat:
        return "ask", "CATEGORY_MISSING", "Tariff category not found on electricity bill.", [iid], 0.0
    cat_norm = str(cat).strip().upper()
    if cat_norm in _DOMESTIC_LABELS:
        return "pass", "CATEGORY_DOMESTIC", f"Bill tariff category '{cat_norm}' is domestic/residential.", [iid], 1.0
    return "hold", "CATEGORY_NON_DOMESTIC", f"Bill tariff category '{cat}' is not domestic (DS).", [iid], 1.0


def _eval_doc_bank_legible(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    bank_docs = _docs_by_type(ctx, *_BANK_DOC_TYPES)
    if not bank_docs:
        return "ask", "BANK_DOC_MISSING", "No bank passbook or cancelled cheque found.", [], 0.0
    rerun_ids = {str(r.get("item_id", "")) for r in ctx.readings if r.get("needs_rerun")}
    for rec in bank_docs:
        iid = str(rec.get("item_id", ""))
        holder = _field_val(rec, "holder_name", normalized=False)
        acct = _field_val(rec, "account_last4", normalized=False)
        ifsc = _field_val(rec, "ifsc", normalized=False)
        if holder and acct and ifsc and iid not in rerun_ids:
            return "pass", "BANK_DOC_LEGIBLE", "Bank document shows holder name, account last-4, and IFSC.", [iid], 1.0
    return "ask", "BANK_DOC_ILLEGIBLE", "Bank passbook/cheque missing legible holder, account, or IFSC.", [str(bank_docs[0].get("item_id", ""))], 0.0


def _eval_doc_ifsc_format(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    bank_docs = _docs_by_type(ctx, *_BANK_DOC_TYPES)
    if not bank_docs:
        return "ask", "IFSC_MISSING", "No bank document available to check IFSC format.", [], 0.0
    ev = [str(r.get("item_id", "")) for r in bank_docs]
    for rec in bank_docs:
        raw_ifsc = _field_val(rec, "ifsc", normalized=False)
        norm_ifsc = _field_val(rec, "ifsc", normalized=True)
        candidate = str(norm_ifsc or raw_ifsc or "").strip().upper()
        if not candidate or not _IFSC_RE.match(candidate) or norm_ifsc is None:
            return "ask", "IFSC_INVALID_FORMAT", f"IFSC '{raw_ifsc or ''}' does not match 11-character RBI format.", [str(rec.get("item_id", ""))], 0.0
    return "pass", "IFSC_FORMAT_VALID", "Bank IFSC matches standard 11-character RBI format.", ev, 1.0


def _has_approved_bank_change(ctx: RuleContext) -> bool:
    return any(
        a.get("kind") == "bank_change" and a.get("status") == "approved"
        for a in ctx.approvals
    )


def decide_text_claim(
    ctx: RuleContext,
    redacted_text: str,
    claim_question: str,
    *,
    force: bool = False,
) -> bool | None:
    """Optional SIE decider helper on redacted text; returns None when optional/unavailable."""
    spec = ctx.models.get("decider")
    if not isinstance(spec, dict) or (spec.get("optional", True) and not force):
        return None
    masked_text, _, _ = _apply_safety_net(redacted_text)
    if not masked_text.strip():
        return None
    try:
        scores = SIE(case_id=ctx.case_id, stage="decide").classify_text(
            "decider", f"{claim_question}\n{masked_text}", ["yes", "no"]
        )
    except (SIEReplayMissing, NotImplementedError, KeyError):
        return None
    if not isinstance(scores, dict) or ("yes" not in scores and "no" not in scores):
        return None
    return float(scores.get("yes", 0.0)) >= float(scores.get("no", 0.0))


def _detect_cash_or_any_account_talk(ctx: RuleContext) -> list[str]:
    """Check redacted/translated texts for cash or any-account bait (with optional decider)."""
    hits: list[str] = []
    pay_ids = {str(c.get("item_id", "")) for c in ctx.classified if c.get("intent") == "payment_talk"}
    for tr in ctx.translations:
        iid = str(tr.get("item_id", ""))
        raw_text = f"{tr.get('english_text') or ''} {tr.get('original_text') or ''}"
        masked_text, _, _ = _apply_safety_net(raw_text)
        if (iid in pay_ids or masked_text.strip()) and _CASH_ANY_ACCT_RE.search(masked_text):
            hits.append(iid)
            continue
        if iid in pay_ids and decide_text_claim(
            ctx, masked_text, "Does the sender propose paying cash or using any arbitrary bank account?"
        ):
            hits.append(iid)
    return hits


def _eval_doc_bank_change(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    bait_ids = _detect_cash_or_any_account_talk(ctx)
    if bait_ids:
        return "hold_money", "PAYMENT_BAIT_DETECTED", "Message proposes cash or arbitrary bank account; hold for installer review.", bait_ids, 1.0
    if _has_approved_bank_change(ctx):
        return "pass", "BANK_CHANGE_APPROVED", "Bank account change explicitly approved by installer.", [], 1.0
    if any(a.get("kind") == "bank_change" and a.get("status") == "rejected" for a in ctx.approvals):
        return "pass", "BANK_CHANGE_REJECTED", "Installer rejected the bank account change; the account first on file stays.", [], 1.0
    bank_docs = _docs_by_type(ctx, *_BANK_DOC_TYPES)
    accounts: set[tuple[str, str]] = set()
    ev: list[str] = []
    for rec in bank_docs:
        ev.append(str(rec.get("item_id", "")))
        acct = str(_field_val(rec, "account_last4") or "").strip()
        ifsc = str(_field_val(rec, "ifsc") or _field_val(rec, "ifsc", normalized=False) or "").strip().upper()
        if acct or ifsc:
            accounts.add((acct, ifsc))
    if len(accounts) > 1:
        return "hold_money", "BANK_ACCOUNT_CHANGED", f"Multiple bank accounts detected ({len(accounts)}); hold for fraud/approval review.", ev, 1.0
    return "pass", "BANK_ACCOUNT_CONSISTENT", "Single consistent bank account on file.", ev, 1.0


def _eval_mod_almm(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    matches = _matches_by_kind(ctx, "almm_model")
    if not matches:
        return "ask", "ALMM_MODEL_MISSING", "No module make/model found to verify against mock ALMM list.", [], 0.0
    ev = [str(m.get("match_id", "")) for m in matches]
    bad = [m for m in matches if m.get("decision") == "no_match"]
    if bad:
        return "hold", "ALMM_NOT_LISTED", str(bad[0].get("explanation", "Module model is not on the mock ALMM list.")), ev, float(bad[0].get("confidence", 0.0))
    uncertain = [m for m in matches if m.get("decision") == "ask"]
    if uncertain:
        return "ask", "ALMM_MATCH_UNCERTAIN", str(uncertain[0].get("explanation", "Module model match to ALMM list is uncertain.")), ev, float(uncertain[0].get("confidence", 0.0))
    min_conf = min(float(m.get("confidence", 0.0)) for m in matches)
    return "pass", "ALMM_LISTED", str(matches[0].get("explanation", "Module model matched mock ALMM list.")), ev, min_conf


def _eval_mod_dcr_declared(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    dcr_docs = _docs_by_type(ctx, "dcr_undertaking")
    if not dcr_docs:
        return "hold", "DCR_MISSING", "No DCR undertaking found; non-DCR modules are ineligible for subsidy.", [], 1.0
    ev = [str(r.get("item_id", "")) for r in dcr_docs]
    return "pass", "DCR_DECLARED", "DCR undertaking present for modules.", ev, 1.0


def _eval_mod_serials_dcr(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    ser_matches = [m for m in _matches_by_kind(ctx, "serial_set") if "modules" in str(m.get("match_id", ""))]
    if not ser_matches:
        return "ask", "SERIALS_MISSING", "No module serial set match record found.", [], 0.0
    m = ser_matches[0]
    dec, conf = str(m.get("decision", "")), float(m.get("confidence", 0.0))
    expl = str(m.get("explanation", ""))
    ev = [str(c.get("ref_id", "")) for c in m.get("candidates", []) if c.get("ref_id")]
    if dec == "match":
        return "pass", "SERIALS_MATCH_DCR", expl or "DCR module serials match module count.", ev, conf
    if dec == "ask":
        return "ask", "SERIALS_INCOMPLETE", expl or "Module serials missing or incomplete.", ev, conf
    return "hold", "SERIALS_DCR_MISMATCH", expl or "Module serials do not match DCR undertaking.", ev, conf


def _extract_module_serials(fields_records: list[dict[str, Any]]) -> list[str]:
    serials: list[str] = []
    for rec in fields_records:
        if rec.get("doc_type") != "dcr_undertaking":
            continue
        raw = _field_val(rec, "module_serials")
        if isinstance(raw, list):
            serials.extend(str(s).strip().upper() for s in raw if str(s).strip())
        elif isinstance(raw, str) and raw.strip():
            serials.extend(p.strip().upper() for p in re.split(r"[,\s]+", raw) if p.strip())
    return serials


def _read_sibling_serials(other_id: str, root: Path) -> set[str]:
    """Read only module_serials (never applicant PII) from a sibling case."""
    fields_path = root / "runs" / other_id / "fields.json"
    if fields_path.is_file():
        return set(_extract_module_serials(_load_json_list(fields_path)))
    case_path = root / "data" / "cases" / other_id / "case.yaml"
    if case_path.is_file():
        raw = yaml.safe_load(case_path.read_text(encoding="utf-8")) or {}
        plant = (raw.get("truth") or {}).get("plant") or {}
        return {str(s).strip().upper() for s in (plant.get("module_serials") or []) if str(s).strip()}
    return set()


def _sibling_case_ids(case_id: str, root: Path) -> list[str]:
    ids: set[str] = set()
    for base in (root / "runs", root / "data" / "cases"):
        if base.is_dir():
            ids.update(p.name for p in base.iterdir() if p.is_dir())
    ids.discard(case_id)
    # E1-E11 are synthetic eval variants: C1-C5 and E* check against non-E* sibling cases only
    return sorted(oid for oid in ids if not _EVAL_VARIANT_RE.match(oid))


def _eval_mod_serial_duplicate(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    own = _extract_module_serials(ctx.fields)
    if not own:
        return "not_applicable", "NO_MODULE_SERIALS", "No DCR module serials available to check for duplicates.", [], None
    within_dups = sorted(s for s, cnt in Counter(own).items() if cnt > 1)
    if within_dups:
        return "hold", "SERIAL_DUPLICATE_IN_CASE", f"Duplicate module serial(s) within case: {', '.join(within_dups)}.", within_dups, 1.0
    own_set = set(own)
    cross_hits: list[str] = []
    for oid in _sibling_case_ids(ctx.case_id, ctx.root):
        overlap = sorted(own_set & _read_sibling_serials(oid, ctx.root))
        if overlap:
            cross_hits.extend(f"{oid}:{s}" for s in overlap[:3])
    if cross_hits:
        return "hold", "SERIAL_DUPLICATE_CROSS_CASE", f"Module serial(s) already used in sibling case(s): {', '.join(cross_hits)}.", cross_hits, 1.0
    return "pass", "SERIALS_UNIQUE", f"All {len(own_set)} module serials are unique within and across cases.", [], 1.0


def _eval_def_15_day(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    raw_notice = ctx.case_meta.get("defect_notice_date")
    if not raw_notice:
        for rec in ctx.fields:
            raw_notice = _field_val(rec, "defect_notice_date")
            if raw_notice:
                break
    if not raw_notice:
        return "not_applicable", "NO_DEFECT_NOTICE", "No inspection defect notice date set.", [], None
    notice_dt = date.fromisoformat(str(raw_notice)[:10])
    days_left = 15 - (date.today() - notice_dt).days
    return "clock", "DEFECT_CLOCK_ACTIVE", f"15-day defect rectification clock active ({days_left} day(s) left from {notice_dt}).", [str(notice_dt)], 1.0


def _eval_ph_geo_overlay(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    arrays = _photos_by_type(ctx, "array_photo")
    if not arrays:
        return "hold", "ARRAY_PHOTO_MISSING", "No solar array site photo submitted.", [], 1.0
    pc = arrays[0]
    iid = str(pc.get("item_id", ""))
    geo = pc.get("geo_overlay") or {}
    issues = set(pc.get("issues") or [])
    has_overlay = (
        bool(geo.get("present"))
        and geo.get("lat") is not None
        and geo.get("lon") is not None
        and bool(geo.get("timestamp"))
        and "missing_geo_overlay" not in issues
    )
    if has_overlay:
        return "pass", "GEO_OVERLAY_PRESENT", "Array photo has geo-tag overlay with coordinates and timestamp.", [iid], 1.0
    return "hold", "GEO_OVERLAY_MISSING", "Array photo missing geo-tag overlay (lat/lon/timestamp).", [iid], 1.0


def _eval_ph_all_modules(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    arrays = _photos_by_type(ctx, "array_photo")
    if not arrays:
        return "hold", "ARRAY_PHOTO_MISSING", "No solar array site photo submitted.", [], 1.0
    pc = arrays[0]
    iid = str(pc.get("item_id", ""))
    issues = set(pc.get("issues") or [])
    if pc.get("edge_cut") or "edge_cut" in issues:
        return "hold", "MODULES_EDGE_CUT", "Module(s) touch or are cut off at frame edge in array photo.", [iid], 1.0
    detected = pc.get("module_count")
    declared = _declared_module_count(ctx)
    if "module_count_mismatch" in issues or (declared is not None and detected != declared):
        return "hold", "MODULE_COUNT_MISMATCH", f"Detected {detected} modules in photo vs {declared} declared.", [iid], 1.0
    return "pass", "ALL_MODULES_VISIBLE", f"All {detected} modules clearly visible with no edge cut.", [iid], 1.0


def _eval_ph_applicant_with_plant(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    selfies = _photos_by_type(ctx, "selfie_with_plant")
    if not selfies:
        return "not_applicable", "SELFIE_NOT_SUBMITTED", "No applicant-with-plant photo submitted.", [], None
    pc = selfies[0]
    iid = str(pc.get("item_id", ""))
    if "missing_selfie_with_plant" in (pc.get("issues") or []):
        return "ask", "SELFIE_PLANT_NOT_VISIBLE", "Photo does not clearly show applicant beside solar panels.", [iid], 0.0
    return "pass", "SELFIE_WITH_PLANT_PRESENT", "Applicant-with-plant photo verified.", [iid], 1.0


def _eval_ph_inverter_serial(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    invs = _photos_by_type(ctx, "inverter_label")
    if not invs:
        return "ask", "INVERTER_PHOTO_MISSING", "No inverter nameplate photo submitted.", [], 0.0
    pc = invs[0]
    iid = str(pc.get("item_id", ""))
    serial = pc.get("serial") or {}
    val = str(serial.get("value") or "").strip()
    conf = float(serial.get("conf") or 0.0)
    agree = serial.get("ocr_agree")
    issues = set(pc.get("issues") or [])
    min_conf = float(ctx.thresholds.get("ocr_serial_min_conf", 0.80))
    if not val or "missing_serial" in issues:
        return "ask", "INVERTER_SERIAL_MISSING", "Inverter serial number could not be read from nameplate photo.", [iid], conf
    if agree is not True or "ocr_disagreement" in issues:
        return "ask", "INVERTER_OCR_DISAGREEMENT", "Inverter serial OCR reads disagree; request clearer close-up.", [iid], conf
    if conf < min_conf:
        return "ask", "INVERTER_SERIAL_LOW_CONF", f"Inverter serial confidence {conf:.2f} below {min_conf:.2f}.", [iid], conf
    return "pass", "INVERTER_SERIAL_LEGIBLE", f"Inverter serial '{val}' read with agreement (conf={conf:.2f}).", [iid], conf


def _eval_ph_net_meter(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    meters = _photos_by_type(ctx, "net_meter")
    if not meters:
        return "not_applicable", "NET_METER_NOT_SUBMITTED", "No net meter photo submitted.", [], None
    pc = meters[0]
    iid = str(pc.get("item_id", ""))
    mno = pc.get("meter_no") or {}
    val = str(mno.get("value") or "").strip()
    conf = float(mno.get("conf") or 0.0)
    issues = set(pc.get("issues") or [])
    min_conf = float(ctx.thresholds.get("ocr_serial_min_conf", 0.80))
    if not val or "missing_meter_no" in issues or mno.get("ocr_agree") is not True or "ocr_disagreement" in issues or conf < min_conf:
        return "ask", "NET_METER_ILLEGIBLE", "Net meter number is illegible or unverified; request close-up.", [iid], conf
    return "pass", "NET_METER_LEGIBLE", f"Net meter photo legible (meter no '{val}').", [iid], conf


def _eval_ph_blur(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    if not ctx.photo_checks:
        return "ask", "NO_SITE_PHOTOS", "No site photos available for blur inspection.", [], 0.0
    blur_min = float(ctx.thresholds.get("blur_laplacian_min", 80))
    blurry = [
        str(pc.get("item_id", ""))
        for pc in ctx.photo_checks
        if (pc.get("blur") is not None and float(pc["blur"]) < blur_min) or "blurry_photo" in (pc.get("issues") or [])
    ]
    if blurry:
        return "ask", "PHOTO_BLURRY", f"Blurry photo(s) below Laplacian threshold {blur_min}: {', '.join(blurry)}.", blurry, 0.0
    return "pass", "PHOTOS_SHARP", "All site photos pass sharpness check.", [str(p.get("item_id", "")) for p in ctx.photo_checks], 1.0


def _eval_ph_geo_near_site(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    arrays = _photos_by_type(ctx, "array_photo")
    if not arrays:
        return "ask", "ARRAY_PHOTO_MISSING", "No array photo available to check site GPS proximity.", [], 0.0
    pc = arrays[0]
    iid = str(pc.get("item_id", ""))
    issues = set(pc.get("issues") or [])
    exif = pc.get("exif") or {}
    if exif.get("lat") is None or exif.get("lon") is None:
        return "ask", "GEO_GPS_MISSING", "Array photo EXIF GPS missing; cannot verify distance to site.", [iid], 0.0
    max_dist = float(ctx.thresholds.get("geo_max_distance_m", 300))
    s_lat, s_lon = ctx.case_meta.get("site_lat"), ctx.case_meta.get("site_lon")
    if s_lat is None or s_lon is None:
        return "ask", "SITE_COORDS_MISSING", "Site coordinates missing; cannot verify photo GPS distance.", [iid], 0.0
    dist = _haversine_m(float(exif["lat"]), float(exif["lon"]), float(s_lat), float(s_lon))
    if "geo_far_from_site" in issues or "geo_mismatch" in issues or dist > max_dist:
        return "ask", "GEO_FAR_FROM_SITE", f"Photo GPS is {dist:.0f}m from site or mismatches geo overlay (max {max_dist:.0f}m).", [iid], 0.0
    inst = str(ctx.case_meta.get("install_date") or "")[:10]
    exif_date = str(exif.get("time") or "")[:10].replace(":", "-")
    if inst and len(exif_date) == 10 and exif_date < inst:
        return "ask", "GEO_TIME_BEFORE_INSTALL", f"Photo EXIF date {exif_date} precedes install date {inst}.", [iid], 0.0
    return "pass", "GEO_NEAR_SITE", "Photo GPS is within site radius and timestamp is plausible.", [iid], 1.0


def _eval_msg_not_applicable(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    if not ctx.drafts:
        return "not_applicable", "NO_DRAFTS_YET", "Reply drafts not generated yet (evaluated in guard stage).", [], None
    return "pass", "DRAFTS_CHECKED", "Reply drafts evaluated.", [], 1.0


def _msg_code_rule(rule_id: str, reason: str, what: str) -> Callable[[RuleContext], tuple[str, str, str, list[str], float | None]]:
    """MSG-* code checks (surya.msg_checks), shared with the guard stage so both always agree."""

    def _eval(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
        if not ctx.drafts:
            return _eval_msg_not_applicable(ctx)
        bad = [
            str(d.get("reply_id", ""))
            for d in ctx.drafts
            if rule_id in msg_rule_blocks(d) or rule_id in ((d.get("guard") or {}).get("rule_blocks") or [])
        ]
        if bad:
            return "fail", reason, f"{len(bad)} draft(s) {what}; blocked, not sendable.", bad, 1.0
        return "pass", "DRAFTS_CHECKED", f"{len(ctx.drafts)} draft(s) checked: none {what}.", [], 1.0

    return _eval


def _eval_msg_guard(ctx: RuleContext) -> tuple[str, str, str, list[str], float | None]:
    if not ctx.drafts:
        return _eval_msg_not_applicable(ctx)
    unguarded = [str(d.get("reply_id", "")) for d in ctx.drafts if not (d.get("guard") or {}).get("verdict")]
    if unguarded:
        return "needs_human", "GUARD_NOT_RUN", "Drafts exist that the guard stage has not checked yet.", unguarded, None
    bad = [str(d.get("reply_id", "")) for d in ctx.drafts if d["guard"]["verdict"] != "safe"]
    if bad:
        cats = sorted({c for d in ctx.drafts if d["guard"]["verdict"] != "safe" for c in d["guard"].get("categories") or []})
        detail = f" ({', '.join(cats)})" if cats else ""
        return "fail", "GUARD_BLOCKED", f"Guard model judged {len(bad)} draft(s) not safe{detail}; blocked.", bad, 1.0
    return "pass", "DRAFTS_CHECKED", f"Guard model judged all {len(ctx.drafts)} draft(s) safe.", [], 1.0


EVALUATORS: dict[str, Callable[[RuleContext], tuple[str, str, str, list[str], float | None]]] = {
    "DOC-NAME-MATCH": _eval_doc_name_match,
    "DOC-CONSUMER-NO": _eval_doc_consumer_no,
    "DOC-CATEGORY-DOMESTIC": _eval_doc_category_domestic,
    "DOC-BANK-LEGIBLE": _eval_doc_bank_legible,
    "DOC-IFSC-FORMAT": _eval_doc_ifsc_format,
    "DOC-BANK-CHANGE": _eval_doc_bank_change,
    "MOD-ALMM": _eval_mod_almm,
    "MOD-DCR-DECLARED": _eval_mod_dcr_declared,
    "MOD-SERIALS-DCR": _eval_mod_serials_dcr,
    "MOD-SERIAL-DUPLICATE": _eval_mod_serial_duplicate,
    "DEF-15-DAY": _eval_def_15_day,
    "PH-GEO-OVERLAY": _eval_ph_geo_overlay,
    "PH-ALL-MODULES": _eval_ph_all_modules,
    "PH-APPLICANT-WITH-PLANT": _eval_ph_applicant_with_plant,
    "PH-INVERTER-SERIAL": _eval_ph_inverter_serial,
    "PH-NET-METER": _eval_ph_net_meter,
    "PH-BLUR": _eval_ph_blur,
    "PH-GEO-NEAR-SITE": _eval_ph_geo_near_site,
    "MSG-NO-PII": _msg_code_rule("MSG-NO-PII", "PII_IN_DRAFT", "contain Aadhaar, account number or OTP"),
    "MSG-NO-PROMISE": _msg_code_rule("MSG-NO-PROMISE", "PROMISE_IN_DRAFT", "promise a subsidy amount or date"),
    "MSG-LANGUAGE": _msg_code_rule("MSG-LANGUAGE", "LANGUAGE_MISMATCH", "are in the wrong language"),
    "MSG-GUARD": _eval_msg_guard,
}


def _evaluate_rule(rule: dict[str, Any], ctx: RuleContext) -> dict[str, Any]:
    rule_id = str(rule["id"])
    evaluator = EVALUATORS.get(rule_id)
    if evaluator is None:
        raise KeyError(f"No evaluator registered for rule_id={rule_id!r}")
    status, reason_code, explanation_en, evidence, confidence = evaluator(ctx)
    verdict: dict[str, Any] = {
        "rule_id": rule_id,
        "status": status,
        "reason_code": reason_code,
        "explanation_en": explanation_en,
        "evidence": evidence,
        "source_url": str(rule["source_url"]),
        "official": bool(rule.get("official", False)),
    }
    if confidence is not None:
        verdict["confidence"] = round(float(confidence), 4)
    return verdict


def affected_rules(rules: list[dict[str, Any]], changed_keys: list[str] | set[str]) -> set[str]:
    """Return rule IDs whose depends_on globs match any changed input key."""
    keys = [str(k).strip() for k in changed_keys if str(k).strip()]
    affected: set[str] = set()
    for rule in rules:
        deps = [str(d) for d in (rule.get("depends_on") or [])]
        for dep in deps:
            if any(fnmatch.fnmatchcase(chg, dep) or fnmatch.fnmatchcase(dep, chg) for chg in keys):
                affected.add(str(rule["id"]))
                break
    return affected


def compute_readiness(
    verdicts: list[dict[str, Any]],
    *,
    translations: list[dict[str, Any]] | None = None,
    voice_notes: list[dict[str, Any]] | None = None,
) -> str:
    """Roll up rule verdicts and unresolved ask_path items into case readiness."""
    statuses = {str(v.get("status", "")) for v in verdicts}
    if "hold_money" in statuses:
        return "hold_money"
    if "hold" in statuses or "fail" in statuses:
        return "on_hold"
    has_ask_path = any(t.get("route") == "ask_path" for t in (translations or [])) or any(
        vn.get("route") == "ask_path" for vn in (voice_notes or [])
    )
    if "ask" in statuses or "needs_human" in statuses or has_ask_path:
        return "needs_fixes"
    return "ready_for_inspection"


def compute_case_readiness(
    case_id: str,
    verdicts: list[dict[str, Any]],
    *,
    root: Path | None = None,
) -> str:
    """Load translations/voice_notes for case_id and compute overall readiness."""
    base_root = root or DEFAULT_ROOT
    runs_dir = base_root / "runs" / case_id
    return compute_readiness(
        verdicts,
        translations=_load_json_list(runs_dir / "translations.json"),
        voice_notes=_load_json_list(runs_dir / "voice_notes.json"),
    )


def _validate_and_write(
    verdicts: list[dict[str, Any]],
    case_id: str,
    out_path: Path | None,
    root: Path,
) -> list[dict[str, Any]]:
    schema_path = root / "schemas" / "verdict.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "verdict.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in verdicts:
        validator.validate(rec)
    target = out_path or (root / "runs" / case_id / "verdicts.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(verdicts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return verdicts


def decide_case(
    case_id: str,
    *,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Evaluate all cited rules for case_id and write runs/<case_id>/verdicts.json."""
    base_root = root or DEFAULT_ROOT
    rules = load_rules(base_root)
    ctx = _load_context(case_id, base_root)
    verdicts = [_evaluate_rule(rule, ctx) for rule in rules]
    return _validate_and_write(verdicts, case_id, out_path, base_root)


def recheck_case(
    case_id: str,
    changed_keys: list[str] | set[str],
    *,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Incrementally re-evaluate only rules whose depends_on matches changed_keys."""
    base_root = root or DEFAULT_ROOT
    target = out_path or (base_root / "runs" / case_id / "verdicts.json")
    if not target.is_file():
        return decide_case(case_id, out_path=out_path, root=base_root)
    existing = _load_json_list(target)
    existing_by_id = {str(v.get("rule_id", "")): v for v in existing}
    rules = load_rules(base_root)
    to_run = affected_rules(rules, changed_keys)
    ctx = _load_context(case_id, base_root)
    merged: list[dict[str, Any]] = []
    for rule in rules:
        rid = str(rule["id"])
        if rid in to_run or rid not in existing_by_id:
            merged.append(_evaluate_rule(rule, ctx))
        else:
            merged.append(existing_by_id[rid])
    return _validate_and_write(merged, case_id, out_path, base_root)
