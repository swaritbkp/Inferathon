"""Stage-8 messy entity, document, ALMM, and serial-set matching."""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from surya.sie_client import ROOT as DEFAULT_ROOT
from surya.sie_client import SIE, SIEReplayMissing

_RELATION_SUFFIX_RE = re.compile(
    r"\b(?:s/o|d/o|w/o|c/o|son\s+of|daughter\s+of|wife\s+of|care\s+of)\b.*$",
    re.IGNORECASE,
)
_HONORIFICS = {"mr", "mrs", "ms", "smt", "shri", "sri", "sh", "dr", "ji"}
_OPTIONAL_NAME_TOKENS = {"singh", "kaur"}
_DOC_ANCHOR_PRIORITY = {
    "aadhaar": 0,
    "dcr_undertaking": 1,
    "bill": 2,
    "bank_passbook": 3,
    "cancelled_cheque": 4,
    "text": 5,
}
_WATT_STANDALONE_RE = re.compile(r"\b(\d{3})\s*(?:w|wp|watt|watts)?\b", re.IGNORECASE)
_WATT_EXPR_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:w|wp|kw|watt|watts)?\b", re.IGNORECASE)
_WATT_TOKEN_RE = re.compile(r"^\d+(?:\.\d+)?(?:w|wp|kw|watt|watts)$", re.IGNORECASE)
_CELL_COUNT_TOKEN_RE = re.compile(r"^\d+cells?$", re.IGNORECASE)
_MODEL_CODE_RE = re.compile(r"\b([A-Z]{2}-?[MTH]\d{3}(?:-[A-Z0-9]{1,4})?)\b", re.IGNORECASE)
_ALT_MODEL_CODE_RE = re.compile(
    r"\b(?=[A-Z0-9-]*[A-Z])(?=[A-Z0-9-]*\d)[A-Z0-9]+(?:-[A-Z0-9]+)*\b",
    re.IGNORECASE,
)
_CODE_WATT_RE = re.compile(r"[A-Z]{2}-?[MTH](\d{3})", re.IGNORECASE)
_CODE_CELL_RE = re.compile(r"[A-Z]{2}-?([MTH])\d{3}", re.IGNORECASE)
_METER_LINE_RE = re.compile(
    r"meter[ \t]*(?:no\.?|number|#)?[ \t]*[:=#-][ \t]*([A-Z0-9-]+(?: [A-Z0-9-]+)*)",
    re.IGNORECASE,
)
_MODULE_DESCRIPTOR_WORDS = {
    "MONO", "PERC", "MONOPERC", "TOPCON", "HJT", "N", "TYPE", "NTYPE",
    "BIFACIAL", "HALF", "CUT", "HALFCUT", "POLY", "POLYCRYSTALLINE",
    "MONOCRYSTALLINE", "SOLAR", "PV", "MODULE", "MODULES", "PANEL", "PANELS",
    "CELL", "CELLS", "DCR", "NDCR", "NON", "GLASS", "DUAL", "FRAME",
    "WATT", "WATTS", "W", "WP", "KW", "SERIES", "PRO", "PLUS", "MAX",
}

_DEVA_CONSONANTS: dict[str, str] = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h",
}
_DEVA_VOWELS: dict[str, str] = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऋ": "ri",
}
_DEVA_MATRAS: dict[str, str] = {
    "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ृ": "ri",
}
_DEVA_SIGNS: dict[str, str] = {"ं": "n", "ँ": "n", "ः": "h", "़": ""}
_DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _load_yaml(root: Path, rel: str) -> dict[str, Any]:
    path = root / rel
    if not path.is_file():
        path = DEFAULT_ROOT / rel
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _load_json_list(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise TypeError(f"Expected JSON list in {path}, got {type(data).__name__}")
    return data


def _load_almm_csv(root: Path) -> list[dict[str, str]]:
    path = root / "data" / "reference" / "almm_mock.csv"
    if not path.is_file():
        path = DEFAULT_ROOT / "data" / "reference" / "almm_mock.csv"
    with path.open("r", encoding="utf-8", newline="") as f:
        return [dict(row) for row in csv.DictReader(f)]


def _validate_matches(records: list[dict[str, Any]], root: Path) -> None:
    schema_path = root / "schemas" / "match.schema.json"
    if not schema_path.is_file():
        schema_path = DEFAULT_ROOT / "schemas" / "match.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    for rec in records:
        validator.validate(rec)


def _cosine_sim(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return max(-1.0, min(1.0, dot / (na * nb)))


def _field_entry(fields: dict[str, Any], key: str) -> dict[str, Any] | None:
    entry = fields.get(key)
    return entry if isinstance(entry, dict) else None


def _field_text(fields: dict[str, Any], key: str, *, str_only: bool = False) -> str | None:
    entry = _field_entry(fields, key)
    if entry is None:
        return None
    val = entry.get("normalized") or entry.get("value")
    if str_only and not isinstance(val, str):
        return None
    if val is None or isinstance(val, (bool, list, dict)):
        return None
    text = str(val).strip()
    return text or None


def _build_match(
    match_id: str,
    kind: str,
    query: str,
    candidates: list[dict[str, Any]],
    decision: str,
    chosen: str | None,
    confidence: float,
    explanation: str,
) -> dict[str, Any]:
    return {
        "match_id": match_id,
        "kind": kind,
        "query": query,
        "candidates": candidates,
        "decision": decision,
        "chosen": chosen,
        "confidence": confidence,
        "explanation": explanation,
    }


def _transliterate_consonant(text: str, i: int) -> tuple[str, int]:
    ch = text[i]
    nxt = text[i + 1] if i + 1 < len(text) else ""
    if nxt == "\u094d":
        return _DEVA_CONSONANTS[ch], i + 2
    if nxt in _DEVA_MATRAS:
        return _DEVA_CONSONANTS[ch] + _DEVA_MATRAS[nxt], i + 2
    if nxt in _DEVA_SIGNS:
        return _DEVA_CONSONANTS[ch] + "a" + _DEVA_SIGNS[nxt], i + 2
    if nxt and ("\u0900" <= nxt <= "\u097f") and nxt not in ("।", "॥"):
        schwa = "a" if (i == 0 or text[i - 1].isspace()) else ""
        return _DEVA_CONSONANTS[ch] + schwa, i + 1
    return _DEVA_CONSONANTS[ch], i + 1


def _transliterate_devanagari(text: str) -> str:
    """Transliterate Devanagari text to approximate Latin using a small rule table."""
    text = text.translate(_DEVA_DIGITS)
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch])
            i += 1
        elif ch in _DEVA_CONSONANTS:
            chunk, i = _transliterate_consonant(text, i)
            out.append(chunk)
        elif ch in _DEVA_MATRAS or ch in _DEVA_SIGNS:
            out.append(_DEVA_MATRAS.get(ch) or _DEVA_SIGNS[ch])
            i += 1
        elif ch == "\u094d":
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def _phonetic_token(tok: str) -> str:
    t = tok.lower()
    if t in ("sinh", "sinha"):
        return "singh"
    t = t.replace("ph", "f").replace("v", "w").replace("sh", "s")
    t = t.replace("ee", "i").replace("oo", "u").replace("aa", "a")
    return re.sub(r"(.)\1+", r"\1", t)


