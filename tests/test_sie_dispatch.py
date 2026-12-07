"""Offline checks of the SDK dispatch (verified live on SIE Serverless, 7 Dec 2026, D-015). The fake client returns
the response shapes recorded from the live probe; no network. Proves our conversion to the stage-facing shapes."""
from __future__ import annotations

from typing import Any

import numpy as np

from surya import sie_client
from surya.sie_client import SIE


def _req(credits: int) -> dict[str, Any]:
    return {"request": {"credits_debited": credits, "credits_debited_decimal": f"{credits}.000000"}}


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def encode(self, model: str, items: Any, **kw: Any) -> Any:
        self.calls.append(("encode", items))
        if isinstance(items, list):  # SigLIP label texts, batched
            vecs = {"a photo of bill": [1.0, 0.0], "a photo of aadhaar": [0.0, 1.0]}
            return [{"dense": np.array(vecs[i["text"]], dtype=np.float32), **_req(2)} for i in items]
        if "images" in items:
            return {"dense": np.array([0.9, 0.1], dtype=np.float32), **_req(3)}
        return {"dense": np.array([0.1, 0.2], dtype=np.float32), **_req(1)}

    def score(self, model: str, query: Any, items: Any, **kw: Any) -> dict[str, Any]:
        # live shape: sorted by rank, identified by item_id
        return {"scores": [{"item_id": "item-1", "score": 0.99, "rank": 0}, {"item_id": "item-0", "score": 0.01, "rank": 1}],
                **_req(1)}

    def extract(self, model: str, item: Any, **kw: Any) -> dict[str, Any]:
        self.calls.append(("extract", kw))
        if "audio" in item:
            lang = (kw.get("options") or {}).get("language") or self.auto_lang
            return {"data": {"text": f"text-{lang}", "language": lang, "duration_ms": 5000}, **_req(27)}
        if "images" in item and kw.get("labels"):
            return {"objects": [{"label": "solar panel", "score": 0.9, "bbox": [10, 20, 100, 50]}], **_req(31)}
        if "images" in item:
            assert not str(item["images"][0]).lower().endswith(".pdf")
            return {"entities": [{"text": "S/N: INV3K-24-0091", "label": "markdown", "score": 1.0}], **_req(25)}
        labels = kw.get("labels") or []
        if "consumer number" in labels:
            return {"entities": [
                {"text": "3001", "label": "consumer number", "score": 0.6, "start": 0, "end": 4},
                {"text": "3001000123", "label": "consumer number", "score": 0.99, "start": 10, "end": 20},
                {"text": "PR-2", "label": "module serial number", "score": 0.9, "start": 40, "end": 44},
                {"text": "PR-1", "label": "module serial number", "score": 0.9, "start": 30, "end": 34},
            ], **_req(1)}
        if labels:
            return {"classifications": [{"label": "payment talk", "score": 0.5}, {"label": "status", "score": 0.1}],
                    **_req(1)}
        # pii-redact: overlapping spans, as seen live
        return {"entities": [{"text": "account 123456789012", "label": "account number", "start": 5, "end": 25},
                             {"text": "123456789012", "label": "account number", "start": 13, "end": 25}], **_req(1)}

    def generate(self, model: str, prompt: str, **kw: Any) -> dict[str, Any]:
        self.calls.append(("generate", prompt))
        return {"text": " six panels installed ", "finish_reason": "stop", **_req(5)}

    def chat_completions(self, model: str, messages: list[dict[str, str]], **kw: Any) -> dict[str, Any]:
        self.calls.append(("chat", messages[0]["content"], kw))
        self.last_messages = messages
        return {"choices": [{"message": {"role": "assistant", "content": "Safety: Safe\nCategories: None"}}], **_req(2)}

    auto_lang = "hi"


class _S(SIE):
    """Test view of SIE: _dispatch returns (response, credits) for compact assertions."""

    def _dispatch(self, method: str, model: str, payload: dict) -> Any:  # type: ignore[override]
        out = super()._dispatch(method, model, payload)
        return out, self._last_credits


def _sie() -> tuple[SIE, FakeClient]:
    s = _S.__new__(_S)
    s.mode, s.case_id, s.stage = "live", "-", "-"
    fake = FakeClient()
    s._client = fake
    sie_client._LABEL_EMB.clear()
    return s, fake


