"""The only module that talks to SIE. Serverless only (see rules/sie-usage.md).

Modes (env SIE_MODE): live | replay | record. Tests run in replay.
Call shapes verified live on SIE Serverless with sie-sdk 0.11.6 on 7 Dec 2026 (T0, D-015):
  - `SIEClient()` reads SIE_API_KEY and uses https://api.superlinked.com.
  - OCR (GLM-OCR, LightOnOCR): extract(model, {"images": [path]}) -> entities[0].text (markdown).
  - ASR (Whisper): extract(model, {"audio": path}, options={"language": ..}) -> data.text / data.language.
  - Detection (Grounding DINO, OWLv2): extract(model, {"images": [path]}, labels=[..]) -> objects[].bbox [x, y, w, h].
  - SigLIP only returns embeddings: zero-shot image labels = softmax over image-vs-label-text cosine.
  - GLiNER2 / GLiClass / pii-redact: extract(..., labels=..) -> entities / classifications.
  - Reranker: score() -> scores[] sorted by rank with item_id "item-N".
  - MADLAD: generate("<2xx> text"); Hy-MT2, Qwen3Guard, Qwen3.8 (thinking off): chat_completions.
  - Every result carries request.credits_debited(_decimal); one credit is $0.00001 (POST /v1/estimate usd_per_credit).
`config/models.yaml`: `id` is the logical id (fixture key, price key); `sie` is the served Serverless id.
Fixtures: replay reads `FIXTURES` (synthetic, D-008) or, with SIE_FIXTURES=live, `FIXTURES_LIVE`; record writes `FIXTURES_LIVE`.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
FIXTURES_SYNTHETIC = ROOT / "tests" / "fixtures" / "sie"
FIXTURES_LIVE = ROOT / "tests" / "fixtures" / "sie-live"
FIXTURES = FIXTURES_LIVE if os.getenv("SIE_FIXTURES", "").strip().lower() == "live" else FIXTURES_SYNTHETIC
USD_PER_CREDIT = 1e-5  # live quote from POST /v1/estimate (usd_per_credit 1/100000), 7 Dec 2026
CACHE = ROOT / ".cache" / "sie"
LOG_ROOT: Path | None = None  # call-log root override (sandbox/ sets an ephemeral dir per request); None = ROOT
MODELS = yaml.safe_load((ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))
PRICES = yaml.safe_load((ROOT / "config" / "prices.yaml").read_text(encoding="utf-8")) or {}


class SIEReplayMissing(RuntimeError):
    """Replay mode found no recorded response for this request."""


@dataclass
class CallLog:
    case_id: str
    stage: str
    model: str
    method: str
    latency_ms: int
    input_bytes: int
    cache_hit: bool
    status: str
    retries: int
    cost_usd: float | None
    estimated: bool = False
    ts: str = ""


def model_id(key: str) -> str:
    return MODELS[key]["id"]


def served_id(logical: str) -> str:
    """Serverless model id for a logical id (falls back to the logical id)."""
    for spec in MODELS.values():
        if isinstance(spec, dict) and spec.get("id") == logical:
            return str(spec.get("sie") or logical)
    return logical


def _key(method: str, model: str, payload: Any) -> str:
    blob = json.dumps({"m": method, "model": model, "p": payload}, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:24]


class SIE:
    def __init__(self, case_id: str = "-", stage: str = "-"):
        self.mode = os.getenv("SIE_MODE", "replay")
        self.case_id, self.stage = case_id, stage
        self._client = None
        if self.mode in ("live", "record"):
            if not os.getenv("SIE_API_KEY"):
                raise RuntimeError("SIE_API_KEY is not set in the environment. Set it outside the repo; never commit it.")
            from sie_sdk import SIEClient  # imported only here (tests/test_no_network.py enforces this)

            self._client = SIEClient()

    # ---- public, typed helpers (stages call these, never _call) ----
    def embed(self, key: str, text: str) -> list[float]:
        out = self._call("encode", key, {"text": text})
        return _normalize_embed_response(out)

    def rerank(self, key: str, query: str, docs: list[str]) -> list[float]:
        if not docs:
            return []
        raw = self._call("score", key, {"query": query, "items": docs})
        return _normalize_rerank_response(raw, len(docs))

    def extract(self, key: str, text: str, labels: list[str] | None = None, schema: dict | None = None) -> Any:
        return self._call("extract", key, {"text": text, "labels": labels, "schema": schema})

    def generate(self, key: str, prompt: str, max_new_tokens: int = 400, temperature: float = 0.2) -> str:
        return self._call("generate", key, {"prompt": prompt, "max_new_tokens": max_new_tokens, "temperature": temperature})

    def ocr(self, key: str, image_path: str) -> dict[str, Any]:
        raw = self._call("ocr", key, {"image": _file_digest(image_path), "_path": image_path})
        return _normalize_ocr_response(raw)

    def transcribe(self, key: str, audio_path: str, language: str | None = None) -> dict[str, Any]:
        raw = self._call("transcribe", key, {"audio": _file_digest(audio_path), "_path": audio_path, "language": language})
        return _normalize_asr_response(raw)

    def translate(self, key: str, text: str, target: str) -> str:
        return self._call("translate", key, {"text": text, "target": target})

    def classify_image(self, key: str, image_path: str, labels: list[str]) -> dict[str, float]:
        return self._call("classify_image", key, {"image": _file_digest(image_path), "_path": image_path, "labels": labels})

    def classify_text(self, key: str, text: str, labels: list[str]) -> dict[str, float]:
        return self._call("classify_text", key, {"text": text, "labels": labels})

    def detect(self, key: str, image_path: str, prompts: list[str]) -> list[dict]:
        return self._call("detect", key, {"image": _file_digest(image_path), "_path": image_path, "prompts": prompts})

    def guard(self, key: str, text: str) -> dict:
        return self._call("guard", key, {"text": text})

    def redact(self, key: str, text: str) -> dict[str, Any]:
        raw = self._call("redact", key, {"text": text})
        return _normalize_redact_response(raw, text)

    # ---- internals ----
    def _call(self, method: str, key: str, payload: dict) -> Any:
        model = model_id(key)
        k = _key(method, model, {p: v for p, v in payload.items() if p != "_path"})
        fx = FIXTURES / f"{k}.json"
        if self.mode == "replay":
            if not fx.exists():
                raise SIEReplayMissing(f"No fixture for {method}/{model} ({k}). Record with SIE_MODE=record.")
            record = json.loads(fx.read_text(encoding="utf-8"))
            resp = record["response"]
            cost_src = record if isinstance(record, dict) and _is_number(record.get("cost_usd")) else resp
            cost, is_est = _cost(cost_src, model, method)
            self._log(method, model, 0, payload, True, "replay", 0, cost, estimated=is_est)
            return resp
        CACHE.mkdir(parents=True, exist_ok=True)
        cached = CACHE / f"{k}.json"
        if cached.exists():
            record = json.loads(cached.read_text(encoding="utf-8"))
            if self.mode == "record":
                live_fx = FIXTURES_LIVE / f"{k}.json"
                if not live_fx.exists():
                    FIXTURES_LIVE.mkdir(parents=True, exist_ok=True)
                    live_fx.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
            resp = record["response"]
            cost_src = record if isinstance(record, dict) and _is_number(record.get("cost_usd")) else resp
            cost, is_est = _cost(cost_src, model, method)
            self._log(method, model, 0, payload, True, "cache", 0, cost, estimated=is_est)
            return resp
        t0, retries = time.time(), 0
        while True:
            try:
                resp = self._dispatch(method, model, payload)
                credits = getattr(self, "_last_credits", None)
                break
            except Exception as e:  # narrow once the SDK's exception types are known (T0)
                retries += 1
                wait = _retry_after(e)
                if wait is None or retries >= 5:
                    self._log(method, model, int((time.time() - t0) * 1000), payload, False, f"error:{type(e).__name__}", retries, None)
                    raise
                time.sleep(wait + random.random())
        ms = int((time.time() - t0) * 1000)
        record: dict[str, Any] = {"method": method, "model": model, "served_model": served_id(model), "response": resp,
                                  "replay_source": "live_sie_serverless_D015", "latency_ms": ms}
        if credits is not None:
            record.update(credits=credits, cost_usd=round(credits * USD_PER_CREDIT, 8))
        cached.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        if self.mode == "record":
            FIXTURES_LIVE.mkdir(parents=True, exist_ok=True)
            (FIXTURES_LIVE / f"{k}.json").write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
        cost, is_est = _cost(record if credits is not None else resp, model, method)
        self._log(method, model, ms, payload, False, "ok", retries, cost, estimated=is_est)
        return resp

    def _dispatch(self, method: str, model: str, payload: dict) -> Any:
        """Run one live call; returns the stage-facing shape. Credits debited land in `self._last_credits`."""
        self._credits: list[float] = []
        resp = _jsonable(self._dispatch_raw(method, served_id(model), payload))
        self._last_credits = round(sum(self._credits), 6) if self._credits else None
        return resp

    def _sdk(self, fn: str, *args: Any, **kwargs: Any) -> Any:
        out = _jsonable(getattr(self._client, fn)(*args, **kwargs))
        cr = _credits_of(out)
        if cr is not None:
            self.__dict__.setdefault("_credits", []).append(cr)
        return out

    def _dispatch_raw(self, method: str, model: str, payload: dict) -> Any:
        if method == "encode":
            return {"dense": _first_result(self._sdk("encode", model, {"text": payload["text"]})).get("dense") or []}
        if method == "score":
            res = self._sdk("score", model, {"text": payload["query"]}, [{"text": d} for d in payload["items"]])
            return {"scores": _scores_in_input_order(res, len(payload["items"]))}
        if method == "extract":
            fields = (payload.get("schema") or {}).get("fields")
            if fields:  # our schema is a field list; GLiNER2 reads natural-language labels best
                labels = [_FIELD_LABELS.get(f, f.replace("_", " ")) for f in fields]
                res = _first_result(self._sdk("extract", model, {"text": payload["text"]}, labels=labels))
                back = dict(zip(labels, fields, strict=True))
                return {"entities": _best_entities(res.get("entities") or [], back)}
            res = _first_result(self._sdk("extract", model, {"text": payload["text"]}, labels=payload["labels"]))
            return {"entities": res.get("entities") or []}
        if method == "classify_text":
            res = _first_result(self._sdk("extract", model, {"text": payload["text"]}, labels=payload["labels"]))
            if res.get("classifications"):
                return {str(c["label"]): float(c["score"]) for c in res["classifications"]}
            return _normalize_label_scores(res)
        if method == "classify_image":
            return self._siglip_zero_shot(model, payload["_path"], payload["labels"])
        if method == "generate":  # chat template with thinking off: raw generate spends the budget on reasoning
            out = self._sdk("chat_completions", model, [{"role": "user", "content": payload["prompt"]}],
                            max_tokens=payload["max_new_tokens"], temperature=payload["temperature"],
                            extra_body={"chat_template_kwargs": {"enable_thinking": False}})
            return {"text": _chat_text(out)}
        if method == "ocr":
            if str(payload["_path"]).lower().endswith(".pdf"):  # OCR models take images: one call per rendered page
                pages = [_sdk_ocr_to_dict(self._sdk("extract", model, {"images": [img]}))
                         for img in _pdf_pages(payload["_path"])]
                text = "\n\n".join(p["text"] for p in pages)
                return {"text": text, "markdown": text}
            return _sdk_ocr_to_dict(self._sdk("extract", model, {"images": [payload["_path"]]}))
        if method == "detect":
            return _sdk_objects_to_boxes(self._sdk("extract", model, {"images": [payload["_path"]]},
                                                   labels=payload["prompts"]))
        if method == "transcribe":
            return self._transcribe(model, payload["_path"], payload.get("language"))
        if method == "translate":
            if "madlad" in model.lower():  # MADLAD-400 convention: target-language tag prefix
                out = self._sdk("generate", model, f"<2{payload['target']}> {payload['text']}",
                                max_new_tokens=512, temperature=0.0)
                return {"translation": str(_first_result(out).get("text") or "").strip()}
            lang = {"en": "English", "hi": "Hindi"}.get(payload["target"], payload["target"])
            msg = f"Translate the following segment into {lang}, without additional explanation.\n\n{payload['text']}"
            out = self._sdk("chat_completions", model, [{"role": "user", "content": msg}], max_tokens=512, temperature=0.0)
            return {"translation": _chat_text(out)}
        if method == "guard":  # response moderation: the draft is the assistant turn we are about to send (D-016)
            msgs = [{"role": "user", "content": GUARD_CONTEXT}, {"role": "assistant", "content": payload["text"]}]
            out = self._sdk("chat_completions", model, msgs, max_tokens=64, temperature=0.0)
            return {"text": _chat_text(out)}
        if method == "redact":
            res = _first_result(self._sdk("extract", model, {"text": payload["text"]}))
            return _entities_to_masked(payload["text"], res.get("entities") or [])
        raise NotImplementedError(f"No SDK call shape for '{method}'")

    def _transcribe(self, model: str, path: str, hint: str | None) -> dict[str, Any]:
        """One Whisper call. SIE's Whisper echoes the hinted language and returns `language: null` when unhinted
        (verified live, T00): it does not report a detected language, so Punjabi audio cannot be tagged from it."""
        opts = {"options": {"language": hint}} if hint else {}
        return _sdk_asr_to_dict(self._sdk("extract", model, {"audio": path}, **opts))

    def _siglip_zero_shot(self, model: str, path: str, labels: list[str]) -> dict[str, float]:
        import math

        img = _first_result(self._sdk("encode", model, {"images": [path]})).get("dense") or []
        key = (model, tuple(labels))
        if key not in _LABEL_EMB:
            res = self._sdk("encode", model, [{"text": f"a photo of {lab}"} for lab in labels])
            _LABEL_EMB[key] = [r.get("dense") or [] for r in (res if isinstance(res, list) else [res])]
        sims = [_cos(img, e) for e in _LABEL_EMB[key]]
        top = max(sims) if sims else 0.0
        exps = [math.exp(100.0 * (x - top)) for x in sims]  # CLIP-style temperature over cosine
        tot = sum(exps) or 1.0
        return {lab: round(e / tot, 4) for lab, e in zip(labels, exps, strict=True)}

    def _log(
        self,
        method: str,
        model: str,
        ms: int,
        payload: dict,
        hit: bool,
        status: str,
        retries: int,
        cost: float | None,
        estimated: bool = False,
    ) -> None:
        d = (LOG_ROOT or ROOT) / "runs" / self.case_id
        d.mkdir(parents=True, exist_ok=True)
        size = len(json.dumps(payload, default=str))
        ts = datetime.now(UTC).isoformat(timespec="milliseconds")
        rec = CallLog(self.case_id, self.stage, model, method, ms, size, hit, status, retries, cost, estimated, ts)
        with (d / "sie_calls.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(rec)) + "\n")


def _jsonable(obj: Any) -> Any:
    """Make SDK results (TypedDicts, numpy arrays, dataclasses) safe to cache as JSON."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "tolist"):
        return obj.tolist()
    if hasattr(obj, "__dataclass_fields__"):
        return _jsonable(asdict(obj))
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