def _normalize_name_tokens(raw: str) -> list[str]:
    s = _transliterate_devanagari(raw) if _has_devanagari(raw) else raw
    s = _RELATION_SUFFIX_RE.sub("", s).replace(".", " ")
    s = re.sub(r"[^A-Za-z0-9\s]", " ", s).lower()
    return [t for t in s.split() if t and t not in _HONORIFICS]


def _token_match_score(t1: str, t2: str) -> tuple[float, str | None]:
    if t1 == t2:
        return 1.0, f"{t1}={t2}"
    p1, p2 = _phonetic_token(t1), _phonetic_token(t2)
    if p1 == p2:
        return 0.97, f"{t1}~{t2}"
    if len(t1) == 1 and len(t2) > 1 and t2.startswith(t1):
        return 0.95, f"{t1}->{t2}"
    if len(t2) == 1 and len(t1) > 1 and t1.startswith(t2):
        return 0.95, f"{t2}->{t1}"
    sim = fuzz.ratio(p1, p2) / 100.0
    return (sim, f"{t1}~{t2}") if sim >= 0.80 else (0.0, None)


def _best_token_match(t_s: str, longer: list[str], used: set[int]) -> tuple[int, float, str | None]:
    best_idx, best_sc, best_note = -1, 0.0, None
    for idx, t_l in enumerate(longer):
        if idx in used:
            continue
        sc, note = _token_match_score(t_s, t_l)
        if sc > best_sc:
            best_idx, best_sc, best_note = idx, sc, note
    return best_idx, best_sc, best_note


def _align_name_tokens(shorter: list[str], longer: list[str]) -> dict[str, Any]:
    used_longer: set[int] = set()
    notes, scores, unmatched_shorter = [], [], []
    full_word_matched, used_initial = False, False
    aligned_s, aligned_l = list(shorter), list(longer)
    for s_idx, t_s in enumerate(shorter):
        best_idx, best_sc, best_note = _best_token_match(t_s, longer, used_longer)
        if best_idx >= 0 and best_sc > 0.0:
            used_longer.add(best_idx)
            scores.append(best_sc)
            if best_note:
                notes.append(best_note)
            t_l = longer[best_idx]
            if len(t_s) > 1 and len(t_l) > 1:
                full_word_matched = True
            elif len(t_s) == 1 and len(t_l) > 1:
                aligned_s[s_idx], used_initial = t_l, True
            elif len(t_l) == 1 and len(t_s) > 1:
                aligned_l[best_idx], used_initial = t_s, True
        else:
            unmatched_shorter.append(t_s)
    return {
        "notes": notes, "scores": scores, "unmatched_shorter": unmatched_shorter,
        "used_longer": used_longer, "full_word_matched": full_word_matched,
        "aligned_s": aligned_s, "aligned_l": aligned_l, "used_initial": used_initial,
    }


def _score_name_pair(
    name_a: str,
    name_b: str,
    emb_a: list[float],
    emb_b: list[float],
    name_accept: float,
) -> tuple[float, list[str], bool]:
    toks_a, toks_b = _normalize_name_tokens(name_a), _normalize_name_tokens(name_b)
    if not toks_a or not toks_b:
        return 0.0, [], False
    if ("singh" in toks_a and "kaur" in toks_b) or ("kaur" in toks_a and "singh" in toks_b):
        return 0.25, ["gender-marker conflict (Singh vs Kaur)"], True
    shorter, longer = (toks_a, toks_b) if len(toks_a) <= len(toks_b) else (toks_b, toks_a)
    aln = _align_name_tokens(shorter, longer)
    unmatched_l = [t for i, t in enumerate(longer) if i not in aln["used_longer"] and t not in _OPTIONAL_NAME_TOKENS]
    unmatched_s_core = [t for t in aln["unmatched_shorter"] if t not in _OPTIONAL_NAME_TOKENS]
    has_conflict = bool(unmatched_s_core and unmatched_l)
    extra_pen = 0.03 * len([i for i in range(len(longer)) if i not in aln["used_longer"]])
    align_score = max(0.0, (sum(aln["scores"]) / len(shorter)) - extra_pen)
    tsr_raw = fuzz.token_set_ratio(" ".join(aln["aligned_s"]), " ".join(aln["aligned_l"])) / 100.0
    tsr_phon = fuzz.token_set_ratio(
        " ".join(_phonetic_token(t) for t in aln["aligned_s"]),
        " ".join(_phonetic_token(t) for t in aln["aligned_l"]),
    ) / 100.0
    tsr = max(tsr_raw, tsr_phon) * (0.96 if aln["used_initial"] else 1.0)
    cos = max(0.0, _cosine_sim(emb_a, emb_b))
    combined = 0.80 * (0.45 * tsr + 0.55 * align_score) + 0.20 * cos
    if has_conflict:
        combined = min(combined, max(0.0, name_accept - 0.15))
    elif not aln["full_word_matched"]:
        combined = min(combined, max(0.0, name_accept - 0.10))
    elif len(shorter) == 1 and len(longer) > 1:
        combined = min(combined, max(0.0, name_accept - 0.05))
    return round(min(1.0, combined), 4), aln["notes"], has_conflict


