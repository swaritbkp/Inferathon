"""Isolated live SIE Serverless capture of C4 and C5 for the demo film's telemetry HUD.

Copies the pipeline into a scratch working copy (so the tracked repo's runs/ and .cache/ are never
touched), runs C4 and C5 with SIE_MODE=live, and stamps every SIE call with the wall-clock time it
returned. Writes video/data/live_telemetry.json. Never prints or stores the key: it is read from
.env into this process's environment only.

Run from the repo root:
  .venv/Scripts/python.exe video/scripts/live_capture.py <scratch_dir>
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "video" / "data" / "live_telemetry.json"
CASES = ["C4", "C5"]
CASE_BUDGET_S = 240


def load_env() -> None:
    for line in (REPO / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def make_copy(dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for name in ["src", "config", "data", "rules", "schemas", "templates", "pyproject.toml"]:
        s = REPO / name
        if s.is_dir():
            shutil.copytree(s, dst / name, ignore=shutil.ignore_patterns("__pycache__"))
        elif s.exists():
            shutil.copy2(s, dst / name)
    fx = REPO / "tests" / "fixtures"
    if fx.exists():
        shutil.copytree(fx, dst / "tests" / "fixtures")


TAGS = {  # redacted, PII-free result tags by stage/method
    ("classify", "classify_image"): "DOC_TYPED", ("classify", "classify_text"): "INTENT",
    ("redact", "redact"): "KYC_MASKED", ("guard", "guard"): "GUARD_SAFE",
}


def tag_for(stage: str, method: str, resp) -> str:
    if method == "guard":
        s = json.dumps(resp).lower()
        return "GUARD_BLOCK" if "unsafe" in s else "GUARD_SAFE"
    if method in ("ocr",):
        return "TEXT_READ"
    if method == "detect":
        return "BOXES"
    if method in ("embed", "encode"):
        return "VECTORS"
    if method == "rerank":
        return "RERANKED"
    if method == "extract":
        return "SPANS"
    if method == "translate":
        return "HI<->EN"
    if method == "transcribe" or method == "asr":
        return "TRANSCRIPT"
    if method == "generate":
        return "DRAFT"
    return TAGS.get((stage, method), method.upper())


def main(scratch: str) -> None:
    load_env()
    if not os.environ.get("SIE_API_KEY"):
        sys.exit("SIE_API_KEY missing: cannot run live")
    work = Path(scratch)
    make_copy(work)
    os.environ["SIE_MODE"] = "live"
    sys.path.insert(0, str(work / "src"))
    import surya.sie_client as sc

    assert Path(sc.__file__).resolve().is_relative_to(work.resolve()), sc.__file__
    rows: list[dict] = []
    orig_call = sc.SIE._call

    def stamped_call(self, method, key, payload):
        t0 = time.time()
        resp = orig_call(self, method, key, payload)
        t1 = time.time()
        model = sc.model_id(key)
        rows.append({
            "t_start": t0, "t_end": t1, "case": self.case_id, "stage": self.stage, "method": method,
            "model_key": key, "served_model": sc.served_id(model),
            "latency_ms": int((t1 - t0) * 1000), "tag": tag_for(self.stage, method, resp),
        })
        return resp

    sc.SIE._call = stamped_call
    from surya.pipeline import run_case

    reports = {}
    for cid in CASES:
        t0 = time.time()
        out = run_case(cid, root=work)
        reports[cid] = {"seconds": round(time.time() - t0, 1), "readiness": out["report"]["readiness"],
                        "calls": out["report"]["sie_usage"]["calls"], "cost_usd": out["report"]["sie_usage"]["cost_usd"]}
        print(cid, reports[cid], flush=True)
        if time.time() - t0 > CASE_BUDGET_S:
            print(f"{cid} exceeded budget", flush=True)

    # join the logged status/cost (same order as calls) from the scratch copy's sie_calls.jsonl
    for cid in CASES:
        logs = [json.loads(x) for x in (work / "runs" / cid / "sie_calls.jsonl").read_text(encoding="utf-8").splitlines()]
        mine = [r for r in rows if r["case"] == cid]
        assert len(logs) == len(mine), (cid, len(logs), len(mine))
        for r, lg in zip(mine, logs, strict=True):
            r["status"] = lg["status"]
            r["cost_usd"] = lg["cost_usd"]
            r["cache_hit"] = lg["cache_hit"]
    live = [r for r in rows if r.get("status") == "ok"]
    calls = []
    for r in rows:
        ts = datetime.fromtimestamp(r["t_end"]).strftime("%H:%M:%S.%f")[:-3]
        calls.append({
            "ts": ts, "case": r["case"], "stage": r["stage"], "method": r["method"], "model": r["served_model"],
            "latency_ms": r["latency_ms"], "http": "200 OK" if r["status"] == "ok" else r["status"],
            "cost_usd": r["cost_usd"], "tag": r["tag"], "cache_hit": r["cache_hit"],
        })
    for cid in CASES:
        rep = json.loads((work / "runs" / cid / "case_report.json").read_text(encoding="utf-8"))
        reports[cid]["holds"] = [c.get("rule_id") for c in rep.get("checks", []) if c.get("verdict") in ("hold", "fail", "block")][:8]
        reports[cid]["approvals"] = [a.get("kind") for a in rep.get("approvals", [])]
    data = {
        "source_badge": "LIVE SIE SERVERLESS" if len(live) == len(rows) else "LIVE SIE SERVERLESS (partial cache)",
        "captured_on": datetime.fromtimestamp(rows[0]["t_end"]).strftime("%Y-%m-%d"),
        "window": [calls[0]["ts"], calls[-1]["ts"]],
        "usd_per_credit": 0.00001,
        "cases": reports,
        "live_calls": len(live), "total_calls": len(rows),
        "total_cost_usd": round(sum(r["cost_usd"] or 0 for r in rows), 6),
        "models_called": sorted({r["served_model"] for r in rows}),
        "calls": calls,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", OUT, "calls", len(rows), "live", len(live), "cost", data["total_cost_usd"], "window", data["window"])


if __name__ == "__main__":
    main(sys.argv[1])
