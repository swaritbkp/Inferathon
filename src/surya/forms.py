"""Stage 10: MOCK subsidy + net-metering applications (JSON + PDF). Never submitted anywhere.

Every value comes from typed artefacts (fields, matches, photo checks) and is gated by the rule
verdicts that govern it: if a governing rule is not `pass`/`not_applicable`, the field is left empty
and listed in `missing` rather than filled with an unverified guess (rules/safety.md #4).
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from surya.redact import _apply_safety_net
from surya.sie_client import ROOT as DEFAULT_ROOT

STAMP = "MOCK — not submitted"
BLOCKING_STATUSES = {"hold", "hold_money", "fail", "ask", "needs_human"}

# field -> rules whose non-pass verdict means the value is unverified and must not be filled.
FIELD_GATES: dict[str, tuple[str, ...]] = {
    "applicant_name": ("DOC-NAME-MATCH",),
    "consumer_no": ("DOC-CONSUMER-NO",),
    "meter_no": ("DOC-CONSUMER-NO",),
    "category": ("DOC-CATEGORY-DOMESTIC",),
    "bank_account_masked": ("DOC-BANK-LEGIBLE",),
    "ifsc": ("DOC-BANK-LEGIBLE", "DOC-IFSC-FORMAT"),
    "module_make": ("MOD-ALMM",),
    "module_model": ("MOD-ALMM",),
    "almm_ref": ("MOD-ALMM",),
    "capacity_kw": ("MOD-ALMM", "PH-ALL-MODULES"),
    "module_count": ("PH-ALL-MODULES",),
    "module_serials": ("MOD-SERIALS-DCR", "MOD-SERIAL-DUPLICATE"),
    "dcr_declared": ("MOD-DCR-DECLARED",),
    "inverter_serial": ("PH-INVERTER-SERIAL",),
    "net_meter_no": ("PH-NET-METER",),
    "site_lat": ("PH-GEO-OVERLAY", "PH-GEO-NEAR-SITE"),
    "site_lon": ("PH-GEO-OVERLAY", "PH-GEO-NEAR-SITE"),
}

FORMS: dict[str, dict[str, Any]] = {
    "subsidy_application": {
        "title": "PM Surya Ghar - Subsidy Application (MOCK)",
        "required": [
            "applicant_name", "consumer_no", "category", "sanctioned_load_kw", "aadhaar_masked",
            "bank_account_masked", "ifsc", "capacity_kw", "module_make", "module_model", "almm_ref",
            "module_count", "module_serials", "inverter_serial", "dcr_declared",
        ],
        "optional": ["address_pin"],
        "rules": [
            "DOC-NAME-MATCH", "DOC-CONSUMER-NO", "DOC-CATEGORY-DOMESTIC", "DOC-BANK-LEGIBLE",
            "DOC-IFSC-FORMAT", "DOC-BANK-CHANGE", "MOD-ALMM", "MOD-DCR-DECLARED", "MOD-SERIALS-DCR",
            "MOD-SERIAL-DUPLICATE", "PH-GEO-OVERLAY", "PH-ALL-MODULES", "PH-APPLICANT-WITH-PLANT",
            "PH-INVERTER-SERIAL", "PH-NET-METER", "PH-BLUR", "PH-GEO-NEAR-SITE",
        ],
    },
    "net_metering_application": {
        "title": "DISCOM Net-Metering Application (MOCK)",
        "required": [
            "applicant_name", "consumer_no", "meter_no", "category", "sanctioned_load_kw",
            "capacity_kw", "inverter_serial", "site_lat", "site_lon", "metering_type",
        ],
        "optional": ["net_meter_no", "inverter_kw", "address_pin"],
        "rules": [
            "DOC-NAME-MATCH", "DOC-CONSUMER-NO", "DOC-CATEGORY-DOMESTIC", "MOD-ALMM",
            "PH-GEO-OVERLAY", "PH-ALL-MODULES", "PH-INVERTER-SERIAL", "PH-NET-METER", "PH-GEO-NEAR-SITE",
        ],
    },
}

_IDENTITY_DOCS = ("aadhaar", "bill", "bank_passbook", "cancelled_cheque", "dcr_undertaking")
_BANK_DOCS = ("bank_passbook", "cancelled_cheque")


def _load_list(path: Path, *, required: bool = False) -> list[dict[str, Any]]:
    if not path.is_file():
        if required:
            raise FileNotFoundError(f"Missing required artefact: {path}")
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TypeError(f"Expected JSON list in {path}")
    return data


def _val(rec: dict[str, Any], key: str) -> Any:
    f = (rec.get("fields") or {}).get(key)
    if not isinstance(f, dict):
        return None
    v = f.get("normalized")
    return f.get("value") if v in (None, "", []) else v


def _first(fields: list[dict[str, Any]], key: str, doc_types: tuple[str, ...] | None = None) -> tuple[Any, str | None]:
    for rec in fields:
        if doc_types and rec.get("doc_type") not in doc_types:
            continue
        v = _val(rec, key)
        if v not in (None, "", []):
            return v, str(rec.get("item_id"))
    return None, None


def _last4(raw: Any) -> str | None:
    digits = re.sub(r"\D", "", str(raw or ""))
    return digits[-4:] if len(digits) >= 4 else None


def _num(raw: Any) -> float | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    m = re.search(r"\d+(?:\.\d+)?", str(raw or ""))
    return float(m.group(0)) if m else None


def _almm_row(root: Path, ref: str) -> dict[str, str] | None:
    path = root / "data" / "reference" / "almm_mock.csv"
    if not path.is_file():
        path = DEFAULT_ROOT / "data" / "reference" / "almm_mock.csv"
    with path.open(encoding="utf-8", newline="") as fh:
        return next((row for row in csv.DictReader(fh) if row.get("ref_id") == ref), None)


def _approved_bank_change(approvals: list[dict[str, Any]]) -> bool:
    return any(a.get("kind") == "bank_change" and a.get("status") == "approved" for a in approvals)


def _collect(case_id: str, root: Path) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
    """Return (raw values, provenance per field, verdict status per rule)."""
    runs = root / "runs" / case_id
    fields = _load_list(runs / "fields.json", required=True)
    verdicts = _load_list(runs / "verdicts.json", required=True)
    matches = _load_list(runs / "matches.json")
    photos = _load_list(runs / "photo_checks.json")
    approvals = _load_list(runs / "approvals.json")
    status = {str(v.get("rule_id")): str(v.get("status")) for v in verdicts}

    vals: dict[str, Any] = {}
    prov: dict[str, str] = {}

    def put(name: str, value: Any, source: str | None) -> None:
        if value not in (None, "", []):
            vals[name] = value
            prov[name] = source or "derived"

    put("applicant_name", *_first(fields, "name", ("aadhaar",)))
    if "applicant_name" not in vals:
        put("applicant_name", *_first(fields, "name", _IDENTITY_DOCS))
    put("consumer_no", *_first(fields, "consumer_no", ("bill",)))
    put("meter_no", *_first(fields, "meter_no", ("bill",)))
    put("category", *_first(fields, "category", ("bill",)))
    load, src = _first(fields, "sanctioned_load_kw", ("bill",))
    put("sanctioned_load_kw", _num(load), src)
    pin, src = _first(fields, "address_pin")
    put("address_pin", str(pin) if pin is not None else None, src)

    aad, src = _first(fields, "aadhaar_last4", ("aadhaar",))
    l4 = _last4(aad)
    put("aadhaar_masked", f"XXXX XXXX {l4}" if l4 else None, src)

    # Bank: the account first on file stays until the installer approves a change (rules/safety.md #3).
    bank_recs = [r for r in fields if r.get("doc_type") in _BANK_DOCS]
    if bank_recs:
        chosen = bank_recs[-1] if _approved_bank_change(approvals) else bank_recs[0]
        acct = _last4(_val(chosen, "account_last4"))
        put("bank_account_masked", f"XXXX{acct}" if acct else None, str(chosen.get("item_id")))
        ifsc = _val(chosen, "ifsc")
        put("ifsc", str(ifsc).upper() if ifsc else None, str(chosen.get("item_id")))

    almm = next((m for m in matches if m.get("kind") == "almm_model" and m.get("decision") == "match"), None)
    if almm and almm.get("chosen"):
        put("almm_ref", str(almm["chosen"]), str(almm.get("match_id")))
        row = _almm_row(root, str(almm["chosen"]))
        if row:
            put("module_make", row.get("maker"), "data/reference/almm_mock.csv")
            put("module_model", row.get("model_code"), "data/reference/almm_mock.csv")
            vals["_module_wp"] = _num(row.get("wp"))
    if "module_make" not in vals:
        put("module_make", *_first(fields, "module_make"))
        put("module_model", *_first(fields, "module_model"))

    count, src = _first(fields, "module_count", ("dcr_undertaking",))
    array = next((p for p in photos if p.get("photo_type") == "array_photo"), None)
    if count is None and array and array.get("module_count") is not None:
        count, src = array.get("module_count"), str(array.get("item_id"))
    count_n = _num(count)
    put("module_count", int(count_n) if count_n is not None else None, src)
    wp = vals.pop("_module_wp", None)
    if wp and "module_count" in vals:
        put("capacity_kw", round(vals["module_count"] * wp / 1000.0, 2), "module_count x ALMM Wp")

    serials, src = _first(fields, "module_serials", ("dcr_undertaking",))
    put("module_serials", list(serials) if isinstance(serials, list) else None, src)
    dcr_doc = next((r for r in fields if r.get("doc_type") == "dcr_undertaking"), None)
    put("dcr_declared", True if dcr_doc else None, str(dcr_doc.get("item_id")) if dcr_doc else None)

    inv = next((p for p in photos if p.get("photo_type") == "inverter_label" and p.get("serial")), None)
    if inv and inv["serial"].get("value"):
        put("inverter_serial", str(inv["serial"]["value"]), str(inv.get("item_id")))
    else:
        put("inverter_serial", *_first(fields, "inverter_serial"))
    inv_kw, src = _first(fields, "inverter_kw")
    put("inverter_kw", _num(inv_kw), src)

    meter = next((p for p in photos if p.get("photo_type") == "net_meter" and p.get("meter_no")), None)
    if meter and meter["meter_no"].get("value"):
        put("net_meter_no", str(meter["meter_no"]["value"]), str(meter.get("item_id")))

    geo = (array or {}).get("geo_overlay") or {}
    if geo.get("present") and geo.get("lat") is not None and geo.get("lon") is not None:
        put("site_lat", float(geo["lat"]), str(array.get("item_id")))
        put("site_lon", float(geo["lon"]), str(array.get("item_id")))
    put("metering_type", "net_metering", "form constant")
    return vals, prov, status


def _mask_value(v: Any) -> Any:
    if isinstance(v, str):
        return _apply_safety_net(v)[0]
    if isinstance(v, list):
        return [_mask_value(x) for x in v]
    return v


def build_form(form: str, vals: dict[str, Any], prov: dict[str, str], status: dict[str, str]) -> dict[str, Any]:
    spec = FORMS[form]
    out_fields: dict[str, Any] = {}
    missing: list[str] = []
    for name in spec["required"] + spec["optional"]:
        gates = FIELD_GATES.get(name, ())
        gated = any(status.get(r) in BLOCKING_STATUSES for r in gates)
        value = None if gated else vals.get(name)
        out_fields[name] = _mask_value(value)
        if name in spec["required"] and value in (None, "", []):
            missing.append(name)
    blocking = [r for r in spec["rules"] if status.get(r) in BLOCKING_STATUSES]
    return {
        "mock": True,
        "form": form,
        "stamp": STAMP,
        "fields": out_fields,
        "provenance": {k: prov[k] for k in out_fields if out_fields[k] is not None and k in prov},
        "missing": missing,
        "blocking_verdicts": blocking,
    }


def _pdf_text(v: Any) -> str:
    if isinstance(v, list):
        v = ", ".join(str(x) for x in v)
    s = "-" if v is None else str(v)
    return s.encode("latin-1", "replace").decode("latin-1")


def render_pdf(doc: dict[str, Any], case_id: str, path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    title = FORMS[doc["form"]]["title"]
    c = canvas.Canvas(str(path), pagesize=A4, pageCompression=0, invariant=1)
    c.setTitle(f"{title} - {case_id} - MOCK - not submitted")
    c.setSubject("MOCK - not submitted. Synthetic data. Never filed with any portal.")
    width, height = A4

    def frame() -> None:
        c.saveState()
        c.setFont("Helvetica-Bold", 54)
        c.setFillGray(0.88)
        c.translate(width / 2, height / 2)
        c.rotate(35)
        c.drawCentredString(0, 0, "MOCK")
        c.restoreState()
        c.setFont("Helvetica-Bold", 12)
        c.setFillColorRGB(0.75, 0.05, 0.05)
        c.drawString(40, height - 30, STAMP)
        c.drawRightString(width - 40, 25, STAMP)
        c.setFillGray(0)

    frame()
    y = height - 60
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, y, f"{title}  |  case {case_id}  |  synthetic data")
    y -= 26

    def line(text: str, font: str = "Helvetica", size: int = 10) -> None:
        nonlocal y
        if y < 50:
            c.showPage()
            frame()
            y = height - 60
        c.setFont(font, size)
        c.drawString(40, y, text[:110])
        y -= 15

    for name, v in doc["fields"].items():
        line(f"{name}: {_pdf_text(v)}")
    y -= 8
    line(f"Missing: {', '.join(doc['missing']) or 'none'}", "Helvetica-Bold")
    line(f"Blocking verdicts: {', '.join(doc['blocking_verdicts']) or 'none'}", "Helvetica-Bold")
    c.showPage()
    c.save()


def generate_forms(
    case_id: str,
    *,
    out_dir: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Write runs/<case_id>/forms/{subsidy,net_metering}_application.{json,pdf}; return the JSON docs."""
    base = root or DEFAULT_ROOT
    vals, prov, status = _collect(case_id, base)
    target = out_dir or (base / "runs" / case_id / "forms")
    target.mkdir(parents=True, exist_ok=True)
    schema_path = base / "schemas" / "application.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "application.schema.json"
    validator = Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8")))
    docs: list[dict[str, Any]] = []
    for form in FORMS:
        doc = build_form(form, vals, prov, status)
        pdf = target / f"{form}.pdf"
        render_pdf(doc, case_id, pdf)
        try:
            doc["pdf_path"] = pdf.relative_to(base).as_posix()
        except ValueError:
            doc["pdf_path"] = pdf.as_posix()
        validator.validate(doc)
        (target / f"{form}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        docs.append(doc)
    return docs