def _select_name_anchor(name_entries: list[tuple[str, str, str]]) -> tuple[str, str, str]:
    counts: dict[str, int] = {}
    for _, _, name in name_entries:
        counts[name] = counts.get(name, 0) + 1

    def _anchor_key(entry: tuple[str, str, str]) -> tuple[int, int, int]:
        _, doc_type, name = entry
        full_toks = sum(1 for t in _normalize_name_tokens(name) if len(t) > 1)
        return (-full_toks, -counts[name], _DOC_ANCHOR_PRIORITY.get(doc_type, 99))

    return min(name_entries, key=_anchor_key)


def _embed_unique_names(name_entries: list[tuple[str, str, str]], sie: SIE) -> dict[str, list[float]]:
    emb_cache: dict[str, list[float]] = {}
    for _, _, raw_name in name_entries:
        if raw_name not in emb_cache and _normalize_name_tokens(raw_name):
            emb_cache[raw_name] = sie.embed("embedder", raw_name)
    return emb_cache


def match_names(
    name_entries: list[tuple[str, str, str]],
    sie: SIE,
    thresholds: dict[str, Any],
    match_id: str,
) -> dict[str, Any]:
    """Match applicant names across documents using normalization, rapidfuzz, and bge-m3."""
    name_accept = float(thresholds.get("name_match_accept", 0.90))
    match_ask = float(thresholds.get("match_ask", 0.60))
    if not name_entries:
        return _build_match(match_id, "name", "", [], "no_match", None, 0.0, "DOC-NAME-MATCH: no applicant names extracted from case documents.")
    if len(name_entries) == 1:
        iid, dt, val = name_entries[0]
        return _build_match(match_id, "name", val, [{"ref_id": iid, "label": f"{dt}: {val}", "score": 1.0}], "ask", None, 0.0, f"DOC-NAME-MATCH: only one document name found ({dt}: {val}); need >= 2 documents to verify.")
    anchor_item, anchor_doc, anchor_name = _select_name_anchor(name_entries)
    emb_cache = _embed_unique_names(name_entries, sie)
    anchor_emb = emb_cache.get(anchor_name, [])
    candidates, pair_scores, token_notes, any_conflict = [], [], [], False
    for iid, dt, val in name_entries:
        if iid == anchor_item and val == anchor_name:
            sc, notes, conflict = (1.0, ["anchor"], False) if _normalize_name_tokens(val) else (0.0, [], False)
        else:
            sc, notes, conflict = _score_name_pair(anchor_name, val, anchor_emb, emb_cache.get(val, []), name_accept)
        candidates.append({"ref_id": iid, "label": f"{dt}: {val}", "score": sc})
        pair_scores.append(sc)
        if notes and notes != ["anchor"]:
            token_notes.append(f"{dt}({', '.join(notes)})")
        any_conflict = any_conflict or conflict
    confidence = round(min(pair_scores), 4)
    decision = "match" if (confidence >= name_accept and not any_conflict) else ("ask" if confidence >= match_ask else "no_match")
    chosen = anchor_name if decision == "match" else None
    summary = "; ".join(f"{dt}={val}" for _, dt, val in name_entries)
    explanation = f"DOC-NAME-MATCH: anchor {anchor_doc}='{anchor_name}' vs [{summary}]. Matched tokens: {'; '.join(token_notes) if token_notes else 'exact'}."
    if any_conflict:
        explanation += " Conflicting surname/token detected; refusing auto-match."
    return _build_match(match_id, "name", anchor_name, candidates, decision, chosen, confidence, explanation)


def _norm_id(val: Any) -> str:
    return re.sub(r"[\s-]+", "", str(val or "").strip()).upper()


def _collect_consumer_and_meter_entries(
    fields_records: list[dict[str, Any]],
    photo_checks: list[dict[str, Any]],
    readings: list[dict[str, Any]],
) -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str]]]:
    consumer_entries: list[tuple[str, str, str]] = []
    meter_entries: list[tuple[str, str, str]] = []
    for rec in fields_records:
        iid, dt = str(rec.get("item_id", "")), str(rec.get("doc_type", ""))
        fields = rec.get("fields")
        if not isinstance(fields, dict):
            continue
        cno = _field_text(fields, "consumer_no")
        if cno:
            consumer_entries.append((iid, dt, cno))
        mno = _field_text(fields, "meter_no")
        if mno:
            meter_entries.append((iid, dt, mno))
    for pc in photo_checks:
        if pc.get("photo_type") == "net_meter" and isinstance(pc.get("meter_no"), dict):
            val = pc["meter_no"].get("value")
            if val:
                meter_entries.append((str(pc.get("item_id", "")), "net_meter_photo", str(val).strip()))
    for rd in readings:
        if rd.get("doc_type") == "bill" and isinstance(rd.get("text"), str):
            m = _METER_LINE_RE.search(rd["text"])
            if m:
                meter_entries.append((str(rd.get("item_id", "")), "bill_reading_meter", m.group(1).strip()))
    return consumer_entries, meter_entries


