"""Shared fixtures. `pipeline_root` builds every demo case from the forged WhatsApp folders in replay mode
inside a temp copy of the repo inputs, so tests never depend on a pre-existing (gitignored) `runs/`."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("SIE_MODE", "replay")


def _copy_inputs(dst: Path) -> None:
    for rel in ("config", "rules", "schemas", "data"):
        shutil.copytree(ROOT / rel, dst / rel)


@pytest.fixture(scope="session")
def pipeline_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Temp root with runs/C1..C5 produced by `surya.pipeline.run_case` (replay only)."""
    from surya import cli, sie_client
    from surya.pipeline import DEMO_CASES, run_case

    dst = tmp_path_factory.mktemp("pipeline")
    _copy_inputs(dst)
    mp = pytest.MonkeyPatch()
    mp.setenv("SIE_MODE", "replay")
    mp.setattr(sie_client, "ROOT", dst)
    mp.setattr(cli, "ROOT", dst)
    try:
        for cid in DEMO_CASES:
            run_case(cid, root=dst)
    finally:
        mp.undo()
    return dst


@pytest.fixture
def case_root(pipeline_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Per-test writable copy of `pipeline_root` with SIE + CLI roots pointed at it."""
    from surya import cli, sie_client

    dst = tmp_path / "root"
    shutil.copytree(pipeline_root, dst)
    monkeypatch.setenv("SIE_MODE", "replay")
    monkeypatch.setattr(sie_client, "ROOT", dst)
    monkeypatch.setattr(cli, "ROOT", dst)
    return dst


@pytest.fixture(scope="session")
def all_cases_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Temp root with runs/ for every demo case and eval variant (C1-C5, E1-E11), replay only."""
    from surya import cli, sie_client
    from surya.pipeline import DEMO_CASES, EVAL_VARIANTS, run_case

    dst = tmp_path_factory.mktemp("all_cases")
    _copy_inputs(dst)
    mp = pytest.MonkeyPatch()
    mp.setenv("SIE_MODE", "replay")
    mp.setattr(sie_client, "ROOT", dst)
    mp.setattr(cli, "ROOT", dst)
    try:
        for cid in (*DEMO_CASES, *EVAL_VARIANTS):
            run_case(cid, root=dst)
    finally:
        mp.undo()
    return dst
