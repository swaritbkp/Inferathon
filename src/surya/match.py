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
_MODEL_CODE_RE = re.compile(r"\b([A-Z]{2}-?[MTH]\d{3}(?:-[A-Z0-9]{1,4})?)\b", re.IGNORECASE)
_CODE_WATT_RE = re.compile(r"[A-Z]{2}-?[MTH](\d{3})", re.IGNORECASE)
_CODE_CELL_RE = re.compile(r"[A-Z]{2}-?([MTH])\d{3}", re.IGNORECASE)
_METER_LINE_RE = re.compile(r"meter\s*(?:no\.?|number|#)?\s*[:=#-]\s*([A-Z0-9-]+)", re.IGNORECASE)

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


def _transliterate_devanagari(text: str) -> str:
    """Transliterate Devanagari text to approximate Latin using a small rule table."""
    text = text.translate(_DEVA_DIGITS)
    out: list[str] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[ch])
            i += 1
        elif ch in _DEVA_CONSONANTS:
            out.append(_DEVA_CONSONANTS[ch])
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt == "\u094d":  # halant suppresses inherent schwa
                i += 2
            elif nxt in _DEVA_MATRAS:
                out.append(_DEVA_MATRAS[nxt])
                i += 2
            elif nxt in _DEVA_SIGNS:
                out.append("a" + _DEVA_SIGNS[nxt])
                i += 2
            elif nxt and ("\u0900" <= nxt <= "\u097f") and nxt not in ("।", "॥"):
                # Keep schwa on first consonant of a word unless next is also word-final
                if i == 0 or text[i - 1].isspace():
                    out.append("a")
                i += 1
            else:
                i += 1
        elif ch in _DEVA_MATRAS:
            out.append(_DEVA_MATRAS[ch])
            i += 1
        elif ch in _DEVA_SIGNS:
            out.append(_DEVA_SIGNS[ch])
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
    t = re.sub(r"(.)\1+", r"\1", t)
    return t


def _normalize_name_tokens(raw: str) -> list[str]:
    s = _transliterate_devanagari(raw) if _has_devanagari(raw) else raw
    s = _RELATION_SUFFIX_RE.sub("", s)
    s = s.replace(".", " ")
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
    if sim >= 0.80:
        return sim, f"{t1}~{t2}"
    return 0.0, None