def match_consumer_no(
    fields_records: list[dict[str, Any]],
    photo_checks: list[dict[str, Any]],
    readings: list[dict[str, Any]],
    thresholds: dict[str, Any],
    match_id: str,
) -> dict[str, Any]:
    """Cross-check consumer_no fields against meter_no values (DOC-CONSUMER-NO)."""
    _ = thresholds
    consumer_entries, meter_entries = _collect_consumer_and_meter_entries(fields_records, photo_checks, readings)
    if not consumer_entries:
        return _build_match(match_id, "consumer_no", "", [], "no_match", None, 0.0, "DOC-CONSUMER-NO: no consumer_no field extracted from documents.")
    meter_by_norm = {_norm_id(val): (iid, src, val) for iid, src, val in meter_entries if _norm_id(val)}
    candidates = [{"ref_id": iid, "label": f"{src}: {val}", "score": 1.0} for iid, src, val in consumer_entries]
    for iid, src, val in consumer_entries:
        if _norm_id(val) in meter_by_norm:
            m_item, m_src, m_val = meter_by_norm[_norm_id(val)]
            return _build_match(match_id, "consumer_no", val, candidates, "no_match", None, 0.0, f"DOC-CONSUMER-NO hold: consumer_no on {src} ({iid}) equals meter number '{m_val}' from {m_src} ({m_item}); meter-number swap detected.")
    unique_norm = {_norm_id(val): val for _, _, val in consumer_entries}
    if len(unique_norm) == 1:
        canonical = next(iter(unique_norm.values()))
        meters = list(dict.fromkeys(v for _, _, v in meter_entries))
        note = f" Distinct from meter_no ({', '.join(meters[:2])})." if meters else ""
        return _build_match(match_id, "consumer_no", canonical, candidates, "match", canonical, 1.0, f"DOC-CONSUMER-NO: consumer_no '{canonical}' agrees across {len(consumer_entries)} source(s).{note}")
    vals = list(unique_norm.keys())
    if len(vals) == 2 and Levenshtein.distance(vals[0], vals[1]) == 1:
        return _build_match(match_id, "consumer_no", consumer_entries[0][2], candidates, "ask", None, 0.70, f"DOC-CONSUMER-NO: consumer_no values differ by edit distance 1 ({', '.join(v for _, _, v in consumer_entries)}); ask to confirm.")
    return _build_match(match_id, "consumer_no", consumer_entries[0][2], candidates, "no_match", None, 0.0, f"DOC-CONSUMER-NO: conflicting consumer_no values across documents ({', '.join(f'{s}={v}' for _, s, v in consumer_entries)}).")


def _extract_cell_type(q_low: str, model_code: str | None) -> str | None:
    if "topcon" in q_low:
        return "TOPCON"
    if "hjt" in q_low or "n-type" in q_low or "ntype" in q_low:
        return "N-TYPE HJT"
    if "mono" in q_low:
        return "MONO-PERC"
    if model_code:
        m_ct = _CODE_CELL_RE.search(model_code)
        if m_ct:
            return {"M": "MONO-PERC", "T": "TOPCON", "H": "N-TYPE HJT"}.get(m_ct.group(1).upper())
    return None


def _extract_maker_and_code(
    q_up: str,
    makers: set[str],
    declared_make: str | None,
) -> tuple[str | None, str | None]:
    model_code: str | None = None
    m_code = _MODEL_CODE_RE.search(q_up)
    if m_code:
        model_code = m_code.group(1).upper()
    else:
        for m_alt in _ALT_MODEL_CODE_RE.finditer(q_up):
            tok = m_alt.group(0).upper()
            if not _WATT_TOKEN_RE.match(tok) and not _CELL_COUNT_TOKEN_RE.match(tok):
                model_code = tok
                break
    sorted_makers = sorted(makers, key=len, reverse=True)
    maker: str | None = None
    if declared_make and declared_make.strip():
        dm_up = declared_make.strip().upper()
        maker = next((mk for mk in sorted_makers if re.search(rf"\b{re.escape(mk)}\b", dm_up)), dm_up)
    else:
        maker = next((mk for mk in sorted_makers if re.search(rf"\b{re.escape(mk)}\b", q_up)), None)
    if maker is None:
        cleaned = q_up.replace(model_code, " ") if model_code else q_up
        cleaned = _WATT_EXPR_RE.sub(" ", cleaned)
        residual = [t for t in re.split(r"[^A-Z]+", cleaned) if len(t) > 1 and t not in _MODULE_DESCRIPTOR_WORDS]
        if residual:
            maker = " ".join(residual)
    return maker, model_code


def _parse_module_query(query: str, makers: set[str], declared_make: str | None = None) -> dict[str, Any]:
    q_up, q_low = query.upper(), query.lower()
    maker, model_code = _extract_maker_and_code(q_up, makers, declared_make)
    wp: int | None = None
    if model_code:
        m_cw = _CODE_WATT_RE.search(model_code)
        if m_cw:
            wp = int(m_cw.group(1))
    if wp is None:
        m_w = _WATT_STANDALONE_RE.search(q_low)
        if m_w:
            wp = int(m_w.group(1))
    cell_type = _extract_cell_type(q_low, model_code)
    return {"wp": wp, "cell_type": cell_type, "maker": maker, "model_code": model_code}


def _format_almm_doc(row: dict[str, str]) -> str:
    return f"{row['maker']} {row['model_code']} {row['wp']}W {row['cell_type']}"