GUARD_CONTEXT = ("Draft a WhatsApp message from a rooftop-solar installer's office to a customer or crew member "
                 "about their subsidy paperwork.")
_LABEL_EMB: dict[tuple[str, tuple[str, ...]], list[list[float]]] = {}

# Natural-language labels for GLiNER2 (field name -> label sent to the model).
_FIELD_LABELS = {
    "name": "person name", "name_native": "person name in Hindi", "holder_name": "account holder name",
    "consumer_no": "consumer number", "meter_no": "meter number", "category": "tariff category",
    "sanctioned_load_kw": "sanctioned load", "avg_monthly_units": "average monthly units",
    "address_pin": "pin code", "aadhaar_last4": "aadhaar number", "account_last4": "account number",
    "ifsc": "ifsc code", "module_make": "solar module brand", "module_model": "solar module model",
    "module_wp": "module watt peak rating", "module_count": "number of solar panels",
    "module_serials": "module serial number", "capacity_kw": "system capacity in kilowatts",
    "install_date": "installation date", "inverter_serial": "inverter serial number",
    "inverter_kw": "inverter capacity", "status": "installation status", "problem_type": "problem",
}


def _credits_of(out: Any) -> float | None:
    """Credits debited for one SDK call (batch results repeat the request-level metadata: count it once)."""
    r = _first_result(out)
    req = r.get("request") if isinstance(r.get("request"), dict) else {}
    for src in (req, req.get("usage") or {}, r.get("usage") or {}):
        dec = src.get("credits_debited_decimal") or src.get("credits_charged_decimal")
        if dec is not None:
            try:
                return float(dec)
            except (TypeError, ValueError):
                pass
        for f in ("credits_debited", "credits_charged"):
            if _is_number(src.get(f)):
                return float(src[f])
    return None