def _score_name_pair(
    name_a: str,
    name_b: str,
    emb_a: list[float],
    emb_b: list[float],
    name_accept: float,
) -> tuple[float, list[str], bool]:
    toks_a = _normalize_name_tokens(name_a)
    toks_b = _normalize_name_tokens(name_b)
    if not toks_a or not toks_b:
        return 0.0, [], False

    if ("singh" in toks_a and "kaur" in toks_b) or ("kaur" in toks_a and "singh" in toks_b):
        return 0.25, ["gender-marker conflict (Singh vs Kaur)"], True

    shorter, longer = (toks_a, toks_b) if len(toks_a) <= len(toks_b) else (toks_b, toks_a)
    used_longer: set[int] = set()
    matched_notes: list[str] = []
    match_scores: list[float] = []
    unmatched_shorter: list[str] = []
    full_word_matched = False
    aligned_shorter = list(shorter)
    aligned_longer = list(longer)
    used_initial = False

    for s_idx, t_s in enumerate(shorter):
        best_idx = -1
        best_sc = 0.0
        best_note: str | None = None
        for idx, t_l in enumerate(longer):
            if idx in used_longer:
                continue
            sc, note = _token_match_score(t_s, t_l)
            if sc > best_sc:
                best_sc = sc
                best_idx = idx
                best_note = note
        if best_idx >= 0 and best_sc > 0.0:
            used_longer.add(best_idx)
            match_scores.append(best_sc)
            if best_note:
                matched_notes.append(best_note)
            t_l = longer[best_idx]
            if len(t_s) > 1 and len(t_l) > 1:
                full_word_matched = True
            elif len(t_s) == 1 and len(t_l) > 1:
                aligned_shorter[s_idx] = t_l
                used_initial = True
            elif len(t_l) == 1 and len(t_s) > 1:
                aligned_longer[best_idx] = t_s
                used_initial = True
        else:
            unmatched_shorter.append(t_s)

    unmatched_longer = [
        t for idx, t in enumerate(longer) if idx not in used_longer and t not in _OPTIONAL_NAME_TOKENS
    ]
    unmatched_shorter_core = [t for t in unmatched_shorter if t not in _OPTIONAL_NAME_TOKENS]
    has_conflict = bool(unmatched_shorter_core and unmatched_longer)

    align_avg = sum(match_scores) / len(shorter)
    extra_penalty = 0.03 * len([t for idx, t in enumerate(longer) if idx not in used_longer])
    align_score = max(0.0, align_avg - extra_penalty)

    tsr_raw = fuzz.token_set_ratio(" ".join(aligned_shorter), " ".join(aligned_longer)) / 100.0
    tsr_phon = fuzz.token_set_ratio(
        " ".join(_phonetic_token(t) for t in aligned_shorter),
        " ".join(_phonetic_token(t) for t in aligned_longer),
    ) / 100.0
    tsr = max(tsr_raw, tsr_phon) * (0.96 if used_initial else 1.0)

    fuzzy_initial = 0.45 * tsr + 0.55 * align_score
    cos = max(0.0, _cosine_sim(emb_a, emb_b))
    combined = 0.80 * fuzzy_initial + 0.20 * cos

    if has_conflict:
        combined = min(combined, max(0.0, name_accept - 0.15))
    elif not full_word_matched:
        combined = min(combined, max(0.0, name_accept - 0.10))
    return round(min(1.0, combined), 4), matched_notes, has_conflict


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
        return {
            "match_id": match_id,
            "kind": "name",
            "query": "",
            "candidates": [],
            "decision": "no_match",
            "chosen": None,
            "confidence": 0.0,
            "explanation": "No applicant names extracted from case documents.",
        }

    if len(name_entries) == 1:
        item_id, doc_type, val = name_entries[0]
        return {
            "match_id": match_id,
            "kind": "name",
            "query": val,
            "candidates": [{"ref_id": item_id, "label": f"{doc_type}: {val}", "score": 1.0}],
            "decision": "ask",
            "chosen": None,
            "confidence": 0.0,
            "explanation": f"Only one document name found ({doc_type}: {val}); need >= 2 documents to verify.",
        }

    # Anchor = fullest name (most non-initial tokens), then frequency, then doc priority
    counts: dict[str, int] = {}
    for _, _, name in name_entries:
        counts[name] = counts.get(name, 0) + 1

    def _anchor_key(entry: tuple[str, str, str]) -> tuple[int, int, int]:
        _, doc_type, name = entry
        toks = _normalize_name_tokens(name)
        full_toks = sum(1 for t in toks if len(t) > 1)
        return (-full_toks, -counts[name], _DOC_ANCHOR_PRIORITY.get(doc_type, 99))

    anchor_item, anchor_doc, anchor_name = min(name_entries, key=_anchor_key)

    emb_cache: dict[str, list[float]] = {}
    for _, _, raw_name in name_entries:
        if raw_name not in emb_cache:
            emb_cache[raw_name] = sie.embed("embedder", raw_name)

    anchor_emb = emb_cache[anchor_name]
    candidates: list[dict[str, Any]] = []
    pair_scores: list[float] = []
    token_notes: list[str] = []
    any_conflict = False

    for item_id, doc_type, val in name_entries:
        if item_id == anchor_item and val == anchor_name:
            sc, notes, conflict = 1.0, ["anchor"], False
        else:
            sc, notes, conflict = _score_name_pair(anchor_name, val, anchor_emb, emb_cache[val], name_accept)
        candidates.append({"ref_id": item_id, "label": f"{doc_type}: {val}", "score": sc})
        pair_scores.append(sc)
        if notes and notes != ["anchor"]:
            token_notes.append(f"{doc_type}({', '.join(notes)})")
        any_conflict = any_conflict or conflict

    confidence = round(min(pair_scores), 4)
    if confidence >= name_accept and not any_conflict:
        decision = "match"
        chosen: str | None = anchor_name
    elif confidence >= match_ask:
        decision = "ask"
        chosen = None
    else:
        decision = "no_match"
        chosen = None

    summary_names = "; ".join(f"{dt}={val}" for _, dt, val in name_entries)
    details = "; ".join(token_notes) if token_notes else "exact"
    explanation = f"Anchor {anchor_doc}='{anchor_name}' vs [{summary_names}]. Matched tokens: {details}."
    if any_conflict:
        explanation += " Conflicting surname/token detected; refusing auto-match."

    return {
        "match_id": match_id,
        "kind": "name",
        "query": anchor_name,
        "candidates": candidates,
        "decision": decision,
        "chosen": chosen,
        "confidence": confidence,
        "explanation": explanation,
    }


