"""Deploy the static site to the gh-pages branch (GitHub Pages), without touching the main working tree.

Stages, in a temp folder, only:
  index.html, guide.html, scheme.html   docs/site/dist/ (built here by tools/build_site.py)
  deck.html                       docs/submission/PITCH_DECK.html (also as runs/report/deck.html)
  runs/report/*.html              the workbench and case pages (run `surya demo --all` first)
  runs/<case>/case_report.json, design.json, forms/*.pdf   for every case with a report
  .nojekyll, .gitattributes
then refuses any .env, .py or .mp4 file, commits on an orphan branch with line-ending conversion off
(MOCK PDFs stay byte-exact) and force-pushes it to origin gh-pages.

Usage: uv run python tools/deploy_pages.py [--dry-run] [--keep DIR]
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_site

CASE_RE = re.compile(r"^[CE]\d+$")
ALLOWED_EXTS = {".html", ".json", ".pdf"}
ALLOWED_NAMES = {".nojekyll", ".gitattributes"}
FORBIDDEN = (".env", ".py", ".mp4")
# Relative targets that exist on the deployed site (used by tests to check links).
SITE_PAGES = ("index.html", "guide.html", "scheme.html", "deck.html", "runs/report/index.html")


def stage(dest: Path, root: Path = ROOT, build: bool = True) -> list[Path]:
    if build:
        build_site.build(root)
    dist = root / "docs" / "site" / "dist"
    report = root / "runs" / "report"
    deck = root / "docs" / "submission" / "PITCH_DECK.html"
    for need in (dist / "index.html", dist / "guide.html", dist / "scheme.html", deck, report / "index.html"):
        if not need.exists():
            raise FileNotFoundError(f"missing {need.relative_to(root)}: build it first (see the module docstring)")
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(dist / "index.html", dest / "index.html")
    shutil.copyfile(dist / "guide.html", dest / "guide.html")
    shutil.copyfile(dist / "scheme.html", dest / "scheme.html")
    shutil.copyfile(deck, dest / "deck.html")
    (dest / "runs" / "report").mkdir(parents=True, exist_ok=True)
    for f in sorted(report.glob("*.html")):
        shutil.copyfile(f, dest / "runs" / "report" / f.name)
    shutil.copyfile(deck, dest / "runs" / "report" / "deck.html")  # the workbench links ./deck.html
    for case in sorted(p for p in (root / "runs").iterdir() if p.is_dir() and CASE_RE.match(p.name)):
        if not (case / "case_report.json").exists():
            continue
        out = dest / "runs" / case.name
        out.mkdir(parents=True, exist_ok=True)
        for name in ("case_report.json", "design.json"):
            if (case / name).exists():
                shutil.copyfile(case / name, out / name)
        pdfs = sorted((case / "forms").glob("*.pdf")) if (case / "forms").is_dir() else []
        if pdfs:
            (out / "forms").mkdir(exist_ok=True)
            for pdf in pdfs:
                shutil.copyfile(pdf, out / "forms" / pdf.name)
    (dest / ".nojekyll").write_text("", encoding="utf-8")
    (dest / ".gitattributes").write_text("* -text\n*.pdf binary\n", encoding="utf-8")
    files = sorted(p for p in dest.rglob("*") if p.is_file() and ".git" not in p.relative_to(dest).parts)
    verify(files, dest)
    return files


def verify(files: list[Path], base: Path) -> None:
    for f in files:
        rel = f.relative_to(base).as_posix()
        if f.name.startswith(".env") or f.suffix.lower() in FORBIDDEN:
            raise RuntimeError(f"refusing to deploy {rel}")
        if f.name not in ALLOWED_NAMES and f.suffix.lower() not in ALLOWED_EXTS:
            raise RuntimeError(f"unexpected file type in staging: {rel}")


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def push(dest: Path, root: Path = ROOT) -> str:
    remote = _git(root, "remote", "get-url", "origin")
    name = _git(root, "config", "user.name")
    email = _git(root, "config", "user.email")
    _git(dest, "init", "-q", "-b", "gh-pages")
    _git(dest, "config", "core.autocrlf", "false")
    _git(dest, "config", "core.safecrlf", "false")
    _git(dest, "add", "-A")
    _git(dest, "-c", f"user.name={name}", "-c", f"user.email={email}", "commit", "-q", "-m",
         "Publish Surya Desk site: landing page, user guide, workbench, deck (synthetic data, MOCK only)")
    subprocess.run(["git", "push", "-q", "-f", remote, "gh-pages"], cwd=dest, check=True)
    return _git(dest, "rev-parse", "--short", "HEAD")


def main() -> int:
    ap = argparse.ArgumentParser(description="Deploy the static site to gh-pages.")
    ap.add_argument("--dry-run", action="store_true", help="stage and verify only; do not push")
    ap.add_argument("--keep", type=Path, help="stage into this folder instead of a temp folder")
    a = ap.parse_args()
    tmp = None
    dest = a.keep
    if dest is None:
        tmp = tempfile.mkdtemp(prefix="surya-pages-")
        dest = Path(tmp)
    try:
        files = stage(dest)
        size = sum(f.stat().st_size for f in files)
        print(f"staged {len(files)} files, {size / 1024:.0f} KB, in {dest}")
        if a.dry_run:
            return 0
        sha = push(dest)
        print(f"pushed gh-pages {sha}; GitHub Pages rebuilds in about a minute: {build_site.load_config()['site_url']}")
        return 0
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