def _rank_almm_candidates(
    query: str,
    almm_rows: list[dict[str, str]],
    sie: SIE,
    row_emb_cache: dict[str, list[float]],
    q_attrs: dict[str, Any],
    reranker_optional: bool,
) -> tuple[list[tuple[float, dict[str, str], str]], list[float], bool]:
    q_emb = sie.embed("embedder", query)
    scored: list[tuple[float, dict[str, str], str]] = []
    for row in almm_rows:
        doc_str = _format_almm_doc(row)
        if doc_str not in row_emb_cache:
            row_emb_cache[doc_str] = sie.embed("embedder", doc_str)
        scored.append((max(0.0, _cosine_sim(q_emb, row_emb_cache[doc_str])), row, doc_str))
    scored.sort(key=lambda x: (-x[0], x[1]["ref_id"]))
    top20 = scored[:20]
    if q_attrs["model_code"]:
        target_code = _norm_id(q_attrs["model_code"])
        top_ids = {item[1]["ref_id"] for item in top20}
        exact_missing = [it for it in scored[20:] if _norm_id(it[1]["model_code"]) == target_code and it[1]["ref_id"] not in top_ids]
        for extra in exact_missing:
            if len(top20) >= 20:
                top20[-1] = extra
            else:
                top20.append(extra)
    docs = [item[2] for item in top20]
    try:
        return top20, sie.rerank("reranker", query, docs), True
    except (NotImplementedError, SIEReplayMissing, RuntimeError):
        if not reranker_optional:
            raise
        return top20, [item[0] for item in top20], False


def _evaluate_almm_candidate(
    query: str,
    row: dict[str, str],
    cos: float,
    r_score: float,
    used_reranker: bool,
    q_attrs: dict[str, Any],
    match_accept: float,
) -> tuple[float | None, str | None, bool]:
    c_wp, c_cell = int(row["wp"]), row["cell_type"].upper()
    c_maker, c_code = row["maker"].upper(), row["model_code"].upper()
    code_slip = False
    if q_attrs["wp"] is not None and c_wp != q_attrs["wp"]:
        return None, f"wattage mismatch (query {q_attrs['wp']}W vs {row['ref_id']} {c_wp}W)", False
    if q_attrs["cell_type"] is not None and c_cell != q_attrs["cell_type"]:
        return None, f"cell_type mismatch (query {q_attrs['cell_type']} vs {row['ref_id']} {c_cell})", False
    if q_attrs["maker"] is not None and c_maker != q_attrs["maker"]:
        return None, f"maker mismatch (query {q_attrs['maker']} vs {row['ref_id']} {c_maker})", False
    if q_attrs["model_code"] is not None:
        nq, nc = _norm_id(q_attrs["model_code"]), _norm_id(c_code)
        if nq != nc:
            if Levenshtein.distance(nq, nc) == 1:
                code_slip = True
            else:
                return None, f"model_code mismatch ({q_attrs['model_code']} vs {c_code})", False
    if q_attrs["model_code"] and _norm_id(q_attrs["model_code"]) == _norm_id(c_code):
        attr_score = 1.0
    else:
        pairs = [(q_attrs[k], v) for k, v in (("maker", c_maker), ("wp", c_wp), ("cell_type", c_cell)) if q_attrs[k] is not None]
        attr_score = (sum(1 for qv, rv in pairs if qv == rv) / len(pairs)) if pairs else cos
        if "half" in query.lower() and c_code.endswith("-HC"):
            attr_score = min(1.0, attr_score + 0.05)
    base_score = r_score if used_reranker else cos
    final_score = round(max(0.0, min(1.0, 0.70 * base_score + 0.30 * attr_score)), 4)
    if code_slip or (q_attrs["maker"] is None and q_attrs["model_code"] is None):
        final_score = min(final_score, max(0.0, match_accept - 0.10))
    return final_score, None, code_slip


ALMM_TIE_MARGIN = 0.02  # top-2 ALMM candidates this close = ambiguous (live reranker gave 0.9999 vs 0.9999, D-018)


def match_almm_model(
    query: str,
    almm_rows: list[dict[str, str]],
    sie: SIE,
    thresholds: dict[str, Any],
    match_id: str,
    *,
    row_emb_cache: dict[str, list[float]] | None = None,
    reranker_optional: bool = True,
    declared_make: str | None = None,
) -> dict[str, Any]:
    """Match a messy module description/code against mock ALMM using bge-m3 -> reranker + hard checks."""
    match_accept = float(thresholds.get("match_accept", 0.85))
    match_ask = float(thresholds.get("match_ask", 0.60))
    if not query.strip():
        return _build_match(match_id, "almm_model", query, [], "ask", None, 0.0, "MOD-ALMM: no module make/model text available to match against ALMM.")
    makers = {r["maker"].upper() for r in almm_rows if r.get("maker")}
    q_attrs = _parse_module_query(query, makers, declared_make=declared_make)
    cache = row_emb_cache if row_emb_cache is not None else {}
    top20, rerank_scores, used_reranker = _rank_almm_candidates(query, almm_rows, sie, cache, q_attrs, reranker_optional)
    candidates_out, passing, reject_reasons = [], [], []
    for (cos, row, _), r_score in zip(top20, rerank_scores, strict=True):
        sc, hard_fail, code_slip = _evaluate_almm_candidate(query, row, cos, r_score, used_reranker, q_attrs, match_accept)
        if hard_fail is not None or sc is None:
            reject_reasons.append(hard_fail or "rejected")
            candidates_out.append({"ref_id": row["ref_id"], "label": _format_almm_doc(row), "score": 0.0})
        else:
            candidates_out.append({"ref_id": row["ref_id"], "label": _format_almm_doc(row), "score": sc})
            passing.append((sc, row, f"rerank={r_score:.3f}, cos={cos:.3f}, code_slip={code_slip}"))
    top_cands = sorted(candidates_out, key=lambda c: -c["score"])[:5]
    if not passing:
        reason = reject_reasons[0] if reject_reasons else "no compatible ALMM candidate"
        return _build_match(match_id, "almm_model", query, top_cands, "no_match", None, 0.0, f"MOD-ALMM hard check failed for '{query}': {reason}.")
    passing.sort(key=lambda x: (-x[0], x[1]["ref_id"]))
    best_score, best_row, diag = passing[0]
    decision = "match" if best_score >= match_accept else ("ask" if best_score >= match_ask else "no_match")
    mode_tag = "bge-m3+reranker" if used_reranker else "bge-m3 fallback"
    tied = [r for sc, r, _ in passing[1:] if best_score - sc <= ALMM_TIE_MARGIN and r["ref_id"] != best_row["ref_id"]]
    if decision == "match" and tied:  # never pick between near-equal models: ask (or corroborate, see resolve_almm_ties)
        names = ", ".join(f"{r['ref_id']} ({_format_almm_doc(r)})" for r in [best_row, *tied])
        out = _build_match(match_id, "almm_model", query, top_cands, "ask", None, best_score,
                           f"MOD-ALMM: '{query}' fits {len(tied) + 1} ALMM models equally via {mode_tag} [{diag}]: {names}; "
                           "ask which one rather than guess.")
        out["tied_refs"] = [best_row["ref_id"], *(r["ref_id"] for r in tied)]
        return out
    chosen = best_row["ref_id"] if decision == "match" else None
    return _build_match(match_id, "almm_model", query, top_cands, decision, chosen, best_score, f"MOD-ALMM: top candidate {best_row['ref_id']} ({_format_almm_doc(best_row)}) via {mode_tag} [{diag}], score={best_score:.4f}.")