def _norm_id(val: Any) -> str:
    return re.sub(r"[\s-]+", "", str(val or "").strip()).upper()


def match_consumer_no(
    fields_records: list[dict[str, Any]],
    photo_checks: list[dict[str, Any]],
    readings: list[dict[str, Any]],
    thresholds: dict[str, Any],
    match_id: str,
) -> dict[str, Any]:
    """Cross-check consumer_no fields against meter_no values (DOC-CONSUMER-NO)."""
    _ = thresholds
    consumer_entries: list[tuple[str, str, str]] = []
    meter_entries: list[tuple[str, str, str]] = []

    for rec in fields_records:
        item_id = str(rec.get("item_id", ""))
        doc_type = str(rec.get("doc_type", ""))
        fields = rec.get("fields", {})
        if not isinstance(fields, dict):
            continue
        if "consumer_no" in fields:
            val = fields["consumer_no"].get("normalized") or fields["consumer_no"].get("value")
            if val is not None and str(val).strip():
                consumer_entries.append((item_id, doc_type, str(val).strip()))
        if "meter_no" in fields:
            val = fields["meter_no"].get("normalized") or fields["meter_no"].get("value")
            if val is not None and str(val).strip():
                meter_entries.append((item_id, doc_type, str(val).strip()))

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

    if not consumer_entries:
        return {
            "match_id": match_id,
            "kind": "consumer_no",
            "query": "",
            "candidates": [],
            "decision": "no_match",
            "chosen": None,
            "confidence": 0.0,
            "explanation": "DOC-CONSUMER-NO: no consumer_no field extracted from documents.",
        }

    meter_by_norm = {_norm_id(val): (item_id, src, val) for item_id, src, val in meter_entries if _norm_id(val)}
    candidates = [
        {"ref_id": item_id, "label": f"{src}: {val}", "score": 1.0} for item_id, src, val in consumer_entries
    ]

    # Hard check: any consumer_no holding a meter_no -> DOC-CONSUMER-NO hold
    for item_id, src, val in consumer_entries:
        norm_val = _norm_id(val)
        if norm_val in meter_by_norm:
            m_item, m_src, m_val = meter_by_norm[norm_val]
            return {
                "match_id": match_id,
                "kind": "consumer_no",
                "query": val,
                "candidates": candidates,
                "decision": "no_match",
                "chosen": None,
                "confidence": 0.0,
                "explanation": (
                    f"DOC-CONSUMER-NO hold: consumer_no on {src} ({item_id}) equals meter number "
                    f"'{m_val}' from {m_src} ({m_item}); meter-number swap detected."
                ),
            }

    unique_norm = {_norm_id(val): val for _, _, val in consumer_entries}
    if len(unique_norm) == 1:
        canonical = next(iter(unique_norm.values()))
        unique_meters = list(dict.fromkeys(v for _, _, v in meter_entries))
        meter_note = f" Distinct from meter_no ({', '.join(unique_meters[:2])})." if unique_meters else ""
        return {
            "match_id": match_id,
            "kind": "consumer_no",
            "query": canonical,
            "candidates": candidates,
            "decision": "match",
            "chosen": canonical,
            "confidence": 1.0,
            "explanation": f"DOC-CONSUMER-NO: consumer_no '{canonical}' agrees across {len(consumer_entries)} source(s).{meter_note}",
        }

    vals_list = list(unique_norm.keys())
    if len(vals_list) == 2 and Levenshtein.distance(vals_list[0], vals_list[1]) == 1:
        return {
            "match_id": match_id,
            "kind": "consumer_no",
            "query": consumer_entries[0][2],
            "candidates": candidates,
            "decision": "ask",
            "chosen": None,
            "confidence": 0.70,
            "explanation": (
                f"DOC-CONSUMER-NO: consumer_no values differ by edit distance 1 "
                f"({', '.join(v for _, _, v in consumer_entries)}); ask to confirm."
            ),
        }

    return {
        "match_id": match_id,
        "kind": "consumer_no",
        "query": consumer_entries[0][2],
        "candidates": candidates,
        "decision": "no_match",
        "chosen": None,
        "confidence": 0.0,
        "explanation": (
            f"DOC-CONSUMER-NO: conflicting consumer_no values across documents "
            f"({', '.join(f'{src}={v}' for _, src, v in consumer_entries)})."
        ),
    }


