"""Write deterministic offline replay fixtures (D-008) for SIE calls that have no recording yet.

Usage (never touches the network; SIE_MODE is forced to replay):
    uv run python tools/synth_fixtures.py photo C2
    uv run python tools/synth_fixtures.py replies C1 C3 ...
    uv run python tools/synth_fixtures.py decision C5 C5-A-bank-change approve|reject

Each fixture is tagged `"replay_source": "synthetic_offline_fixture_D008"` so live recordings
(`SIE_MODE=record`) can later replace them one for one. Responses are built from the case's own
forged inputs, never from a model.
"""
from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

os.environ["SIE_MODE"] = "replay"

import yaml

from surya import sie_client

SOURCE_TAG = "synthetic_offline_fixture_D008"
Responder = Callable[[str, str, dict[str, Any]], Any]
_ORIG_CALL = sie_client.SIE._call


def _truth(case_id: str) -> dict[str, Any]:
    raw = yaml.safe_load((ROOT / "data" / "cases" / case_id / "case.yaml").read_text(encoding="utf-8")) or {}
    return raw.get("truth", {})


def install(responder: Responder) -> list[str]:
    """Patch SIE._call so a missing replay fixture is synthesized by `responder` and written to disk."""
    written: list[str] = []
    orig = _ORIG_CALL

    def _call(self: Any, method: str, key: str, payload: dict[str, Any]) -> Any:
        model = sie_client.model_id(key)
        k = sie_client._key(method, model, {p: v for p, v in payload.items() if p != "_path"})
        fx = sie_client.FIXTURES / f"{k}.json"
        if not fx.exists():
            resp = responder(method, key, payload)
            fx.parent.mkdir(parents=True, exist_ok=True)
            record = {"method": method, "model": model, "replay_source": SOURCE_TAG, "response": resp}
            fx.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            written.append(fx.name)
        return orig(self, method, key, payload)

    sie_client.SIE._call = _call  # type: ignore[method-assign]
    return written


_PANEL_BOXES = [
    [185.0, 260.0, 465.0, 430.0], [493.0, 260.0, 773.0, 430.0], [801.0, 260.0, 1081.0, 430.0],
    [185.0, 456.0, 465.0, 626.0], [493.0, 456.0, 773.0, 626.0], [801.0, 456.0, 1081.0, 626.0],
]


def photo_responder(case_id: str) -> Responder:
    """Responses for a clean, legible photo set (array, inverter label, selfie) of `case_id`."""
    truth = _truth(case_id)
    site, plant = truth.get("site", {}), truth.get("plant", {})
    raw = yaml.safe_load((ROOT / "data" / "cases" / case_id / "case.yaml").read_text(encoding="utf-8"))
    photo_at = next((str(i["at"]) for i in raw.get("items", []) if i.get("make") == "array_photo"), "")
    d, t = photo_at.split(" ") if " " in photo_at else ("", "")
    stamp = "/".join(reversed(d.split("-"))) + f" {t} IST" if d else ""

    def respond(method: str, key: str, payload: dict[str, Any]) -> Any:
        path = str(payload.get("_path", ""))
        if method == "detect":
            prompt = (payload.get("prompts") or [""])[0]
            if prompt == "solar panel":
                return [{"box": b, "score": 0.95, "label": prompt} for b in _PANEL_BOXES[: int(plant.get("module_count", 6))]]
            return [{"box": [280.0, 250.0, 920.0, 620.0], "score": 0.96, "label": prompt}]
        if method == "ocr" and path.endswith("_geo.jpg"):
            text = (f"GPS Map Camera\n{site.get('district')}, {site.get('state')}, India\n"
                    f"Lat {site.get('lat')} deg  Long {site.get('lon')} deg\n{stamp}")
            return {"text": text, "markdown": text, "confidence": 0.95}
        if method == "ocr":
            text = (f"SOLAR GRID-TIE INVERTER\nMODEL: MOCK-3K-1PH\nRATING: {plant.get('capacity_kw')} kW AC\n"
                    f"S/N: {plant.get('inverter_serial')}")
            return {"text": text, "markdown": text, "confidence": 0.95}
        if method == "classify_image":
            labels = payload.get("labels") or []
            return {lab: (0.91 if i == 0 else round(0.09 / max(1, len(labels) - 1), 2)) for i, lab in enumerate(labels)}
        raise KeyError(f"no synthetic photo response for {method}/{key}")

    return respond


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    kind, cases = argv[1], argv[2:]
    total = 0
    if kind == "decision":
        # decision <case> <approval_id> approve|reject : replay the post-decision re-check in a temp copy.
        import shutil
        import tempfile

        from surya.approvals import record_decision
        from surya.pipeline import recheck_after_decision
        from surya.replies import synthetic_reply_responder

        cid, approval_id, choice = cases[0], cases[1], cases[2]
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            for rel in ("config", "rules", "schemas", "data"):
                shutil.copytree(ROOT / rel, troot / rel)
            shutil.copytree(ROOT / "runs" / cid, troot / "runs" / cid)
            sie_client.ROOT = troot
            written = install(synthetic_reply_responder(cid))
            record_decision(cid, approval_id, approve=choice == "approve", root=troot)
            recheck_after_decision(cid, root=troot)
            sie_client.ROOT = ROOT
        print(f"{cid} {approval_id} {choice}: wrote {len(written)} fixture(s)")
        return 0
    for cid in cases:
        if kind == "photo":
            from surya.photo_check import photo_check_case

            written = install(photo_responder(cid))
            photo_check_case(cid)
        elif kind == "replies":
            from surya.guard import guard_case
            from surya.replies import draft_case, synthetic_reply_responder

            written = install(synthetic_reply_responder(cid))
            draft_case(cid)
            guard_case(cid)
        else:
            print(f"unknown kind {kind!r}")
            return 2
        sie_client.SIE._call = _ORIG_CALL  # type: ignore[method-assign]
        total += len(written)
        print(f"{cid}: wrote {len(written)} fixture(s)")
    print(f"total: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