def _cos(a: list[float], b: list[float]) -> float:
    import math

    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b, strict=False)) / (na * nb) if na and nb else 0.0


def _scores_in_input_order(res: Any, n: int) -> list[float]:
    out = [0.0] * n
    items = _first_result(res).get("scores") if not isinstance(res, list) else res
    for pos, e in enumerate(items or []):
        if not isinstance(e, dict):
            continue
        idx = e.get("index")
        if idx is None and isinstance(e.get("item_id"), str) and e["item_id"].startswith("item-"):
            idx = int(e["item_id"].split("-", 1)[1])
        idx = pos if idx is None else idx
        if 0 <= idx < n and _is_number(e.get("score")):
            out[idx] = float(e["score"])
    return out


def _best_entities(ents: list[dict[str, Any]], back: dict[str, str]) -> list[dict[str, Any]]:
    """Rename labels to field names; keep the top-scoring span per field, every serial in text order."""
    best: dict[str, dict[str, Any]] = {}
    serials: list[dict[str, Any]] = []
    for e in ents:
        field = back.get(str(e.get("label")))
        if not field or e.get("text") is None:
            continue
        e2 = {**e, "label": field}
        if field == "module_serials":
            serials.append(e2)
        elif field not in best or float(e2.get("score") or 0) > float(best[field].get("score") or 0):
            best[field] = e2
    serials.sort(key=lambda e: e.get("start") or 0)
    return [*best.values(), *serials]