def _parse_module_query(query: str, makers: set[str]) -> dict[str, Any]:
    q_up = query.upper()
    q_low = query.lower()

    model_code: str | None = None
    m_code = _MODEL_CODE_RE.search(q_up)
    if m_code:
        model_code = m_code.group(1).upper()

    wp: int | None = None
    if model_code:
        m_cw = _CODE_WATT_RE.search(model_code)
        if m_cw:
            wp = int(m_cw.group(1))
    if wp is None:
        m_w = _WATT_STANDALONE_RE.search(q_low)
        if m_w:
            wp = int(m_w.group(1))

    cell_type: str | None = None
    if "topcon" in q_low:
        cell_type = "TOPCON"
    elif "hjt" in q_low or "n-type" in q_low or "ntype" in q_low:
        cell_type = "N-TYPE HJT"
    elif "mono" in q_low:
        cell_type = "MONO-PERC"
    elif model_code:
        m_ct = _CODE_CELL_RE.search(model_code)
        if m_ct:
            cell_map = {"M": "MONO-PERC", "T": "TOPCON", "H": "N-TYPE HJT"}
            cell_type = cell_map.get(m_ct.group(1).upper())

    maker: str | None = None
    for mk in sorted(makers, key=len, reverse=True):
        if mk in q_up:
            maker = mk
            break

    return {"wp": wp, "cell_type": cell_type, "maker": maker, "model_code": model_code}


def _format_almm_doc(row: dict[str, str]) -> str:
    return f"{row['maker']} {row['model_code']} {row['wp']}W {row['cell_type']}"


