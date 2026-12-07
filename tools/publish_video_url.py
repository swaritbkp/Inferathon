"""Publish the demo-video link everywhere in one command (idempotent: re-run with a corrected URL any time).

  uv run python tools/publish_video_url.py https://youtu.be/XXXX [--deploy]

1. Validates the URL (https, a host, not a placeholder).
2. Saves it as video_url in docs/site/site_config.json.
3. Rewrites the text between <!-- VIDEO_URL_START --> and <!-- VIDEO_URL_END --> in README.md,
   docs/submission/GEEK_SPACE_SUBMISSION.md and docs/USER_GUIDE.md.
4. Rebuilds docs/site/dist/{index,guide}.html, docs/submission/PITCH_DECK.html (slide 11 of 11),
   artifacts/Surya-Desk-Pitch-Deck.pdf (needs Chrome + puppeteer-core) and
   artifacts/Surya-Desk-Pitch-Deck.pptx (needs pptxgenjs + the pptx skill's apply_theme.js).
   A missing optional tool is reported with the exact step to run; nothing else is skipped.
5. With --deploy, runs tools/deploy_pages.py. Always prints the git lines to commit and push main.

Optional tool locations (environment variables, else the defaults below):
  CHROME_PATH, PUPPETEER_CORE_DIR, PPTXGENJS_NODE_PATH, PPTX_APPLY_THEME
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import build_site

START, END = build_site.VIDEO_START, build_site.VIDEO_END
LENGTH = "4:10"
DOCS = {
    "README.md": (lambda u: f"Demo video ({LENGTH}): {u}", f"Demo video ({LENGTH}): link publishing shortly"),
    "docs/submission/GEEK_SPACE_SUBMISSION.md": (lambda u: f"**Demo video ({LENGTH}):** {u}",
                                                  f"**Demo video ({LENGTH}):** link publishing shortly"),
    "docs/USER_GUIDE.md": (lambda u: f"Demo video ({LENGTH}): {u}",
                           (f"Demo video ({LENGTH}): link publishing shortly. The file is "
                            "`artifacts/surya-desk-demo.mp4` in a local build.")),
}
PLACEHOLDER = re.compile(r"PASTE|YOUR[_ -]?|\[|\]|<|>|example\.(com|org)", re.IGNORECASE)
DEFAULTS = {
    "CHROME_PATH": "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "PUPPETEER_CORE_DIR": "C:/Users/S/AppData/Local/npm-cache/_npx/702923228c2ce1e6/node_modules/puppeteer-core",
    # durable copies outside the repo (pptxgenjs from npm; apply_theme.js from the pptx skill)
    "PPTXGENJS_NODE_PATH": str(Path.home() / ".surya-tools" / "node_modules"),
    "PPTX_APPLY_THEME": str(Path.home() / ".surya-tools" / "apply_theme.js"),
}


def validate(url: str) -> str:
    url = (url or "").strip()
    p = urlparse(url)
    if p.scheme != "https" or not p.netloc or "." not in p.netloc:
        raise ValueError(f"not an https URL with a host: {url!r}")
    if PLACEHOLDER.search(url) or any(c.isspace() for c in url):
        raise ValueError(f"looks like a placeholder, not a real link: {url!r}")
    return url


def set_marker(text: str, inner: str, name: str) -> str:
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError(f"{name}: needs exactly one {START} ... {END} pair")
    return re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _m: START + inner + END, text, flags=re.DOTALL)


def update_docs(url: str, root: Path) -> list[Path]:
    cfg_path = root / "docs" / "site" / "site_config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["video_url"] = url
    cfg_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    changed = [cfg_path]
    for rel, (filled, empty) in DOCS.items():
        p = root / rel
        p.write_text(set_marker(p.read_text(encoding="utf-8"), filled(url) if url else empty, rel), encoding="utf-8")
        changed.append(p)
    return changed


def _tool(name: str) -> str:
    return os.environ.get(name) or DEFAULTS[name]


def rebuild_deck(url: str, root: Path) -> list[str]:
    """Deck HTML always; PDF and PPTX when their tools are present. Returns notes for anything not done."""
    notes: list[str] = []
    subprocess.run([sys.executable, str(TOOLS / "build_deck.py"), "--video-url", url], cwd=root, check=True)
    chrome, pptr = _tool("CHROME_PATH"), _tool("PUPPETEER_CORE_DIR")
    node = shutil.which("node")
    deck = root / "docs" / "submission" / "PITCH_DECK.html"
    pdf = root / "artifacts" / "Surya-Desk-Pitch-Deck.pdf"
    if node and Path(chrome).exists() and Path(pptr).exists():
        subprocess.run([node, str(TOOLS / "deck_pdf.mjs"), pptr, chrome, str(deck), str(pdf)], cwd=root, check=True)
    else:
        notes.append("PDF not rebuilt: set CHROME_PATH and PUPPETEER_CORE_DIR, then run "
                     "node tools/deck_pdf.mjs <puppeteer-core dir> <chrome.exe> docs/submission/PITCH_DECK.html "
                     "artifacts/Surya-Desk-Pitch-Deck.pdf")
    npath, theme = _tool("PPTXGENJS_NODE_PATH"), _tool("PPTX_APPLY_THEME")
    if node and Path(npath, "pptxgenjs").exists() and Path(theme).exists():
        env = {**os.environ, "NODE_PATH": npath, "VIDEO_URL": url}
        subprocess.run([node, str(TOOLS / "build_pptx.cjs"), theme, str(root / "artifacts" / "Surya-Desk-Pitch-Deck.pptx")],
                       cwd=root, check=True, env=env)
    else:
        notes.append("PPTX not rebuilt: needs pptxgenjs (npm install pptxgenjs; set PPTXGENJS_NODE_PATH to its "
                     "node_modules) and the pptx skill's apply_theme.js (PPTX_APPLY_THEME); then run "
                     "VIDEO_URL=<url> NODE_PATH=<node_modules> node tools/build_pptx.cjs <apply_theme.js> "
                     "artifacts/Surya-Desk-Pitch-Deck.pptx")
    return notes


def publish(url: str, root: Path = ROOT, deck: bool = True, deploy: bool = False) -> list[str]:
    url = validate(url)
    update_docs(url, root)
    build_site.build(root)
    notes = rebuild_deck(url, root) if deck else []
    if deploy:
        subprocess.run([sys.executable, str(TOOLS / "deploy_pages.py")], cwd=root, check=True)
    return notes


def main() -> int:
    ap = argparse.ArgumentParser(description="Publish the demo-video URL to every doc, page and deck.")
    ap.add_argument("url")
    ap.add_argument("--deploy", action="store_true", help="also redeploy GitHub Pages")
    a = ap.parse_args()
    try:
        notes = publish(a.url, deploy=a.deploy)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"Video URL published: {a.url.strip()}")
    for n in notes:
        print("Note:", n)
    print("Now commit and push main:")
    print("  git add README.md docs/USER_GUIDE.md docs/submission/GEEK_SPACE_SUBMISSION.md docs/submission/PITCH_DECK.html "
          "docs/site/site_config.json artifacts/Surya-Desk-Pitch-Deck.pdf artifacts/Surya-Desk-Pitch-Deck.pptx")
    print('  git commit -m "docs: publish demo video link"; git push origin main')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
