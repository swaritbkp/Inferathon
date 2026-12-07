"""Adds the live run's real verdicts and approvals to video/data/live_telemetry.json.

Reads case_report.json from the scratch working copy that live_capture.py ran in.
  python video/scripts/enrich_telemetry.py <scratch_dir>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "video" / "data" / "live_telemetry.json"
FIX = {"CLASSIFY_IMAGE": "PHOTO_TYPED"}


def main(scratch: str) -> None:
    d = json.loads(OUT.read_text(encoding="utf-8"))
    for c in d["calls"]:
        c["tag"] = FIX.get(c["tag"], c["tag"])
        if c["method"] == "rerank" or c["model"].endswith("Reranker-0.6B"):
            c["tag"] = "RERANKED"
    for cid in d["cases"]:
        rep = json.loads((Path(scratch) / "runs" / cid / "case_report.json").read_text(encoding="utf-8"))
        d["cases"][cid]["verdicts"] = [
            {"rule_id": v["rule_id"], "status": v["status"], "reason_code": v.get("reason_code")}
            for v in rep["verdicts"] if v["status"] not in ("pass", "not_applicable")]
        d["cases"][cid]["approvals"] = [
            {"kind": a["kind"], "status": a["status"], "fraud_flag": a.get("fraud_flag", False)} for a in rep["approvals"]]
        d["cases"][cid].pop("holds", None)
    # Cache hits here are repeats of an identical request inside this same fresh live run (no cache existed
    # before it started), so every call in the window was produced by this live run.
    d["source_badge"] = "LIVE SIE SERVERLESS"
    d["note"] = ("Fresh isolated live run (empty cache). cache_hit=true rows repeat an identical request made "
                 "earlier in this same run and cost $0.")
    OUT.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in d["cases"].items()}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