def match_almm_model(
    query: str,
    almm_rows: list[dict[str, str]],
    sie: SIE,
    thresholds: dict[str, Any],
    match_id: str,
    *,
    row_emb_cache: dict[str, list[float]] | None = None,
    reranker_optional: bool = True,
) -> dict[str, Any]:
    """Match a messy module description/code against mock ALMM using bge-m3 -> reranker + hard checks."""
    match_accept = float(thresholds.get("match_accept", 0.85))
    match_ask = float(thresholds.get("match_ask", 0.60))

    if not query.strip():
        return {
            "match_id": match_id,
            "kind": "almm_model",
            "query": query,
            "candidates": [],
            "decision": "ask",
            "chosen": None,
            "confidence": 0.0,
            "explanation": "No module make/model text available to match against ALMM.",
        }

    q_emb = sie.embed("embedder", query)
    cache = row_emb_cache if row_emb_cache is not None else {}

    scored_rows: list[tuple[float, dict[str, str], str]] = []
    for row in almm_rows:
        doc_str = _format_almm_doc(row)
        if doc_str not in cache:
            cache[doc_str] = sie.embed("embedder", doc_str)
        cos = max(0.0, _cosine_sim(q_emb, cache[doc_str]))
        scored_rows.append((cos, row, doc_str))

    scored_rows.sort(key=lambda x: (-x[0], x[1]["ref_id"]))
    top20 = scored_rows[:20]
    top20_docs = [item[2] for item in top20]

    used_reranker = True
    try:
        rerank_scores = sie.rerank("reranker", query, top20_docs)
    except (NotImplementedError, SIEReplayMissing, RuntimeError):
        if not reranker_optional:
            raise
        used_reranker = False
        rerank_scores = [item[0] for item in top20]

    makers = {r["maker"].upper() for r in almm_rows if r.get("maker")}
    q_attrs = _parse_module_query(query, makers)

    candidates_out: list[dict[str, Any]] = []
    passing: list[tuple[float, dict[str, str], str]] = []
    reject_reasons: list[str] = []

    for (cos, row, _), r_score in zip(top20, rerank_scores, strict=True):
        c_wp = int(row["wp"])
        c_cell = row["cell_type"].upper()
        c_maker = row["maker"].upper()
        c_code = row["model_code"].upper()

        hard_fail: str | None = None
        code_slip = False
        if q_attrs["wp"] is not None and c_wp != q_attrs["wp"]:
            hard_fail = f"wattage mismatch (query {q_attrs['wp']}W vs {row['ref_id']} {c_wp}W)"
        elif q_attrs["cell_type"] is not None and c_cell != q_attrs["cell_type"]:
            hard_fail = f"cell_type mismatch (query {q_attrs['cell_type']} vs {row['ref_id']} {c_cell})"
        elif q_attrs["maker"] is not None and c_maker != q_attrs["maker"]:
            hard_fail = f"maker mismatch (query {q_attrs['maker']} vs {row['ref_id']} {c_maker})"
        elif q_attrs["model_code"] is not None:
            nq = _norm_id(q_attrs["model_code"])
            nc = _norm_id(c_code)
            if nq != nc:
                if Levenshtein.distance(nq, nc) == 1:
                    code_slip = True
                else:
                    hard_fail = f"model_code mismatch ({q_attrs['model_code']} vs {c_code})"

        if hard_fail:
            reject_reasons.append(hard_fail)
            candidates_out.append({"ref_id": row["ref_id"], "label": _format_almm_doc(row), "score": 0.0})
            continue

        # Attribute alignment boost for hard-checked matches
        attr_score = 0.0
        if q_attrs["model_code"] and _norm_id(q_attrs["model_code"]) == _norm_id(c_code):
            attr_score = 1.0
        else:
            hits = 0
            checks = 0
            for attr_key, row_val in (("maker", c_maker), ("wp", c_wp), ("cell_type", c_cell)):
                if q_attrs[attr_key] is not None:
                    checks += 1
                    if q_attrs[attr_key] == row_val:
                        hits += 1
            attr_score = (hits / checks) if checks else cos
            if "half" in query.lower() and c_code.endswith("-HC"):
                attr_score = min(1.0, attr_score + 0.05)

        base_model_score = r_score if used_reranker else cos
        final_score = round(min(1.0, 0.70 * base_model_score + 0.30 * attr_score), 4)
        if code_slip:
            final_score = min(final_score, max(0.0, match_accept - 0.10))

        candidates_out.append({"ref_id": row["ref_id"], "label": _format_almm_doc(row), "score": final_score})
        passing.append((final_score, row, f"rerank={r_score:.3f}, cos={cos:.3f}, code_slip={code_slip}"))

    candidates_out.sort(key=lambda c: -c["score"])
    top_candidates = candidates_out[:5]

    if not passing:
        reason = reject_reasons[0] if reject_reasons else "no compatible ALMM candidate"
        return {
            "match_id": match_id,
            "kind": "almm_model",
            "query": query,
            "candidates": top_candidates,
            "decision": "no_match",
            "chosen": None,
            "confidence": 0.0,
            "explanation": f"ALMM hard check failed for '{query}': {reason}.",
        }

    passing.sort(key=lambda x: (-x[0], x[1]["ref_id"]))
    best_score, best_row, diag = passing[0]
    if best_score >= match_accept:
        decision = "match"
        chosen: str | None = best_row["ref_id"]
    elif best_score >= match_ask:
        decision = "ask"
        chosen = None
    else:
        decision = "no_match"
        chosen = None

    mode_tag = "bge-m3+reranker" if used_reranker else "bge-m3 fallback"
    explanation = (
        f"Top ALMM candidate {best_row['ref_id']} ({_format_almm_doc(best_row)}) via {mode_tag} "
        f"[{diag}], score={best_score:.4f}."
    )
    return {
        "match_id": match_id,
        "kind": "almm_model",
        "query": query,
        "candidates": top_candidates,
        "decision": decision,
        "chosen": chosen,
        "confidence": best_score,
        "explanation": explanation,
    }


