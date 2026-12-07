"""Offline checks of the UNVERIFIED (T0) SDK dispatch branches, using a fake client shaped like sie-sdk 0.11.6
types. No network: proves our conversion to the shapes the pipeline expects, not the server's behaviour."""
from __future__ import annotations

from typing import Any

import numpy as np

from surya.sie_client import SIE


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def encode(self, model: str, item: Any) -> dict[str, Any]:
        return {"dense": np.array([0.1, 0.2], dtype=np.float32)}

    def extract(self, model: str, item: Any, **kw: Any) -> dict[str, Any]:
        self.calls.append(("extract", kw))
        if "audio" in item:
            return {"data": {"text": "chhe panel lag gaye", "language": "hi"}}
        if "images" in item and kw.get("labels") == ["solar panel"]:
            return {"objects": [{"label": "solar panel", "score": 0.9, "bbox": [10, 20, 100, 50]}]}
        if "images" in item and kw.get("labels"):
            return {"classifications": [{"label": "bill", "score": 0.8}, {"label": "aadhaar", "score": 0.1}]}
        if "images" in item:
            return [{"data": {"markdown": "S/N: INV3K-24-0091"}, "entities": [{"text": "x", "score": 0.9}]}]
        return {"entities": [{"text": "Raju", "label": "person", "start": 0, "end": 4, "score": 0.9}]}

    def generate(self, model: str, prompt: str, **kw: Any) -> dict[str, Any]:
        self.calls.append(("generate", prompt))
        return {"text": " six panels installed ", "finish_reason": "stop"}

    def chat_completions(self, model: str, messages: list[dict[str, str]], **kw: Any) -> dict[str, Any]:
        self.calls.append(("chat", messages[0]["content"]))
        return {"choices": [{"message": {"role": "assistant", "content": "Safety: Safe\nCategories: None"}}]}


def _sie() -> tuple[SIE, FakeClient]:
    s = SIE.__new__(SIE)
    s.mode, s.case_id, s.stage = "live", "-", "-"
    fake = FakeClient()
    s._client = fake
    return s, fake


def test_dispatch_shapes() -> None:
    s, fake = _sie()
    assert s._dispatch("encode", "BAAI/bge-m3", {"text": "x"}) == {"dense": [0.10000000149011612, 0.20000000298023224]}
    assert s._dispatch("ocr", "glm-ocr", {"_path": "a.jpg"})["text"] == "S/N: INV3K-24-0091"
    assert s._dispatch("detect", "grounding-dino", {"_path": "a.jpg", "prompts": ["solar panel"]}) == [
        {"box": [10.0, 20.0, 110.0, 70.0], "score": 0.9, "label": "solar panel"}
    ]
    assert s._dispatch("classify_image", "siglip", {"_path": "a.jpg", "labels": ["bill", "aadhaar"]}) == {
        "bill": 0.8, "aadhaar": 0.1}
    asr = s._dispatch("transcribe", "openai/whisper-large-v3-turbo", {"_path": "a.opus", "language": "hi"})
    assert asr["text"] == "chhe panel lag gaye" and asr["language"] == "hi"
    assert ("extract", {"options": {"language": "hi"}}) in fake.calls
    assert s._dispatch("translate", "madlad400-3b-mt", {"text": "chhe panel", "target": "en"}) == {
        "translation": "six panels installed"}
    assert ("generate", "<2en> chhe panel") in fake.calls
    hy = s._dispatch("translate", "tencent/Hy-MT2-1.8B", {"text": "chhe panel", "target": "hi"})
    assert hy == {"translation": "Safety: Safe\nCategories: None"}  # fake chat echo; shape only
    assert "into Hindi" in fake.calls[-1][1]
    assert s._dispatch("guard", "qwen3guard-gen-4b", {"text": "hello"}) == {"text": "Safety: Safe\nCategories: None"}
    red = s._dispatch("redact", "superlinked/pii-redact", {"text": "Raju sent it"})
    assert red["masked_text"] == "[REDACTED] sent it"


def test_guard_response_flows_into_verdict() -> None:
    from surya.guard import normalize_guard

    s, _ = _sie()
    assert normalize_guard(s._dispatch("guard", "qwen3guard-gen-4b", {"text": "hello"})) == ("safe", [])