def test_dispatch_shapes_and_credits() -> None:
    s, fake = _sie()
    emb, cr = s._dispatch("encode", "BAAI/bge-m3", {"text": "x"})
    assert emb == {"dense": [0.10000000149011612, 0.20000000298023224]} and cr == 1.0
    assert s._dispatch("ocr", "glm-ocr", {"_path": "a.jpg"})[0]["text"] == "S/N: INV3K-24-0091"
    assert "confidence" not in s._dispatch("ocr", "glm-ocr", {"_path": "a.jpg"})[0]  # constant 1.0 is not a confidence
    assert s._dispatch("detect", "grounding-dino", {"_path": "a.jpg", "prompts": ["solar panel"]})[0] == [
        {"box": [10.0, 20.0, 110.0, 70.0], "score": 0.9, "label": "solar panel"}
    ]
    scores, _ = s._dispatch("score", "qwen3-reranker", {"query": "q", "items": ["a", "b"]})
    assert scores == {"scores": [0.01, 0.99]}  # input order, not rank order
    assert s._dispatch("classify_text", "gliclass-instruct-large", {"text": "x", "labels": ["payment talk", "status"]})[
        0] == {"payment talk": 0.5, "status": 0.1}
    tr, cr = s._dispatch("translate", "madlad400-3b-mt", {"text": "chhe panel", "target": "en"})
    assert tr == {"translation": "six panels installed"} and cr == 5.0
    assert ("generate", "<2en> chhe panel") in fake.calls
    hy, _ = s._dispatch("translate", "tencent/Hy-MT2-1.8B", {"text": "chhe panel", "target": "hi"})
    assert "translation" in hy and "into Hindi" in fake.calls[-1][1]
    assert s._dispatch("guard", "qwen3guard-gen-4b", {"text": "hello"})[0] == {"text": "Safety: Safe\nCategories: None"}
    red, _ = s._dispatch("redact", "superlinked/pii-redact", {"text": "Acct account 123456789012 ok"})
    assert red["masked_text"] == "Acct [REDACTED] ok"


def test_generate_turns_thinking_off() -> None:
    s, fake = _sie()
    out, _ = s._dispatch("generate", "qwen3.8-27b", {"prompt": "p", "max_new_tokens": 10, "temperature": 0.2})
    assert out == {"text": "Safety: Safe\nCategories: None"}
    kw = fake.calls[-1][2]
    assert kw["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}


def test_extract_schema_fields_map_back_to_field_names() -> None:
    s, _ = _sie()
    out, _ = s._dispatch("extract", "gliner2", {"text": "t", "schema": {"fields": ["consumer_no", "module_serials"]}})
    by = [(e["label"], e["text"]) for e in out["entities"]]
    assert by == [("consumer_no", "3001000123"), ("module_serials", "PR-1"), ("module_serials", "PR-2")]


def test_siglip_zero_shot_and_summed_credits() -> None:
    s, _ = _sie()
    probs, cr = s._dispatch("classify_image", "siglip", {"_path": "a.jpg", "labels": ["bill", "aadhaar"]})
    assert max(probs, key=probs.get) == "bill" and abs(sum(probs.values()) - 1.0) < 1e-3
    assert cr == 3.0 + 2.0  # image encode + one batched label encode (counted once)
    _, cr2 = s._dispatch("classify_image", "siglip", {"_path": "b.jpg", "labels": ["bill", "aadhaar"]})
    assert cr2 == 3.0  # label embeddings cached in-process


def test_transcribe_is_one_call_with_optional_hint() -> None:
    s, fake = _sie()
    asr, cr = s._dispatch("transcribe", "openai/whisper-large-v3-turbo", {"_path": "a.opus", "language": "hi"})
    assert asr["language"] == "hi" and cr == 27.0
    assert ("extract", {"options": {"language": "hi"}}) in fake.calls
    asr, cr = s._dispatch("transcribe", "openai/whisper-large-v3-turbo", {"_path": "a.opus", "language": None})
    assert cr == 27.0 and ("extract", {}) in fake.calls


def test_guard_uses_response_moderation() -> None:
    s, fake = _sie()
    s._dispatch("guard", "qwen3guard-gen-4b", {"text": "draft"})
    chat = [c for c in fake.calls if c[0] == "chat"][-1]
    assert chat[1] == sie_client.GUARD_CONTEXT  # first message is the context; the draft is the assistant turn


def test_guard_response_flows_into_verdict() -> None:
    from surya.guard import normalize_guard

    s, _ = _sie()
    assert normalize_guard(s._dispatch("guard", "qwen3guard-gen-4b", {"text": "hello"})[0]) == ("safe", [])


def test_served_ids_and_live_fixture_dir() -> None:
    assert sie_client.served_id("glm-ocr") == sie_client.MODELS["ocr"].get("sie", "glm-ocr")
    assert sie_client.served_id("not-a-model") == "not-a-model"
    assert sie_client.FIXTURES_LIVE.name == "sie-live"


def test_pdf_is_rendered_to_page_images_before_ocr() -> None:
    from pathlib import Path

    s, fake = _sie()
    pdf = Path(__file__).resolve().parents[1] / "data" / "cases" / "C4" / "whatsapp" / "BILL-0001.pdf"
    out, cr = s._dispatch("ocr", "glm-ocr", {"_path": str(pdf)})
    sent = [c for c in fake.calls if c[0] == "extract"][-1]
    assert out["text"] == "S/N: INV3K-24-0091" and cr == 25.0
    assert sent == ("extract", {})  # one page, sent as an image object rather than the .pdf path