def _match_module_serials(
    serial_lists: list[tuple[str, str, list[str]]],
    declared_count: int | None,
    match_id: str,
) -> dict[str, Any]:
    if not serial_lists:
        return {
            "match_id": match_id,
            "kind": "serial_set",
            "query": "module_serials",
            "candidates": [],
            "decision": "ask",
            "chosen": None,
            "confidence": 0.0,
            "explanation": "No module serial numbers extracted from DCR or crew records.",
        }

    norm_lists: list[tuple[str, str, list[str]]] = [
        (iid, src, [_norm_id(s) for s in sers if _norm_id(s)]) for iid, src, sers in serial_lists
    ]
    candidates = [
        {"ref_id": iid, "label": f"{src}: {len(sers)} serials", "score": 1.0} for iid, src, sers in norm_lists
    ]

    # Duplicate check within any single list
    for iid, src, sers in norm_lists:
        if len(set(sers)) != len(sers):
            return {
                "match_id": match_id,
                "kind": "serial_set",
                "query": ",".join(sers),
                "candidates": candidates,
                "decision": "no_match",
                "chosen": None,
                "confidence": 0.0,
                "explanation": f"MOD-SERIAL-DUPLICATE: duplicate module serials inside {src} ({iid}).",
            }

    if len(norm_lists) == 1:
        iid, src, sers = norm_lists[0]
        raw_sers = serial_lists[0][2]
        if declared_count is not None and len(sers) != declared_count:
            return {
                "match_id": match_id,
                "kind": "serial_set",
                "query": ",".join(raw_sers),
                "candidates": candidates,
                "decision": "no_match",
                "chosen": None,
                "confidence": 0.0,
                "explanation": f"Module serial count {len(sers)} in {src} ({iid}) != module_count {declared_count}.",
            }
        return {
            "match_id": match_id,
            "kind": "serial_set",
            "query": ",".join(raw_sers),
            "candidates": candidates,
            "decision": "match",
            "chosen": f"{len(sers)}/{len(sers)} serials",
            "confidence": 0.95,
            "explanation": f"{len(sers)} unique module serials in {src} ({iid}) match module count.",
        }

    anchor_id, anchor_src, anchor_sers = norm_lists[0]
    anchor_raw_query = ",".join(serial_lists[0][2])
    anchor_set = set(anchor_sers)
    for iid, src, other_sers in norm_lists[1:]:
        other_set = set(other_sers)
        if anchor_set == other_set:
            continue
        only_a = sorted(anchor_set - other_set)
        only_b = sorted(other_set - anchor_set)
        if len(only_a) == len(only_b) and only_a:
            # Check 1-to-1 edit distance == 1 pairing
            unmatched_b = list(only_b)
            all_ed1 = True
            pairs: list[str] = []
            for sa in only_a:
                ed1_idx = next(
                    (idx for idx, sb in enumerate(unmatched_b) if Levenshtein.distance(sa, sb) == 1),
                    None,
                )
                if ed1_idx is None:
                    all_ed1 = False
                    break
                sb = unmatched_b.pop(ed1_idx)
                pairs.append(f"{sa} vs {sb}")
            if all_ed1:
                return {
                    "match_id": match_id,
                    "kind": "serial_set",
                    "query": anchor_raw_query,
                    "candidates": candidates,
                    "decision": "ask",
                    "chosen": None,
                    "confidence": 0.75,
                    "explanation": (
                        f"Module serial mismatch with edit distance 1 (likely OCR slip) between "
                        f"{anchor_src} and {src}: {'; '.join(pairs)}."
                    ),
                }
        return {
            "match_id": match_id,
            "kind": "serial_set",
            "query": anchor_raw_query,
            "candidates": candidates,
            "decision": "no_match",
            "chosen": None,
            "confidence": 0.0,
            "explanation": (
                f"Module serial set mismatch between {anchor_src} ({anchor_id}) and {src} ({iid}): "
                f"only in {anchor_src}={only_a}, only in {src}={only_b}."
            ),
        }

    return {
        "match_id": match_id,
        "kind": "serial_set",
        "query": anchor_raw_query,
        "candidates": candidates,
        "decision": "match",
        "chosen": f"{len(anchor_sers)}/{len(anchor_sers)} serials",
        "confidence": 1.0,
        "explanation": f"Exact module serial set match across {len(norm_lists)} sources ({len(anchor_sers)} serials).",
    }