def resolve_almm_ties(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A tied ALMM ask is settled only by another item in the same case that matched one of the tied models outright
    (e.g. the DCR undertaking names the exact model); the explanation cites that item. Otherwise it stays an ask."""
    firm = {m["chosen"]: m["match_id"] for m in matches
            if m.get("kind") == "almm_model" and m.get("decision") == "match" and m.get("chosen")}
    out = []
    for m in matches:
        tied = m.pop("tied_refs", None)
        hits = [r for r in (tied or []) if r in firm]
        if len(hits) == 1:
            m = {**m, "decision": "match", "chosen": hits[0],
                 "explanation": m["explanation"].replace("ask which one rather than guess.",
                                                         f"settled as {hits[0]} by {firm[hits[0]]}, which names that model exactly.")}
        out.append(m)
    return out


def _pair_ed1_serials(anchor_set: set[str], other_set: set[str]) -> list[str] | None:
    only_a = sorted(anchor_set - other_set)
    only_b = sorted(other_set - anchor_set)
    if not only_a or len(only_a) != len(only_b):
        return None
    unmatched_b = list(only_b)
    pairs: list[str] = []
    for sa in only_a:
        ed1_idx = next((i for i, sb in enumerate(unmatched_b) if Levenshtein.distance(sa, sb) == 1), None)
        if ed1_idx is None:
            return None
        pairs.append(f"{sa} vs {unmatched_b.pop(ed1_idx)}")
    return pairs


def _compare_serial_sets(
    norm_lists: list[tuple[str, str, list[str]]],
    raw_query: str,
    candidates: list[dict[str, Any]],
    match_id: str,
) -> dict[str, Any]:
    anchor_id, anchor_src, anchor_sers = norm_lists[0]
    anchor_set = set(anchor_sers)
    ed1_notes: list[str] = []
    for iid, src, other_sers in norm_lists[1:]:
        other_set = set(other_sers)
        if anchor_set == other_set:
            continue
        pairs = _pair_ed1_serials(anchor_set, other_set)
        if pairs is None:
            only_a, only_b = sorted(anchor_set - other_set), sorted(other_set - anchor_set)
            return _build_match(match_id, "serial_set", raw_query, candidates, "no_match", None, 0.0, f"MOD-SERIALS-DCR: module serial set mismatch between {anchor_src} ({anchor_id}) and {src} ({iid}): only in {anchor_src}={only_a}, only in {src}={only_b}.")
        ed1_notes.append(f"{anchor_src} vs {src}: {'; '.join(pairs)}")
    if ed1_notes:
        return _build_match(match_id, "serial_set", raw_query, candidates, "ask", None, 0.75, f"MOD-SERIALS-DCR: module serial mismatch with edit distance 1 (likely OCR slip): {' | '.join(ed1_notes)}.")
    return _build_match(match_id, "serial_set", raw_query, candidates, "match", f"{len(anchor_sers)}/{len(anchor_sers)} serials", 1.0, f"MOD-SERIALS-DCR: exact module serial set match across {len(norm_lists)} sources ({len(anchor_sers)} serials).")


def _match_module_serials(
    serial_lists: list[tuple[str, str, list[str]]],
    declared_count: int | None,
    match_id: str,
    *,
    count_conflict_note: str | None = None,
) -> dict[str, Any]:
    if not serial_lists:
        return _build_match(match_id, "serial_set", "module_serials", [], "ask", None, 0.0, "MOD-SERIALS-DCR: no module serial numbers extracted from DCR or crew records.")
    norm_lists = [(iid, src, [_norm_id(s) for s in sers if _norm_id(s)]) for iid, src, sers in serial_lists]
    candidates = [{"ref_id": iid, "label": f"{src}: {len(sers)} serials", "score": 1.0} for iid, src, sers in norm_lists]
    for iid, src, sers in norm_lists:
        if len(set(sers)) != len(sers):
            return _build_match(match_id, "serial_set", ",".join(sers), candidates, "no_match", None, 0.0, f"MOD-SERIAL-DUPLICATE: duplicate module serials inside {src} ({iid}).")
    raw_query = ",".join(serial_lists[0][2])
    if count_conflict_note:
        return _build_match(match_id, "serial_set", raw_query, candidates, "no_match", None, 0.0, f"MOD-SERIALS-DCR: {count_conflict_note}")
    if declared_count is not None:
        bad = [(iid, src, len(sers)) for iid, src, sers in norm_lists if len(sers) != declared_count]
        if bad:
            detail = ", ".join(f"{src} ({iid}) has {cnt}" for iid, src, cnt in bad)
            return _build_match(match_id, "serial_set", raw_query, candidates, "no_match", None, 0.0, f"MOD-SERIALS-DCR: module serial count != declared module_count {declared_count} ({detail}).")
    if len(norm_lists) == 1:
        iid, src, sers = norm_lists[0]
        return _build_match(match_id, "serial_set", raw_query, candidates, "match", f"{len(sers)}/{len(sers)} serials", 0.95, f"MOD-SERIALS-DCR: {len(sers)} unique module serials in {src} ({iid}) match module count.")
    return _compare_serial_sets(norm_lists, raw_query, candidates, match_id)


def _match_inverter_serials(
    inv_entries: list[tuple[str, str, str]],
    match_id: str,
    unverified_inv: list[tuple[str, str, float, Any, list[str]]] | None = None,
) -> dict[str, Any]:
    unverified = unverified_inv or []
    if unverified:
        candidates = [{"ref_id": iid, "label": f"{src}: {val}", "score": 1.0} for iid, src, val in inv_entries]
        for iid, val, conf, _, _ in unverified:
            candidates.append(
                {
                    "ref_id": iid,
                    "label": f"inverter_label (unverified): {val or 'missing'}",
                    "score": round(max(0.0, min(1.0, conf)), 4),
                }
            )
        unique_verified = list(dict.fromkeys(_norm_id(val) for _, _, val in inv_entries))
        if len(unique_verified) > 1 and not (
            len(unique_verified) == 2 and Levenshtein.distance(unique_verified[0], unique_verified[1]) == 1
        ):
            return _build_match(
                match_id,
                "serial_set",
                inv_entries[0][2],
                candidates,
                "no_match",
                None,
                0.0,
                f"Inverter serial mismatch across sources: {', '.join(v for _, _, v in inv_entries)}.",
            )
        query = next((val for _, val, _, _, _ in unverified if val), None) or (
            inv_entries[0][2] if inv_entries else "inverter_serial"
        )
        details = "; ".join(
            f"{iid} (ocr_agree={agree}, conf={conf:.2f}, issues={','.join(iss) or 'none'})"
            for iid, _, conf, agree, iss in unverified
        )
        best_conf = round(max((max(0.0, min(1.0, c)) for _, _, c, _, _ in unverified), default=0.0), 4)
        return _build_match(
            match_id,
            "serial_set",
            query,
            candidates,
            "ask",
            None,
            best_conf,
            f"PH-INVERTER-SERIAL: unverified inverter_label read {details}; ask for clearer close-up.",
        )
    if not inv_entries:
        return _build_match(match_id, "serial_set", "inverter_serial", [], "ask", None, 0.0, "No inverter serial extracted from inverter_label photo or crew messages.")
    candidates = [{"ref_id": iid, "label": f"{src}: {val}", "score": 1.0} for iid, src, val in inv_entries]
    unique_vals = list(dict.fromkeys(_norm_id(val) for _, _, val in inv_entries))
    if len(unique_vals) == 1:
        canonical = inv_entries[0][2]
        conf = 0.95 if len(inv_entries) == 1 else 1.0
        return _build_match(match_id, "serial_set", canonical, candidates, "match", canonical, conf, f"Inverter serial '{canonical}' verified across {len(inv_entries)} source(s).")
    if len(unique_vals) == 2 and Levenshtein.distance(unique_vals[0], unique_vals[1]) == 1:
        return _build_match(match_id, "serial_set", inv_entries[0][2], candidates, "ask", None, 0.75, f"Inverter serials differ by edit distance 1 (likely OCR slip): {inv_entries[0][2]} vs {inv_entries[1][2]}.")
    return _build_match(match_id, "serial_set", inv_entries[0][2], candidates, "no_match", None, 0.0, f"Inverter serial mismatch across sources: {', '.join(v for _, _, v in inv_entries)}.")


def _collect_names(fields_records: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    name_entries: list[tuple[str, str, str]] = []
    for rec in fields_records:
        fields = rec.get("fields")
        if not isinstance(fields, dict):
            continue
        for key in ("name", "holder_name", "name_native"):
            cand = _field_text(fields, key, str_only=True)
            if cand:
                name_entries.append((str(rec.get("item_id", "")), str(rec.get("doc_type", "")), cand))
                break
    return name_entries


def _collect_almm_queries(fields_records: list[dict[str, Any]]) -> list[tuple[str, str, str | None]]:
    queries: list[tuple[str, str, str | None]] = []
    for rec in fields_records:
        fields = rec.get("fields")
        if not isinstance(fields, dict):
            continue
        make_val = _field_text(fields, "module_make")
        model_val = _field_text(fields, "module_model")
        if not make_val and not model_val:
            continue
        if make_val and model_val:
            query = model_val if make_val.lower() in model_val.lower() else f"{make_val} {model_val}"
        else:
            query = model_val or make_val or ""
        queries.append((str(rec.get("item_id", "")), query, make_val))
    return queries


def _collect_serial_inputs(
    fields_records: list[dict[str, Any]],
    photo_checks: list[dict[str, Any]],
    *,
    ocr_serial_min_conf: float = 0.80,
) -> tuple[
    list[tuple[str, str, list[str]]],
    int | None,
    str | None,
    list[tuple[str, str, str]],
    list[tuple[str, str, float, Any, list[str]]],
]:
    mod_lists: list[tuple[str, str, list[str]]] = []
    counts: list[tuple[str, str, int]] = []
    inv_entries: list[tuple[str, str, str]] = []
    unverified_inv: list[tuple[str, str, float, Any, list[str]]] = []
    for rec in fields_records:
        iid, dt = str(rec.get("item_id", "")), str(rec.get("doc_type", ""))
        fields = rec.get("fields")
        if not isinstance(fields, dict):
            continue
        mc_entry = _field_entry(fields, "module_count")
        mc = mc_entry.get("normalized") if mc_entry is not None else None
        if isinstance(mc, int) and not isinstance(mc, bool):
            counts.append((iid, dt, mc))
        ser_entry = _field_entry(fields, "module_serials")
        raw_sers = (ser_entry.get("normalized") or ser_entry.get("value")) if ser_entry else None
        if isinstance(raw_sers, list) and raw_sers:
            mod_lists.append((iid, dt, [str(s) for s in raw_sers]))
        elif isinstance(raw_sers, str) and raw_sers.strip():
            parts = [p.strip() for p in re.split(r"[,\s]+", raw_sers) if p.strip()]
            if parts:
                mod_lists.append((iid, dt, parts))
        inv_val = _field_text(fields, "inverter_serial", str_only=True)
        if inv_val:
            inv_entries.append((iid, dt, inv_val))
    for pc in photo_checks:
        if pc.get("photo_type") != "inverter_label":
            continue
        iid = str(pc.get("item_id", ""))
        serial_obj = pc.get("serial")
        issues = [str(x) for x in (pc.get("issues") or [])]
        val = str(serial_obj.get("value") or "").strip() if isinstance(serial_obj, dict) else ""
        conf_raw = serial_obj.get("conf", 0.0) if isinstance(serial_obj, dict) else 0.0
        conf = float(conf_raw) if isinstance(conf_raw, (int, float)) and not isinstance(conf_raw, bool) else 0.0
        ocr_agree = serial_obj.get("ocr_agree") if isinstance(serial_obj, dict) else None
        verified = (
            bool(val)
            and ocr_agree is True
            and conf >= ocr_serial_min_conf
            and "ocr_disagreement" not in issues
            and "missing_serial" not in issues
        )
        if verified:
            inv_entries.append((iid, "inverter_label", val))
        else:
            unverified_inv.append((iid, val, conf, ocr_agree, issues))
    unique_counts = list(dict.fromkeys(c for _, _, c in counts))
    conflict = f"conflicting module_count values ({', '.join(f'{dt}={c}' for _, dt, c in counts)})." if len(unique_counts) > 1 else None
    declared = unique_counts[0] if len(unique_counts) == 1 else None
    return mod_lists, declared, conflict, inv_entries, unverified_inv


def _load_case_inputs(
    case_id: str,
    base_root: Path,
    fields_path: Path | None,
    photo_checks_path: Path | None,
    readings_path: Path | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    f_path = fields_path or (base_root / "runs" / case_id / "fields.json")
    if not f_path.is_file():
        raise FileNotFoundError(f"Missing extracted fields file: {f_path}")
    p_path = photo_checks_path or (base_root / "runs" / case_id / "photo_checks.json")
    if photo_checks_path is not None and not p_path.is_file():
        raise FileNotFoundError(f"Missing photo checks file: {p_path}")
    r_path = readings_path or (base_root / "runs" / case_id / "readings.json")
    if readings_path is not None and not r_path.is_file():
        raise FileNotFoundError(f"Missing readings file: {r_path}")
    return (
        _load_json_list(f_path),
        _load_json_list(p_path) if p_path.is_file() else [],
        _load_json_list(r_path) if r_path.is_file() else [],
    )


def match_case(
    case_id: str,
    fields_path: Path | None = None,
    photo_checks_path: Path | None = None,
    readings_path: Path | None = None,
    out_path: Path | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    """Run Stage-8 matchers and write schema-validated runs/<case_id>/matches.json."""
    base_root = root or DEFAULT_ROOT
    fields_records, photo_checks, readings = _load_case_inputs(
        case_id, base_root, fields_path, photo_checks_path, readings_path
    )
    thresholds = _load_yaml(base_root, "config/thresholds.yaml")
    reranker_opt = bool(_load_yaml(base_root, "config/models.yaml").get("reranker", {}).get("optional", True))
    almm_rows = _load_almm_csv(base_root)
    sie = SIE(case_id=case_id, stage="match")
    matches = [
        match_names(_collect_names(fields_records), sie=sie, thresholds=thresholds, match_id=f"{case_id}:name"),
        match_consumer_no(fields_records, photo_checks, readings, thresholds, match_id=f"{case_id}:consumer_no"),
    ]
    row_cache: dict[str, list[float]] = {}
    almm_queries = _collect_almm_queries(fields_records)
    if not almm_queries:
        matches.append(match_almm_model("", almm_rows, sie, thresholds, f"{case_id}:almm_model", row_emb_cache=row_cache, reranker_optional=reranker_opt))
    else:
        for iid, q, d_make in almm_queries:
            matches.append(match_almm_model(q, almm_rows, sie, thresholds, f"{case_id}:almm_model:{iid}", row_emb_cache=row_cache, reranker_optional=reranker_opt, declared_make=d_make))
    matches = resolve_almm_ties(matches)
    ocr_serial_min = float(thresholds.get("ocr_serial_min_conf", 0.80))
    mod_lists, declared_cnt, cnt_conflict, inv_entries, unverified_inv = _collect_serial_inputs(
        fields_records, photo_checks, ocr_serial_min_conf=ocr_serial_min
    )
    matches.append(_match_module_serials(mod_lists, declared_cnt, f"{case_id}:serial_set:modules", count_conflict_note=cnt_conflict))
    matches.append(_match_inverter_serials(inv_entries, f"{case_id}:serial_set:inverter", unverified_inv=unverified_inv))
    _validate_matches(matches, base_root)
    target = out_path or (base_root / "runs" / case_id / "matches.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(matches, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return matches
