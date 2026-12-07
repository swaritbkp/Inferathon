"""Regression tests from the first live SIE run (7 Dec 2026, D-017): real Grounding DINO boxes and GLiNER2 output."""
from __future__ import annotations

from surya.extract import _normalize_serials
from surya.photo_check import _filter_boxes

# Live Grounding DINO on data/cases/C1/whatsapp/IMG-0005.jpg (6 panels, 2 rows): group box, 6 panels, overlay strip.
LIVE_C1_ARRAY = [
    {"box": [32, 261, 1250, 927], "score": 0.558},
    {"box": [185, 259, 465, 427], "score": 0.383},
    {"box": [493, 260, 772, 428], "score": 0.382},
    {"box": [802, 260, 1080, 428], "score": 0.37},
    {"box": [21, 802, 701, 937], "score": 0.31},
    {"box": [493, 457, 772, 625], "score": 0.3},
    {"box": [186, 456, 464, 624], "score": 0.289},
    {"box": [803, 456, 1080, 624], "score": 0.278},
]


def test_live_dino_array_counts_six_panels() -> None:
    boxes = _filter_boxes(LIVE_C1_ARRAY, 0.35)
    assert len(boxes) == 6
    assert [32.0, 261.0, 1250.0, 927.0] not in boxes  # group box around the whole array
    assert [21.0, 802.0, 701.0, 937.0] not in boxes  # overlay strip


def test_high_scoring_fixtures_keep_fixed_cut() -> None:
    boxes = [{"box": [100 * i, 0, 100 * i + 90, 60], "score": 0.9} for i in range(4)]
    noise = [{"box": [500, 0, 590, 60], "score": 0.34}]
    assert len(_filter_boxes(boxes + noise, 0.35)) == 4  # 0.34 < min(0.35, 0.6 * 0.9)


def test_no_single_boxes_means_no_panels() -> None:
    assert _filter_boxes([], 0.35) == []
    assert _filter_boxes([{"box": [0, 0, 10, 10], "score": 0.1}], 0.35) == []


def test_serials_need_digits() -> None:
    assert _normalize_serials(["SERIAL", "NUMBER"]) == ([], [])
    assert _normalize_serials(["pr540-26-000101, PR540-26-000102"]) == (
        ["PR540-26-000101", "PR540-26-000102"], ["PR540-26-000101", "PR540-26-000102"])


def test_entity_values_stop_at_line_break() -> None:
    from surya.extract import _parse_entities_list

    out = _parse_entities_list([{"label": "module_model", "text": "PR-M540-HC\n\nALMM", "score": 0.94, "start": 1, "end": 9}])
    assert out["module_model"]["value"] == "PR-M540-HC"


def test_inverter_serial_needs_digits() -> None:
    from surya.extract import _normalize_field

    assert _normalize_field("inverter_serial", "STICKER") == ("", None)
    assert _normalize_field("inverter_serial", "INV3K-24-0093")[1] == "INV3K-24-0093"


def test_almm_tie_asks_and_is_settled_only_by_another_item() -> None:
    from surya.match import resolve_almm_ties

    tied = {"match_id": "C2:almm_model:C2-item-005", "kind": "almm_model", "decision": "ask", "chosen": None,
            "explanation": "MOD-ALMM: ... ask which one rather than guess.", "tied_refs": ["MOCK-0006", "MOCK-0417"]}
    dcr = {"match_id": "C2:almm_model:C2-item-008", "kind": "almm_model", "decision": "match", "chosen": "MOCK-0417",
           "explanation": "exact"}
    settled = resolve_almm_ties([dict(tied), dcr])[0]
    assert settled["decision"] == "match" and settled["chosen"] == "MOCK-0417" and "C2-item-008" in settled["explanation"]
    alone = resolve_almm_ties([dict(tied)])[0]
    assert alone["decision"] == "ask" and alone["chosen"] is None and "tied_refs" not in alone


def test_honorific_is_never_a_name() -> None:
    """Live E8: GLiNER2 tagged 'bhaiya' (brother) in a Hinglish greeting as a name -> false name-mismatch hold (D-019)."""
    from surya.extract import _normalize_field

    assert _normalize_field("name", "bhaiya") == ("", None)
    assert _normalize_field("name", "Bhaiya ji") == ("", None)
    assert _normalize_field("holder_name", "भैया") == ("", None)
    assert _normalize_field("name", "Vikram bhaiya") == ("Vikram bhaiya", "Vikram bhaiya")
    assert _normalize_field("name", "Vikramjeet Singh") == ("Vikramjeet Singh", "Vikramjeet Singh")