def _match_inverter_serials(
    inv_entries: list[tuple[str, str, str]],
    match_id: str,
) -> dict[str, Any]:
    if not inv_entries:
        return {
            "match_id": match_id,
            "kind": "serial_set",
            "query": "inverter_serial",
            "candidates": [],
            "decision": "ask",
            "chosen": None,
            "confidence": 0.0,
            "explanation": "No inverter serial extracted from inverter_label photo or crew messages.",
        }

    candidates = [
        {"ref_id": iid, "label": f"{src}: {val}", "score": 1.0} for iid, src, val in inv_entries
    ]
    norm_vals = [_norm_id(val) for _, _, val in inv_entries]
    unique_vals = list(dict.fromkeys(norm_vals))

    if len(unique_vals) == 1:
        canonical = inv_entries[0][2]
        conf = 0.95 if len(inv_entries) == 1 else 1.0
        return {
            "match_id": match_id,
            "kind": "serial_set",
            "query": canonical,
            "candidates": candidates,
            "decision": "match",
            "chosen": canonical,
            "confidence": conf,
            "explanation": f"Inverter serial '{canonical}' verified across {len(inv_entries)} source(s).",
        }

    if len(unique_vals) == 2 and Levenshtein.distance(unique_vals[0], unique_vals[1]) == 1:
        return {
            "match_id": match_id,
            "kind": "serial_set",
            "query": inv_entries[0][2],
            "candidates": candidates,
            "decision": "ask",
            "chosen": None,
            "confidence": 0.75,
            "explanation": (
                f"Inverter serials differ by edit distance 1 (likely OCR slip): "
                f"{inv_entries[0][2]} vs {inv_entries[1][2]}."
            ),
        }

    return {
        "match_id": match_id,
        "kind": "serial_set",
        "query": inv_entries[0][2],
        "candidates": candidates,
        "decision": "no_match",
        "chosen": None,
        "confidence": 0.0,
        "explanation": f"Inverter serial mismatch across sources: {', '.join(v for _, _, v in inv_entries)}.",
    }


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
    f_path = fields_path or (base_root / "runs" / case_id / "fields.json")
    if not f_path.is_file():
        raise FileNotFoundError(f"Missing extracted fields file: {f_path}")

    p_path = photo_checks_path or (base_root / "runs" / case_id / "photo_checks.json")
    if photo_checks_path is not None and not p_path.is_file():
        raise FileNotFoundError(f"Missing photo checks file: {p_path}")

    r_path = readings_path or (base_root / "runs" / case_id / "readings.json")
    if readings_path is not None and not r_path.is_file():
        raise FileNotFoundError(f"Missing readings file: {r_path}")

    fields_records = _load_json_list(f_path)
    photo_checks = _load_json_list(p_path) if p_path.is_file() else []
    readings = _load_json_list(r_path) if r_path.is_file() else []

    thresholds = _load_yaml(base_root, "config/thresholds.yaml")
    models_cfg = _load_yaml(base_root, "config/models.yaml")
    reranker_optional = bool(models_cfg.get("reranker", {}).get("optional", True))
    almm_rows = _load_almm_csv(base_root)

    sie = SIE(case_id=case_id, stage="match")
    matches: list[dict[str, Any]] = []

    # 1. Applicant names across documents
    name_entries: list[tuple[str, str, str]] = []
    for rec in fields_records:
        item_id = str(rec.get("item_id", ""))
        doc_type = str(rec.get("doc_type", ""))
        fields = rec.get("fields", {})
        if not isinstance(fields, dict):
            continue
        raw_name = None
        for key in ("name", "holder_name", "name_native"):
            if key in fields:
                cand = fields[key].get("normalized") or fields[key].get("value")
                if isinstance(cand, str) and cand.strip():
                    raw_name = cand.strip()
                    break
        if raw_name:
            name_entries.append((item_id, doc_type, raw_name))
    matches.append(match_names(name_entries, sie=sie, thresholds=thresholds, match_id=f"{case_id}:name"))

    # 2. Consumer vs. meter number
    matches.append(
        match_consumer_no(
            fields_records=fields_records,
            photo_checks=photo_checks,
            readings=readings,
            thresholds=thresholds,
            match_id=f"{case_id}:consumer_no",
        )
    )

    # 3. Module model(s) -> mock ALMM
    almm_queries: list[tuple[str, str]] = []
    for rec in fields_records:
        item_id = str(rec.get("item_id", ""))
        fields = rec.get("fields", {})
        if not isinstance(fields, dict):
            continue
        make_f = fields.get("module_make", {})
        model_f = fields.get("module_model", {})
        make_val = str(make_f.get("normalized") or make_f.get("value") or "").strip() if isinstance(make_f, dict) else ""
        model_val = str(model_f.get("normalized") or model_f.get("value") or "").strip() if isinstance(model_f, dict) else ""
        if model_val:
            if make_val and make_val.lower() not in model_val.lower():
                query = f"{make_val} {model_val}"
            else:
                query = model_val
            almm_queries.append((item_id, query))

    row_emb_cache: dict[str, list[float]] = {}
    if not almm_queries:
        matches.append(
            match_almm_model(
                query="",
                almm_rows=almm_rows,
                sie=sie,
                thresholds=thresholds,
                match_id=f"{case_id}:almm_model",
                row_emb_cache=row_emb_cache,
                reranker_optional=reranker_optional,
            )
        )
    else:
        for item_id, query in almm_queries:
            matches.append(
                match_almm_model(
                    query=query,
                    almm_rows=almm_rows,
                    sie=sie,
                    thresholds=thresholds,
                    match_id=f"{case_id}:almm_model:{item_id}",
                    row_emb_cache=row_emb_cache,
                    reranker_optional=reranker_optional,
                )
            )

    # 4. Serial sets (module serials + inverter serial)
    module_serial_lists: list[tuple[str, str, list[str]]] = []
    declared_count: int | None = None
    inv_entries: list[tuple[str, str, str]] = []

    for rec in fields_records:
        item_id = str(rec.get("item_id", ""))
        doc_type = str(rec.get("doc_type", ""))
        fields = rec.get("fields", {})
        if not isinstance(fields, dict):
            continue
        if "module_count" in fields and declared_count is None:
            mc = fields["module_count"].get("normalized")
            if isinstance(mc, int):
                declared_count = mc
        if "module_serials" in fields:
            raw_sers = fields["module_serials"].get("normalized") or fields["module_serials"].get("value")
            if isinstance(raw_sers, list) and raw_sers:
                module_serial_lists.append((item_id, doc_type, [str(s) for s in raw_sers]))
            elif isinstance(raw_sers, str) and raw_sers.strip():
                parts = [p.strip() for p in re.split(r"[,\s]+", raw_sers) if p.strip()]
                if parts:
                    module_serial_lists.append((item_id, doc_type, parts))
        if "inverter_serial" in fields:
            inv_val = fields["inverter_serial"].get("normalized") or fields["inverter_serial"].get("value")
            if isinstance(inv_val, str) and inv_val.strip():
                inv_entries.append((item_id, doc_type, inv_val.strip()))

    for pc in photo_checks:
        if pc.get("photo_type") == "inverter_label" and isinstance(pc.get("serial"), dict):
            val = pc["serial"].get("value")
            if val:
                inv_entries.append((str(pc.get("item_id", "")), "inverter_label", str(val).strip()))

    matches.append(
        _match_module_serials(
            module_serial_lists,
            declared_count=declared_count,
            match_id=f"{case_id}:serial_set:modules",
        )
    )
    matches.append(
        _match_inverter_serials(
            inv_entries,
            match_id=f"{case_id}:serial_set:inverter",
        )
    )

    _validate_matches(matches, base_root)
    target = out_path or (base_root / "runs" / case_id / "matches.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(matches, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return matches
