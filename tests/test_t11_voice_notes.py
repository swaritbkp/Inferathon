"""Failing-first tests for T11: voice notes (Hindi ASR -> translate -> extract; Punjabi ask-path)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _copy_case_whatsapp(case_id: str, tmp_path: Path) -> None:
    src_wa = ROOT / "data" / "cases" / case_id / "whatsapp"
    dst_wa = tmp_path / "data" / "cases" / case_id / "whatsapp"
    dst_wa.mkdir(parents=True, exist_ok=True)
    for f in src_wa.iterdir():
        if f.is_file():
            (dst_wa / f.name).write_bytes(f.read_bytes())


def test_voice_c1_hindi_and_number_lexicon(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.classify import classify_case
    from surya.extract import _normalize_field, extract_case
    from surya.ingest import ingest_case
    from surya.ocr import ocr_case
    from surya.translate import translate_case
    from surya.voice import voice_case
    from tools.scan_pii import PATTERNS

    # Hindi + English spoken-number lexicon checks
    for spoken, expected in (
        ("chhe", 6),
        ("chheh", 6),
        ("छह", 6),
        ("paanch", 5),
        ("पांच", 5),
        ("teen", 3),
        ("तीन", 3),
        ("chhe panels", 6),
        ("six", 6),
        ("six panels", 6),
        ("one", 1),
        ("twelve", 12),
        ("twenty", 20),
        ("3.5", None),
        ("dedh", None),
    ):
        _, norm = _normalize_field("module_count", spoken)
        assert norm == expected, f"Failed lexicon for {spoken!r}: got {norm!r}"

    # Status whole-word boundary & negation checks
    assert _normalize_field("status", "delivered")[1] == "delivered"
    assert _normalize_field("status", "no problem")[1] == "no problem"
    assert _normalize_field("status", "without issue, system live")[1] == "commissioned"

    _copy_case_whatsapp("C1", tmp_path)
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", ROOT / "tests" / "fixtures" / "sie")

    ingest_case("C1", root=tmp_path)
    classify_case("C1", root=tmp_path)
    ocr_case("C1", root=tmp_path)
    translate_case("C1", root=tmp_path)
    extract_case("C1", root=tmp_path)

    records = voice_case("C1", root=tmp_path)
    assert len(records) == 1
    rec = records[0]
    assert rec["item_id"] == "C1-item-007"
    assert rec["language"] == "hi"
    assert rec["route"] == "translate"
    assert rec["low_confidence"] is False
    assert rec["needs_rerun"] is False
    assert "6 panel lag gaye" in rec["transcript"]
    assert len(rec["segments"]) >= 1
    assert rec["english_text"] == "6 panels have been installed, inverter has turned on, sent the serial photo"
    assert rec["fields"]["module_count"]["normalized"] == 6
    assert rec["fields"]["status"]["normalized"] == "commissioned"

    voice_schema = json.loads((ROOT / "schemas" / "voice_note.schema.json").read_text(encoding="utf-8"))
    v_val = Draft202012Validator(voice_schema)
    for r in records:
        assert not list(v_val.iter_errors(r))

    # Validate updated classified.json, fields.json, readings.json, translations.json
    classified = json.loads((tmp_path / "runs" / "C1" / "classified.json").read_text(encoding="utf-8"))
    item_schema = json.loads((ROOT / "schemas" / "item.schema.json").read_text(encoding="utf-8"))
    item_val = Draft202012Validator(item_schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    for item in classified:
        assert not list(item_val.iter_errors(item))
    voice_item = next(it for it in classified if it["item_id"] == "C1-item-007")
    assert voice_item["language"] == "hi"

    fields_list = json.loads((tmp_path / "runs" / "C1" / "fields.json").read_text(encoding="utf-8"))
    fields_schema = json.loads((ROOT / "schemas" / "document_fields.schema.json").read_text(encoding="utf-8"))
    f_val = Draft202012Validator(fields_schema)
    for frec in fields_list:
        assert not list(f_val.iter_errors(frec))
    assert len(fields_list) == 5  # 4 doc items + 1 voice_note upserted
    v_fields = next(f for f in fields_list if f["item_id"] == "C1-item-007")
    assert v_fields["doc_type"] == "voice_note"
    assert v_fields["fields"]["module_count"]["normalized"] == 6
    assert v_fields["fields"]["status"]["normalized"] == "commissioned"

    readings = json.loads((tmp_path / "runs" / "C1" / "readings.json").read_text(encoding="utf-8"))
    assert len(readings) == 5
    v_read = next(r for r in readings if r["item_id"] == "C1-item-007")
    assert v_read["doc_type"] == "voice_note"
    assert "6 panel lag gaye" in v_read["text"]

    translations = json.loads((tmp_path / "runs" / "C1" / "translations.json").read_text(encoding="utf-8"))
    assert len(translations) == 5
    v_tr = next(t for t in translations if t["item_id"] == "C1-item-007")
    assert v_tr["route"] == "translate"
    assert v_tr["language"] == "hi"

    # No PII leaked in any artefact
    for name in ("voice_notes.json", "fields.json", "readings.json", "translations.json"):
        raw = (tmp_path / "runs" / "C1" / name).read_text(encoding="utf-8")
        for rule, pattern in PATTERNS:
            assert not pattern.search(raw), f"{name} leaked {rule}"

    # CLI round-trip (idempotent upsert, no duplicates)
    res = CliRunner().invoke(cli.app, ["voice", "C1"])
    assert res.exit_code == 0, res.output
    assert "1" in res.output
    fields_after = json.loads((tmp_path / "runs" / "C1" / "fields.json").read_text(encoding="utf-8"))
    assert len(fields_after) == 5


def test_voice_punjabi_routes_to_ask_path_without_extraction(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.voice import voice_case

    wa = tmp_path / "data" / "cases" / "CPA" / "whatsapp"
    wa.mkdir(parents=True)
    audio_path = wa / "PTT-0001.opus"
    audio_path.write_bytes(b"OggS-synthetic-punjabi-clip")

    runs_dir = tmp_path / "runs" / "CPA"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "CPA-item-001",
            "case_id": "CPA",
            "sender": "Harpreet",
            "role": "customer",
            "sent_at": "2026-11-28T10:00:00+05:30",
            "kind": "audio",
            "path": "PTT-0001.opus",
            "doc_type": "voice_note",
            "doc_type_conf": 1.0,
        }
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    # Only ASR fixture exists; any call to translator or extractor raises SIEReplayMissing
    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    k_asr = sie_client._key(
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(audio_path)), "language": "hi"},
    )
    (fx_dir / f"{k_asr}.json").write_text(
        json.dumps(
            {
                "method": "transcribe",
                "model": asr_model,
                "response": {
                    "text": "6 ਪੈਨਲ ਲੱਗ ਗਏ ਨੇ, ਇਨਵਰਟਰ ਚਾਲੂ ਹੋ ਗਿਆ",
                    "language": "pa",
                    "language_conf": 0.96,
                    "confidence": 0.91,
                    "segments": [{"start": 0.0, "end": 3.4, "text": "6 ਪੈਨਲ ਲੱਗ ਗਏ ਨੇ, ਇਨਵਰਟਰ ਚਾਲੂ ਹੋ ਗਿਆ"}],
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    records = voice_case("CPA", root=tmp_path)
    assert len(records) == 1
    rec = records[0]
    assert rec["language"] == "pa"
    assert rec["route"] == "ask_path"
    assert rec["ask_reason"] == "unsupported_language"
    assert rec["english_text"] is None
    assert rec["fields"] == {}

    voice_schema = json.loads((ROOT / "schemas" / "voice_note.schema.json").read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(voice_schema).iter_errors(rec))

    updated_classified = json.loads((runs_dir / "classified.json").read_text(encoding="utf-8"))
    assert updated_classified[0]["language"] == "pa"
    translations = json.loads((runs_dir / "translations.json").read_text(encoding="utf-8"))
    assert translations[0]["route"] == "ask_path"
    assert translations[0]["english_text"] is None
    fields_list = json.loads((runs_dir / "fields.json").read_text(encoding="utf-8"))
    assert fields_list == []


def test_voice_low_confidence_or_no_domain_terms_extracts_nothing(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.extract import extract_case
    from surya.voice import voice_case

    wa = tmp_path / "data" / "cases" / "CVNEG" / "whatsapp"
    wa.mkdir(parents=True)
    low_audio = wa / "PTT-0001.opus"
    off_audio = wa / "PTT-0002.opus"
    low_audio.write_bytes(b"OggS-noisy-low-conf")
    off_audio.write_bytes(b"OggS-off-topic-chatter")

    runs_dir = tmp_path / "runs" / "CVNEG"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "CVNEG-item-001",
            "case_id": "CVNEG",
            "sender": "Raju Crew",
            "role": "crew",
            "sent_at": "2026-11-28T11:00:00+05:30",
            "kind": "audio",
            "path": "PTT-0001.opus",
            "doc_type": "voice_note",
            "doc_type_conf": 1.0,
        },
        {
            "item_id": "CVNEG-item-002",
            "case_id": "CVNEG",
            "sender": "Raju Crew",
            "role": "crew",
            "sent_at": "2026-11-28T11:05:00+05:30",
            "kind": "audio",
            "path": "PTT-0002.opus",
            "doc_type": "voice_note",
            "doc_type_conf": 1.0,
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    # Only ASR fixtures exist -> translator and extractor must NOT be called
    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")

    k1 = sie_client._key(
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(low_audio)), "language": "hi"},
    )
    (fx_dir / f"{k1}.json").write_text(
        json.dumps(
            {
                "method": "transcribe",
                "model": asr_model,
                "response": {
                    "text": "6 panel lag gaye",
                    "language": "hi",
                    "language_conf": 0.62,
                    "confidence": 0.45,
                    "segments": [{"start": 0.0, "end": 2.0, "text": "6 panel lag gaye"}],
                },
            }
        ),
        encoding="utf-8",
    )

    k2 = sie_client._key(
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(off_audio)), "language": "hi"},
    )
    (fx_dir / f"{k2}.json").write_text(
        json.dumps(
            {
                "method": "transcribe",
                "model": asr_model,
                "response": {
                    "text": "aaj shaam ko 5 baje chai peene milte hain",
                    "language": "hi",
                    "language_conf": 0.92,
                    "confidence": 0.90,
                    "segments": [{"start": 0.0, "end": 2.5, "text": "aaj shaam ko 5 baje chai peene milte hain"}],
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    records = voice_case("CVNEG", root=tmp_path)
    assert len(records) == 2

    low_rec, off_rec = records
    assert low_rec["low_confidence"] is True
    assert low_rec["needs_rerun"] is True
    assert low_rec["route"] == "ask_path"
    assert low_rec["ask_reason"] == "low_confidence"
    assert low_rec["fields"] == {}

    assert off_rec["low_confidence"] is True
    assert off_rec["has_domain_terms"] is False
    assert off_rec["needs_rerun"] is True
    assert off_rec["route"] == "ask_path"
    assert off_rec["ask_reason"] == "no_domain_terms"
    assert off_rec["fields"] == {}

    # extract_case must also skip low_confidence items cleanly
    extracted = extract_case("CVNEG", root=tmp_path)
    assert extracted == []

    # Missing case and path traversal error paths
    with pytest.raises(FileNotFoundError):
        voice_case("NO_SUCH_CASE", root=tmp_path)

    res_miss = CliRunner().invoke(cli.app, ["voice", "NO_SUCH_CASE"])
    assert res_miss.exit_code == 1
    assert "Error:" in res_miss.output

    # Path traversal blocked
    trav_dir = tmp_path / "runs" / "CTRAV"
    trav_dir.mkdir(parents=True)
    (tmp_path / "data" / "cases" / "CTRAV" / "whatsapp").mkdir(parents=True)
    (trav_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CTRAV-item-001",
                    "case_id": "CTRAV",
                    "role": "crew",
                    "sent_at": "2026-11-28T11:00:00+05:30",
                    "kind": "audio",
                    "path": "../secret.opus",
                    "doc_type": "voice_note",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="escapes"):
        voice_case("CTRAV", root=tmp_path)
    res_trav = CliRunner().invoke(cli.app, ["voice", "CTRAV"])
    assert res_trav.exit_code == 1
    assert "Error:" in res_trav.output

    # Missing ASR fixture raises SIEReplayMissing & CLI exit 1
    nofx_wa = tmp_path / "data" / "cases" / "CNOFX" / "whatsapp"
    nofx_wa.mkdir(parents=True)
    (nofx_wa / "PTT-0001.opus").write_bytes(b"unrecorded-audio")
    nofx_runs = tmp_path / "runs" / "CNOFX"
    nofx_runs.mkdir(parents=True)
    (nofx_runs / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CNOFX-item-001",
                    "case_id": "CNOFX",
                    "role": "crew",
                    "sent_at": "2026-11-28T11:00:00+05:30",
                    "kind": "audio",
                    "path": "PTT-0001.opus",
                    "doc_type": "voice_note",
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(sie_client.SIEReplayMissing):
        voice_case("CNOFX", root=tmp_path)
    res_nofx = CliRunner().invoke(cli.app, ["voice", "CNOFX"])
    assert res_nofx.exit_code == 1
    assert "Error:" in res_nofx.output


def test_voice_devanagari_problem_and_sender_language_hint(tmp_path: Path, monkeypatch) -> None:
    from surya import cli, sie_client
    from surya.extract import DOC_SCHEMAS
    from surya.voice import voice_case

    wa = tmp_path / "data" / "cases" / "CPROB" / "whatsapp"
    wa.mkdir(parents=True)
    audio_path = wa / "PTT-0001.opus"
    audio_path.write_bytes(b"OggS-devanagari-problem-clip")

    runs_dir = tmp_path / "runs" / "CPROB"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "CPROB-item-001",
            "case_id": "CPROB",
            "sender": "Raju Crew",
            "role": "crew",
            "sent_at": "2026-11-28T12:00:00+05:30",
            "kind": "audio",
            "path": "PTT-0001.opus",
            "doc_type": "voice_note",
            "doc_type_conf": 1.0,
        }
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    hi_transcript = "छह पैनल लग गए, इन्वर्टर में दिक्कत है"
    en_translation = "chhe panels installed, inverter has a fault"

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    tr_model = sie_client.model_id("translator")
    ext_model = sie_client.model_id("extractor")

    k_asr = sie_client._key("transcribe", asr_model, {"audio": sie_client._file_digest(str(audio_path)), "language": "hi"})
    (fx_dir / f"{k_asr}.json").write_text(
        json.dumps(
            {
                "method": "transcribe",
                "model": asr_model,
                "response": {
                    "text": hi_transcript,
                    "language": "hi",
                    "language_conf": 0.95,
                    "confidence": 0.91,
                    "segments": [{"start": 0.0, "end": 3.0, "text": hi_transcript}],
                },
            }
        ),
        encoding="utf-8",
    )

    k_tr = sie_client._key("translate", tr_model, {"text": hi_transcript, "target": "en"})
    (fx_dir / f"{k_tr}.json").write_text(
        json.dumps({"method": "translate", "model": tr_model, "response": en_translation}),
        encoding="utf-8",
    )

    k_ext = sie_client._key(
        "extract",
        ext_model,
        {"text": en_translation, "labels": None, "schema": DOC_SCHEMAS["voice_note"]},
    )
    (fx_dir / f"{k_ext}.json").write_text(
        json.dumps(
            {
                "method": "extract",
                "model": ext_model,
                "response": {
                    "fields": {
                        "module_count": {"value": "chhe", "confidence": 0.9},
                        "status": {"value": "dikkat", "confidence": 0.89},
                        "problem_type": {"value": "inverter fault", "confidence": 0.88},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)

    records = voice_case("CPROB", root=tmp_path)
    assert len(records) == 1
    rec = records[0]
    assert rec["language"] == "hi"
    assert rec["route"] == "translate"
    assert rec["fields"]["module_count"]["normalized"] == 6
    assert rec["fields"]["status"]["normalized"] == "problem"
    assert rec["fields"]["problem_type"]["normalized"] == "inverter fault"

    calls = [json.loads(line) for line in (runs_dir / "sie_calls.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [c["stage"] for c in calls] == ["voice", "voice", "voice"]
    assert [c["method"] for c in calls] == ["transcribe", "translate", "extract"]


def _write_fixture(fx_dir: Path, method: str, model: str, payload: dict, response: object) -> None:
    from surya import sie_client

    k = sie_client._key(method, model, payload)
    (fx_dir / f"{k}.json").write_text(
        json.dumps({"method": method, "model": model, "response": response}, ensure_ascii=False),
        encoding="utf-8",
    )


def _setup_replay_env(tmp_path: Path, fx_dir: Path, monkeypatch) -> None:
    from surya import cli, sie_client

    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(sie_client, "FIXTURES", fx_dir)


def test_voice_sender_language_hint_and_unknown_language_fallback(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.extract import DOC_SCHEMAS
    from surya.voice import voice_case

    wa = tmp_path / "data" / "cases" / "CHINT" / "whatsapp"
    wa.mkdir(parents=True)
    en_audio = wa / "PTT-0001.opus"
    unk_audio = wa / "PTT-0002.opus"
    en_audio.write_bytes(b"OggS-en-unknown-asr-lang")
    unk_audio.write_bytes(b"OggS-mixed-hint-noise")

    runs_dir = tmp_path / "runs" / "CHINT"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "CHINT-item-001",
            "case_id": "CHINT",
            "sender": "Other Sender",
            "role": "customer",
            "sent_at": "2026-11-28T09:00:00+05:30",
            "kind": "text",
            "text": "bill bhej diya",
            "doc_type": "text",
            "language": "hi",
        },
        {
            "item_id": "CHINT-item-002",
            "case_id": "CHINT",
            "sender": "Aman",
            "role": "crew",
            "sent_at": "2026-11-28T09:05:00+05:30",
            "kind": "text",
            "text": "Site inspection ready",
            "doc_type": "text",
            "language": "en",
        },
        {
            "item_id": "CHINT-item-003",
            "case_id": "CHINT",
            "sender": "Aman",
            "role": "crew",
            "sent_at": "2026-11-28T09:10:00+05:30",
            "kind": "audio",
            "path": "PTT-0001.opus",
            "doc_type": "voice_note",
            "doc_type_conf": 1.0,
        },
        {
            "item_id": "CHINT-item-004",
            "case_id": "CHINT",
            "sender": "Aman",
            "role": "crew",
            "sent_at": "2026-11-28T09:15:00+05:30",
            "kind": "text",
            "text": "छह panel ready हैं site पर",
            "doc_type": "text",
            "language": "mixed",
        },
        {
            "item_id": "CHINT-item-005",
            "case_id": "CHINT",
            "sender": "Aman",
            "role": "crew",
            "sent_at": "2026-11-28T09:20:00+05:30",
            "kind": "audio",
            "path": "PTT-0002.opus",
            "doc_type": "voice_note",
            "doc_type_conf": 1.0,
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    ext_model = sie_client.model_id("extractor")

    en_transcript = "6 solar panels installed, inverter serial INV99 ok"
    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(en_audio)), "language": "en"},
        {
            "text": en_transcript,
            "language": "unknown",
            "language_conf": 0.0,
            "confidence": 0.91,
            "segments": [{"start": 0.0, "end": 2.4, "text": en_transcript}],
        },
    )
    _write_fixture(
        fx_dir,
        "extract",
        ext_model,
        {"text": en_transcript, "labels": None, "schema": DOC_SCHEMAS["voice_note"]},
        {
            "fields": {
                "module_count": {"value": "6", "confidence": 0.93},
                "inverter_serial": {"value": "INV99", "confidence": 0.9},
                "status": {"value": "installed", "confidence": 0.9},
            }
        },
    )
    # Prior Aman text CHINT-item-004 was 'mixed', so hint collapses to 'hi';
    # non-alphabetic noise transcript stays 'unknown' and routes to ask_path.
    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(unk_audio)), "language": "hi"},
        {
            "text": "123 ???",
            "language": "unknown",
            "language_conf": 0.0,
            "confidence": 0.85,
            "segments": [],
        },
    )

    _setup_replay_env(tmp_path, fx_dir, monkeypatch)
    records = voice_case("CHINT", root=tmp_path)
    assert len(records) == 2

    rec_en, rec_unk = records
    assert rec_en["language_hint"] == "en"
    assert rec_en["language"] == "en"
    assert rec_en["route"] == "passthrough"
    assert rec_en["low_confidence"] is False
    assert rec_en["fields"]["module_count"]["normalized"] == 6
    assert rec_en["fields"]["inverter_serial"]["normalized"] == "INV99"

    assert rec_unk["language_hint"] == "hi"
    assert rec_unk["language"] == "unknown"
    assert rec_unk["route"] == "ask_path"
    assert rec_unk["ask_reason"] == "low_confidence"
    assert rec_unk["low_confidence"] is True
    assert rec_unk["fields"] == {}

    calls = [json.loads(line) for line in (runs_dir / "sie_calls.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [c["method"] for c in calls] == ["transcribe", "extract", "transcribe"]


def test_voice_malformed_asr_confidence_and_segments(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.extract import DOC_SCHEMAS
    from surya.voice import voice_case

    # Direct normalization checks for bool / non-numeric confidences and malformed segments
    norm_bad = sie_client._normalize_asr_response(
        {
            "text": "6 panel lag gaye",
            "language": "Hindi",
            "language_conf": True,
            "confidence": "not-a-number",
            "segments": [
                "bad-string",
                123,
                {"start": True, "end": "bad", "text": "6 panel lag gaye", "confidence": False},
                {"start": 0.5, "end": 1.8, "text": "inv ok", "confidence": 1.7},
            ],
        }
    )
    assert norm_bad["language"] == "hi"
    assert isinstance(norm_bad["confidence"], float)
    assert norm_bad["confidence"] == 1.0
    assert norm_bad["language_conf"] == 1.0
    assert norm_bad["segments"] == [
        {"text": "6 panel lag gaye"},
        {"text": "inv ok", "start": 0.5, "end": 1.8, "confidence": 1.0},
    ]

    norm_str = sie_client._normalize_asr_response("raw transcript")
    assert norm_str == {
        "text": "raw transcript",
        "language": "unknown",
        "language_conf": 0.0,
        "confidence": 0.9,
        "segments": [],
    }
    norm_empty = sie_client._normalize_asr_response(
        {"text": "   ", "confidence": True, "language_conf": False, "segments": "bad"}
    )
    assert norm_empty["confidence"] == 0.0
    assert norm_empty["language_conf"] == 0.0
    assert norm_empty["segments"] == []

    # Pipeline execution with malformed ASR fixture validates cleanly against voice_note schema
    wa = tmp_path / "data" / "cases" / "CMAL" / "whatsapp"
    wa.mkdir(parents=True)
    audio = wa / "PTT-0001.opus"
    audio.write_bytes(b"OggS-malformed-asr-payload")
    runs_dir = tmp_path / "runs" / "CMAL"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CMAL-item-001",
                    "case_id": "CMAL",
                    "role": "crew",
                    "sent_at": "2026-11-28T10:30:00+05:30",
                    "kind": "audio",
                    "path": "PTT-0001.opus",
                    "doc_type": "voice_note",
                }
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    tr_model = sie_client.model_id("translator")
    ext_model = sie_client.model_id("extractor")
    hi_text = "6 panel lag gaye"
    en_text = "6 panels installed"

    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(audio)), "language": "hi"},
        {
            "transcript": hi_text,
            "lang": "hin",
            "lang_conf": True,
            "conf": "invalid",
            "segments": [None, "oops", {"text": hi_text, "start": False, "confidence": "nan"}],
        },
    )
    _write_fixture(fx_dir, "translate", tr_model, {"text": hi_text, "target": "en"}, {"translated_text": en_text})
    _write_fixture(
        fx_dir,
        "extract",
        ext_model,
        {"text": en_text, "labels": None, "schema": DOC_SCHEMAS["voice_note"]},
        {"fields": {"module_count": {"value": "6", "confidence": 0.9}}},
    )

    _setup_replay_env(tmp_path, fx_dir, monkeypatch)
    records = voice_case("CMAL", root=tmp_path)
    assert len(records) == 1
    rec = records[0]
    assert rec["language"] == "hi"
    assert rec["asr_confidence"] == 0.9
    assert rec["segments"] == [{"text": hi_text}]
    assert rec["fields"]["module_count"]["normalized"] == 6

    voice_schema = json.loads((ROOT / "schemas" / "voice_note.schema.json").read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(voice_schema).iter_errors(rec))


def test_voice_mixed_hinglish_and_empty_translation_ask_path(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.extract import DOC_SCHEMAS
    from surya.voice import voice_case

    wa = tmp_path / "data" / "cases" / "CMIX" / "whatsapp"
    wa.mkdir(parents=True)
    ok_audio = wa / "PTT-0001.opus"
    empty_tr_audio = wa / "PTT-0002.opus"
    ok_audio.write_bytes(b"OggS-mixed-hinglish-ok")
    empty_tr_audio.write_bytes(b"OggS-mixed-hinglish-empty-tr")

    runs_dir = tmp_path / "runs" / "CMIX"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CMIX-item-001",
                    "case_id": "CMIX",
                    "role": "crew",
                    "sent_at": "2026-11-28T11:00:00+05:30",
                    "kind": "audio",
                    "path": "PTT-0001.opus",
                    "doc_type": "voice_note",
                },
                {
                    "item_id": "CMIX-item-002",
                    "case_id": "CMIX",
                    "role": "crew",
                    "sent_at": "2026-11-28T11:05:00+05:30",
                    "kind": "audio",
                    "path": "PTT-0002.opus",
                    "doc_type": "voice_note",
                },
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    tr_model = sie_client.model_id("translator")
    ext_model = sie_client.model_id("extractor")

    mixed_ok = "छह panel rooftop site पर install हो गए हैं, inverter status ok है"
    en_ok = "six panels installed on rooftop site, inverter status is ok"
    mixed_empty = "आठ solar module roof पर wiring बाकी है"

    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(ok_audio)), "language": "hi"},
        {"text": mixed_ok, "language": "hi", "language_conf": 0.93, "confidence": 0.91, "segments": []},
    )
    _write_fixture(fx_dir, "translate", tr_model, {"text": mixed_ok, "target": "en"}, en_ok)
    _write_fixture(
        fx_dir,
        "extract",
        ext_model,
        {"text": en_ok, "labels": None, "schema": DOC_SCHEMAS["voice_note"]},
        {"fields": {"module_count": {"value": "six", "confidence": 0.9}, "status": {"value": "installed", "confidence": 0.9}}},
    )

    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(empty_tr_audio)), "language": "hi"},
        {"text": mixed_empty, "language": "hi", "language_conf": 0.9, "confidence": 0.88, "segments": []},
    )
    _write_fixture(fx_dir, "translate", tr_model, {"text": mixed_empty, "target": "en"}, "   ")

    _setup_replay_env(tmp_path, fx_dir, monkeypatch)
    records = voice_case("CMIX", root=tmp_path)
    assert len(records) == 2

    rec_ok, rec_empty = records
    assert rec_ok["language"] == "mixed"
    assert rec_ok["route"] == "translate"
    assert rec_ok["low_confidence"] is False
    assert rec_ok["fields"]["module_count"]["normalized"] == 6
    assert rec_ok["fields"]["status"]["normalized"] == "installed"

    assert rec_empty["language"] == "mixed"
    assert rec_empty["route"] == "ask_path"
    assert rec_empty["ask_reason"] == "empty_translation"
    assert rec_empty["low_confidence"] is True
    assert rec_empty["needs_rerun"] is True
    assert rec_empty["english_text"] is None
    assert rec_empty["fields"] == {}


def test_voice_empty_asr_transcript_routes_to_ask_path(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.voice import voice_case

    wa = tmp_path / "data" / "cases" / "CEMPTY" / "whatsapp"
    wa.mkdir(parents=True)
    audio = wa / "PTT-0001.opus"
    audio.write_bytes(b"OggS-silent-audio")
    runs_dir = tmp_path / "runs" / "CEMPTY"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CEMPTY-item-001",
                    "case_id": "CEMPTY",
                    "role": "customer",
                    "sent_at": "2026-11-28T11:30:00+05:30",
                    "kind": "audio",
                    "path": "PTT-0001.opus",
                    "doc_type": "voice_note",
                }
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(audio)), "language": "hi"},
        {"text": "   ", "language": "hi", "language_conf": 0.95, "confidence": 0.94, "segments": []},
    )

    _setup_replay_env(tmp_path, fx_dir, monkeypatch)
    records = voice_case("CEMPTY", root=tmp_path)
    assert len(records) == 1
    rec = records[0]
    assert rec["transcript"] == ""
    assert rec["language"] == "unknown"
    assert rec["language_conf"] == 0.0
    assert rec["low_confidence"] is True
    assert rec["has_domain_terms"] is False
    assert rec["needs_rerun"] is True
    assert rec["route"] == "ask_path"
    assert rec["ask_reason"] == "low_confidence"
    assert rec["english_text"] is None
    assert rec["fields"] == {}

    voice_schema = json.loads((ROOT / "schemas" / "voice_note.schema.json").read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(voice_schema).iter_errors(rec))


def test_voice_upsert_idempotency_and_stale_field_cleanup(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.extract import DOC_SCHEMAS
    from surya.voice import voice_case

    wa = tmp_path / "data" / "cases" / "CUP" / "whatsapp"
    wa.mkdir(parents=True)
    audio = wa / "PTT-0001.opus"
    audio.write_bytes(b"OggS-good-clip")

    runs_dir = tmp_path / "runs" / "CUP"
    runs_dir.mkdir(parents=True)
    classified = [
        {
            "item_id": "CUP-item-001",
            "case_id": "CUP",
            "role": "customer",
            "sent_at": "2026-11-28T09:00:00+05:30",
            "kind": "pdf",
            "path": "bill.pdf",
            "doc_type": "bill",
        },
        {
            "item_id": "CUP-item-002",
            "case_id": "CUP",
            "role": "crew",
            "sent_at": "2026-11-28T09:10:00+05:30",
            "kind": "audio",
            "path": "PTT-0001.opus",
            "doc_type": "voice_note",
        },
    ]
    (runs_dir / "classified.json").write_text(json.dumps(classified), encoding="utf-8")

    # Pre-seed existing doc + stale voice_note artefacts
    (runs_dir / "readings.json").write_text(
        json.dumps(
            [
                {"item_id": "CUP-item-001", "doc_type": "bill", "text": "Bill text", "low_confidence": False},
                {"item_id": "CUP-item-002", "doc_type": "voice_note", "text": "stale transcript", "low_confidence": False},
            ]
        ),
        encoding="utf-8",
    )
    (runs_dir / "translations.json").write_text(
        json.dumps(
            [
                {"item_id": "CUP-item-001", "original_text": "Bill text", "english_text": "Bill text", "language": "en", "route": "passthrough"},
                {"item_id": "CUP-item-002", "original_text": "stale", "english_text": "stale", "language": "hi", "route": "translate"},
            ]
        ),
        encoding="utf-8",
    )
    (runs_dir / "fields.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CUP-item-001",
                    "doc_type": "bill",
                    "fields": {"consumer_no": {"value": "100200", "normalized": "100200", "provenance": {"item_id": "CUP-item-001", "confidence": 0.95}}},
                },
                {
                    "item_id": "CUP-item-002",
                    "doc_type": "voice_note",
                    "fields": {"module_count": {"value": "4", "normalized": 4, "provenance": {"item_id": "CUP-item-002", "confidence": 0.8}}},
                },
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    tr_model = sie_client.model_id("translator")
    ext_model = sie_client.model_id("extractor")

    hi_text = "6 panel lag gaye"
    en_text = "6 panels installed"
    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(audio)), "language": "hi"},
        {"text": hi_text, "language": "hi", "language_conf": 0.94, "confidence": 0.92, "segments": []},
    )
    _write_fixture(fx_dir, "translate", tr_model, {"text": hi_text, "target": "en"}, en_text)
    _write_fixture(
        fx_dir,
        "extract",
        ext_model,
        {"text": en_text, "labels": None, "schema": DOC_SCHEMAS["voice_note"]},
        {"fields": {"module_count": {"value": "6", "confidence": 0.95}}},
    )

    _setup_replay_env(tmp_path, fx_dir, monkeypatch)
    voice_case("CUP", root=tmp_path)
    # Second run must remain idempotent
    voice_case("CUP", root=tmp_path)

    readings = json.loads((runs_dir / "readings.json").read_text(encoding="utf-8"))
    translations = json.loads((runs_dir / "translations.json").read_text(encoding="utf-8"))
    fields_list = json.loads((runs_dir / "fields.json").read_text(encoding="utf-8"))
    assert [r["item_id"] for r in readings] == ["CUP-item-001", "CUP-item-002"]
    assert [t["item_id"] for t in translations] == ["CUP-item-001", "CUP-item-002"]
    assert [f["item_id"] for f in fields_list] == ["CUP-item-001", "CUP-item-002"]
    assert fields_list[1]["fields"]["module_count"]["normalized"] == 6

    # Re-run when voice note becomes low_confidence: stale voice entry in fields.json must be removed
    audio.write_bytes(b"OggS-noisy-clip")
    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(audio)), "language": "hi"},
        {"text": "6 panel", "language": "hi", "language_conf": 0.4, "confidence": 0.35, "segments": []},
    )
    voice_case("CUP", root=tmp_path)

    readings_after = json.loads((runs_dir / "readings.json").read_text(encoding="utf-8"))
    translations_after = json.loads((runs_dir / "translations.json").read_text(encoding="utf-8"))
    fields_after = json.loads((runs_dir / "fields.json").read_text(encoding="utf-8"))
    assert [r["item_id"] for r in readings_after] == ["CUP-item-001", "CUP-item-002"]
    assert readings_after[1]["low_confidence"] is True
    assert [t["item_id"] for t in translations_after] == ["CUP-item-001", "CUP-item-002"]
    assert translations_after[1]["route"] == "ask_path"
    assert [f["item_id"] for f in fields_after] == ["CUP-item-001"]

    # Re-run when voice_note items are removed from classified.json: prune stale voice entries
    (runs_dir / "classified.json").write_text(json.dumps([classified[0]]), encoding="utf-8")
    empty_voice = voice_case("CUP", root=tmp_path)
    assert empty_voice == []
    assert [r["item_id"] for r in json.loads((runs_dir / "readings.json").read_text(encoding="utf-8"))] == ["CUP-item-001"]
    assert [t["item_id"] for t in json.loads((runs_dir / "translations.json").read_text(encoding="utf-8"))] == ["CUP-item-001"]
    assert [f["item_id"] for f in json.loads((runs_dir / "fields.json").read_text(encoding="utf-8"))] == ["CUP-item-001"]


def test_voice_unsupported_latin_language_routes_to_ask_path(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.voice import _resolve_language, voice_case

    # Non-hardcoded detect_only tag returns the matched tag rather than "pa"
    lang_mr, conf_mr = _resolve_language("mr", 0.91, "6 solar panels", {"pa", "mr"})
    assert lang_mr == "mr"
    assert conf_mr == 0.91

    wa = tmp_path / "data" / "cases" / "CFR" / "whatsapp"
    wa.mkdir(parents=True)
    audio = wa / "PTT-0001.opus"
    audio.write_bytes(b"OggS-french-latin-audio")

    runs_dir = tmp_path / "runs" / "CFR"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CFR-item-001",
                    "case_id": "CFR",
                    "role": "customer",
                    "sent_at": "2026-11-28T12:00:00+05:30",
                    "kind": "audio",
                    "path": "PTT-0001.opus",
                    "doc_type": "voice_note",
                }
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(audio)), "language": "hi"},
        {
            "text": "six solar panneaux installes",
            "language": "fr",
            "language_conf": 0.96,
            "confidence": 0.92,
            "segments": [{"start": 0.0, "end": 2.1, "text": "six solar panneaux installes"}],
        },
    )

    _setup_replay_env(tmp_path, fx_dir, monkeypatch)
    records = voice_case("CFR", root=tmp_path)
    assert len(records) == 1
    rec = records[0]
    assert rec["language"] == "unknown"
    assert rec["language_conf"] == 0.0
    assert rec["low_confidence"] is True
    assert rec["needs_rerun"] is True
    assert rec["route"] == "ask_path"
    assert rec["ask_reason"] == "low_confidence"
    assert rec["english_text"] is None
    assert rec["fields"] == {}

    voice_schema = json.loads((ROOT / "schemas" / "voice_note.schema.json").read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(voice_schema).iter_errors(rec))


def test_voice_spoken_pii_redacted_and_sender_hint_audio(tmp_path: Path, monkeypatch) -> None:
    from surya import sie_client
    from surya.extract import DOC_SCHEMAS
    from surya.voice import _infer_language_hint, voice_case
    from tools.scan_pii import PATTERNS

    # Empty sender must default to 'hi' rather than matching another sender's text;
    # prior resolved audio items for the same sender supply the hint for subsequent audio.
    classified_hint = [
        {"item_id": "H-1", "sender": "Alice", "kind": "text", "language": "en"},
        {"item_id": "H-2", "sender": "", "kind": "audio"},
        {"item_id": "H-3", "sender": "Bob", "kind": "audio", "language": "en"},
        {"item_id": "H-4", "sender": "Bob", "kind": "audio"},
    ]
    assert _infer_language_hint(classified_hint[1], classified_hint) == "hi"
    assert _infer_language_hint(classified_hint[3], classified_hint) == "en"

    test_aadhaar = "0100 0000 0417"
    phone_plus91 = "+91 " + "98765" + "43210"
    acct = "987654" + "321098"
    raw_hi = f"6 panel lag gaye, mera aadhaar {test_aadhaar}, account no {acct}, phone {phone_plus91}"
    masked_hi = "6 panel lag gaye, mera aadhaar XXXX XXXX 0417, account no XXXX XXXX 1098, phone XXXXXX3210"
    raw_en = f"6 panels installed, my aadhaar {test_aadhaar}, account no {acct}, phone {phone_plus91}"
    masked_en = "6 panels installed, my aadhaar XXXX XXXX 0417, account no XXXX XXXX 1098, phone XXXXXX3210"

    wa = tmp_path / "data" / "cases" / "CPII" / "whatsapp"
    wa.mkdir(parents=True)
    audio = wa / "PTT-0001.opus"
    audio.write_bytes(b"OggS-spoken-pii-clip")
    runs_dir = tmp_path / "runs" / "CPII"
    runs_dir.mkdir(parents=True)
    (runs_dir / "classified.json").write_text(
        json.dumps(
            [
                {
                    "item_id": "CPII-item-001",
                    "case_id": "CPII",
                    "sender": "Raju Crew",
                    "role": "crew",
                    "sent_at": "2026-11-28T13:00:00+05:30",
                    "kind": "audio",
                    "path": "PTT-0001.opus",
                    "doc_type": "voice_note",
                }
            ]
        ),
        encoding="utf-8",
    )

    fx_dir = tmp_path / "fixtures"
    fx_dir.mkdir()
    asr_model = sie_client.model_id("asr")
    tr_model = sie_client.model_id("translator")
    ext_model = sie_client.model_id("extractor")

    _write_fixture(
        fx_dir,
        "transcribe",
        asr_model,
        {"audio": sie_client._file_digest(str(audio)), "language": "hi"},
        {
            "text": raw_hi,
            "language": "hi",
            "language_conf": 0.94,
            "confidence": 0.92,
            "segments": [{"start": 0.0, "end": 4.0, "text": raw_hi}],
        },
    )
    _write_fixture(fx_dir, "translate", tr_model, {"text": masked_hi, "target": "en"}, raw_en)
    _write_fixture(
        fx_dir,
        "extract",
        ext_model,
        {"text": masked_en, "labels": None, "schema": DOC_SCHEMAS["voice_note"]},
        {"fields": {"module_count": {"value": "6", "confidence": 0.95}, "status": {"value": "installed", "confidence": 0.9}}},
    )

    _setup_replay_env(tmp_path, fx_dir, monkeypatch)
    records = voice_case("CPII", root=tmp_path)
    assert len(records) == 1
    rec = records[0]
    assert rec["transcript"] == masked_hi
    assert rec["segments"] == [{"start": 0.0, "end": 4.0, "text": masked_hi}]
    assert rec["english_text"] == masked_en
    assert rec["fields"]["module_count"]["normalized"] == 6

    for artefact in ("voice_notes.json", "readings.json", "translations.json"):
        raw = (runs_dir / artefact).read_text(encoding="utf-8")
        for secret in (test_aadhaar, phone_plus91, acct):
            assert secret not in raw, f"{artefact} leaked {secret!r}"
        for rule, pattern in PATTERNS:
            assert not pattern.search(raw), f"{artefact} matched {rule}"