def _pdf_pages(path: str, scale: float = 2.0, max_pages: int = 4) -> list[Any]:
    """Render PDF pages to PIL images (about 144 dpi) for image-only OCR models."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(path)
    try:
        return [pdf[i].render(scale=scale).to_pil().convert("RGB") for i in range(min(len(pdf), max_pages))]
    finally:
        pdf.close()


def _first_result(res: Any) -> dict[str, Any]:
    if isinstance(res, list):
        res = res[0] if res else {}
    return res if isinstance(res, dict) else {}


def _sdk_ocr_to_dict(res: Any) -> dict[str, Any]:
    r = _first_result(res)
    data = r.get("data") if isinstance(r.get("data"), dict) else {}
    text = data.get("markdown") or data.get("text") or data.get("content") or ""
    ents = r.get("entities") or []
    if not text and ents:
        text = "\n".join(str(e.get("text") or "") for e in ents)
    # OCR models return a constant 1.0 "score" for the markdown block: not a calibrated confidence, so drop it.
    scores = [float(e["score"]) for e in ents if _is_number(e.get("score")) and float(e["score"]) < 1.0]
    out: dict[str, Any] = {"text": str(text), "markdown": str(data.get("markdown") or text)}
    if scores:
        out["confidence"] = round(sum(scores) / len(scores), 4)
    return out


def _sdk_objects_to_boxes(res: Any) -> list[dict[str, Any]]:
    boxes = []
    for o in _first_result(res).get("objects") or []:
        x, y, w, h = (float(v) for v in o["bbox"])  # SDK bbox is [x, y, width, height]
        boxes.append({"box": [x, y, x + w, y + h], "score": float(o["score"]), "label": str(o["label"])})
    return boxes


def _sdk_asr_to_dict(res: Any) -> dict[str, Any]:
    r = _first_result(res)
    data = r.get("data") if isinstance(r.get("data"), dict) else {}
    text = data.get("text") or " ".join(str(e.get("text") or "") for e in r.get("entities") or [])
    return {"text": str(text), "language": data.get("language"), "segments": data.get("segments") or []}


def _chat_text(out: Any) -> str:
    r = _first_result(out)
    choices = r.get("choices") or []
    if choices:
        return str(((choices[0] or {}).get("message") or {}).get("content") or "").strip()
    return str(r.get("text") or "").strip()


def _entities_to_masked(text: str, entities: list[dict[str, Any]]) -> dict[str, Any]:
    spans = sorted((e["start"], e["end"]) for e in entities
                    if isinstance(e.get("start"), int) and isinstance(e.get("end"), int))
    merged: list[list[int]] = []
    for a, b in spans:  # pii-redact can return overlapping spans ("account 1234..." and "1234...")
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    masked = text
    for a, b in reversed(merged):
        masked = masked[:a] + "[REDACTED]" + masked[b:]
    return {"masked_text": masked, "entities": [{**e, "masked": "[REDACTED]"} for e in entities]}


def _file_digest(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _retry_after(e: Exception) -> float | None:
    status = getattr(e, "status_code", None) or getattr(getattr(e, "response", None), "status_code", None)
    if status not in (429, 503):
        return None
    hdr = getattr(getattr(e, "response", None), "headers", {}) or {}
    try:
        return float(hdr.get("Retry-After", 5))
    except (TypeError, ValueError):
        return 5.0


def estimate_cost(model: str, method: str = "") -> float | None:
    """Return provisional per-call USD estimate from config/prices.yaml."""
    _ = method
    entry = PRICES.get(model)
    if entry is None and model in MODELS and isinstance(MODELS[model], dict):
        entry = PRICES.get(MODELS[model].get("id", ""))
    if isinstance(entry, dict) and entry.get("price_usd") is not None:
        return float(entry["price_usd"])
    return None


_estimate_cost = estimate_cost


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _normalize_ocr_response(raw: Any) -> dict[str, Any]:
    """Normalize raw OCR str/dict into {'text', 'markdown', 'confidence'}."""
    if isinstance(raw, dict):
        text = raw.get("text")
        markdown = raw.get("markdown")
        text_s = str(text) if str(text or "").strip() else str(markdown or "")
        md_s = str(markdown) if str(markdown or "").strip() else text_s
        raw_conf = raw.get("confidence") if raw.get("confidence") is not None else raw.get("conf")
        conf = float(raw_conf) if _is_number(raw_conf) else (0.9 if text_s.strip() else 0.0)
        return {"text": text_s, "markdown": md_s, "confidence": conf}
    text_s = str(raw or "")
    conf = 0.9 if text_s.strip() else 0.0
    return {"text": text_s, "markdown": text_s, "confidence": conf}


def _normalize_redact_response(raw: Any, original_text: str) -> dict[str, Any]:
    """Normalize raw PII redaction response into {'masked_text', 'entities'}."""
    if isinstance(raw, dict):
        masked = raw.get("masked_text")
        if masked is None:
            masked = raw.get("redacted_text", raw.get("text"))
        if masked is None:
            masked = original_text
        entities = raw.get("entities") if isinstance(raw.get("entities"), list) else raw.get("spans")
        return {"masked_text": str(masked), "entities": list(entities) if isinstance(entities, list) else []}
    if isinstance(raw, str):
        return {"masked_text": raw, "entities": []}
    return {"masked_text": original_text, "entities": []}


def _clamp_unit(val: float) -> float:
    return round(max(0.0, min(1.0, float(val))), 4)


def _normalize_asr_language(raw_lang: Any) -> str:
    val = str(raw_lang or "").strip().lower()
    aliases = {"hindi": "hi", "hin": "hi", "punjabi": "pa", "panjabi": "pa", "pan": "pa", "english": "en", "eng": "en"}
    if val in aliases:
        return aliases[val]
    if val in ("hi", "en", "pa", "mixed", "unknown"):
        return val
    return val or "unknown"


def _normalize_asr_segments(raw_segments: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_segments, list):
        return []
    out: list[dict[str, Any]] = []
    for seg in raw_segments:
        if not isinstance(seg, dict):
            continue
        item: dict[str, Any] = {"text": str(seg.get("text") or "")}
        if _is_number(seg.get("start")):
            item["start"] = float(seg["start"])
        if _is_number(seg.get("end")):
            item["end"] = float(seg["end"])
        raw_conf = seg.get("confidence") if seg.get("confidence") is not None else seg.get("conf")
        if _is_number(raw_conf):
            item["confidence"] = _clamp_unit(float(raw_conf))
        out.append(item)
    return out


def _normalize_asr_response(raw: Any) -> dict[str, Any]:
    """Normalize raw ASR response into {'text', 'language', 'language_conf', 'confidence', 'segments'}."""
    if isinstance(raw, dict):
        text_s = str(raw.get("text") or raw.get("transcript") or "")
        lang = _normalize_asr_language(raw.get("language") or raw.get("lang"))
        segments = _normalize_asr_segments(raw.get("segments"))
        raw_conf = raw.get("confidence") if raw.get("confidence") is not None else raw.get("conf")
        if _is_number(raw_conf):
            conf = _clamp_unit(float(raw_conf))
        else:
            seg_confs = [s["confidence"] for s in segments if "confidence" in s]
            conf = _clamp_unit(sum(seg_confs) / len(seg_confs)) if seg_confs else (0.9 if text_s.strip() else 0.0)
        raw_lconf = (
            raw.get("language_conf")
            if raw.get("language_conf") is not None
            else raw.get("language_probability", raw.get("lang_conf"))
        )
        if _is_number(raw_lconf):
            lang_conf = _clamp_unit(float(raw_lconf))
        else:
            lang_conf = conf if (lang != "unknown" and text_s.strip()) else 0.0
        return {
            "text": text_s,
            "language": lang,
            "language_conf": lang_conf,
            "confidence": conf,
            "segments": segments,
        }
    text_s = str(raw or "")
    conf = 0.9 if text_s.strip() else 0.0
    return {
        "text": text_s,
        "language": "unknown",
        "language_conf": 0.0,
        "confidence": conf,
        "segments": [],
    }


def _normalize_embed_response(raw: Any) -> list[float]:
    """Normalize SIE encode response into a dense float vector."""
    if isinstance(raw, list):
        return [float(x) for x in raw if _is_number(x)]
    if isinstance(raw, dict):
        for field in ("dense", "embedding", "vector"):
            vec = raw.get(field)
            if isinstance(vec, list):
                return [float(x) for x in vec if _is_number(x)]
        data = raw.get("data")
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return _normalize_embed_response(data[0])
    raise ValueError(f"Unexpected encode response shape: {type(raw).__name__}")


def _extract_score_value(item: dict[str, Any]) -> float:
    for field in ("score", "relevance_score", "similarity", "value"):
        val = item.get(field)
        if _is_number(val):
            return float(val)
    return 0.0


def _normalize_rerank_response(raw: Any, n_docs: int) -> list[float]:
    """Normalize SIE score response into list[float] matching input docs order."""
    if n_docs <= 0:
        return []
    items: Any = raw
    if isinstance(raw, dict):
        for field in ("scores", "results", "data"):
            if isinstance(raw.get(field), list):
                items = raw[field]
                break
    out = [0.0] * n_docs
    if not isinstance(items, list):
        return out
    if all(_is_number(x) for x in items):
        for idx, val in enumerate(items[:n_docs]):
            out[idx] = float(val)
        return out
    for pos, entry in enumerate(items):
        if isinstance(entry, dict):
            raw_idx = entry.get("index", pos)
            if isinstance(raw_idx, int) and not isinstance(raw_idx, bool) and 0 <= raw_idx < n_docs:
                out[raw_idx] = _extract_score_value(entry)
        elif _is_number(entry) and pos < n_docs:
            out[pos] = float(entry)
    return out


def _normalize_label_scores(raw: Any) -> dict[str, float]:
    """Normalize SIE extract(..., labels=...) output into {label: score}."""
    if isinstance(raw, dict):
        if isinstance(raw.get("labels"), dict):
            return {str(k): float(v) for k, v in raw["labels"].items() if _is_number(v)}
        return {str(k): float(v) for k, v in raw.items() if _is_number(v)}
    if isinstance(raw, list):
        return {
            str(item["label"]): float(item["score"])
            for item in raw
            if isinstance(item, dict) and "label" in item and _is_number(item.get("score"))
        }
    return {}


def _cost(resp: Any, model: str = "", method: str = "") -> tuple[float | None, bool]:
    """Read cost_usd from API/fixture response, or fall back to config/prices.yaml."""
    if isinstance(resp, dict):
        for field in ("cost_usd", "cost"):
            val = resp.get(field)
            if _is_number(val):
                return float(val), False
        usage = resp.get("usage")
        if isinstance(usage, dict) and _is_number(usage.get("cost_usd")):
            return float(usage["cost_usd"]), False
    est = estimate_cost(model, method) if model else None
    if est is not None:
        return est, True
    return None, False
