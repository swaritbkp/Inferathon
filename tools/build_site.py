"""Build the static landing page and user guide: docs/site/dist/{index,guide}.html.

Inputs: docs/site/site_config.json, docs/site/index.template.html, docs/site/guide.template.html,
docs/USER_GUIDE.md and the JPEG crops in docs/site/assets/ (inlined as data URIs, so each page is one
zero-CDN file). Deterministic: the same inputs give byte-identical output.

Usage:
  uv run python tools/build_site.py                    # build
  uv run python tools/build_site.py --refresh-assets   # re-encode crops from video/assets/shots first
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs" / "site"
DIST = SITE / "dist"
ASSETS = SITE / "assets"
SHOTS = ROOT / "video" / "assets" / "shots"
GUIDE_MD = ROOT / "docs" / "USER_GUIDE.md"
# crop name in video/assets/shots -> (asset name, max width)
CROPS = {"crop-blueprint": ("blueprint", 800), "crop-options": ("options", 900), "crop-rescue": ("rescue", 397),
         "crop-quote": ("quote", 900), "crop-c2": ("c2", 832), "crop-c5-after": ("c5after", 832)}
VIDEO_START, VIDEO_END = "<!-- VIDEO_URL_START -->", "<!-- VIDEO_URL_END -->"


def load_config(root: Path = ROOT) -> dict:
    return json.loads((root / "docs" / "site" / "site_config.json").read_text(encoding="utf-8"))


def refresh_assets() -> None:
    from PIL import Image

    ASSETS.mkdir(parents=True, exist_ok=True)
    for crop, (name, max_w) in CROPS.items():
        im = Image.open(SHOTS / f"{crop}.png").convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
        im.save(ASSETS / f"{name}.jpg", "JPEG", quality=80, optimize=True, progressive=True)


def _img(root: Path, name: str) -> str:
    raw = (root / "docs" / "site" / "assets" / f"{name}.jpg").read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def video_cta(cfg: dict) -> str:
    url, length = cfg.get("video_url", "").strip(), cfg.get("video_length", "2:47")
    if url:
        return (f'<a class="btn ghost" id="video" href="{html.escape(url, quote=True)}" rel="noopener">'
                f"Watch the {length} demo video</a>")
    return f'<a class="badge" id="video" href="#quickstart">{length} demo video · link publishing shortly</a>'


# ---------- a small Markdown subset: headings, paragraphs, lists, tables, fenced code, inline code/bold/links ----------

def slug(text: str) -> str:
    s = re.sub(r"<[^>]+>", "", text).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "section"


def inline(text: str) -> str:
    codes: list[str] = []

    def keep(m: re.Match) -> str:
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|\./[^)\s]*|#[^)\s]*)\)",
                  lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', text)
    text = re.sub(r'(?<!href=")(?<!">)(https?://[^\s<)]+[^\s<).,;:])', r'<a href="\1">\1</a>', text)
    return re.sub("\x00(\\d+)\x00", lambda m: codes[int(m.group(1))], text)


def _cells(row: str) -> list[str]:
    row = row.strip().strip("|").replace("\\|", "\x01")
    return [c.strip().replace("\x01", "|") for c in row.split("|")]


def markdown(md: str, video_inner: str) -> tuple[str, list[tuple[str, str]]]:
    md = re.sub(re.escape(VIDEO_START) + r".*?" + re.escape(VIDEO_END),
                lambda _m: "\x02VIDEO\x02", md, flags=re.DOTALL)
    lines = md.splitlines()
    out: list[str] = []
    toc: list[tuple[str, str]] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s == "\x02VIDEO\x02":
            out.append(f'<p class="video" id="video">{video_inner}</p>')
            i += 1
            continue
        if s.startswith("```"):
            indent = len(line) - len(line.lstrip())
            lang = s[3:].strip()
            body = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                body.append(lines[i][indent:] if lines[i][:indent].strip() == "" else lines[i].lstrip())
                i += 1
            i += 1
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            out.append(f'<div class="code"><pre><code{cls}>{html.escape(chr(10).join(body))}\n</code></pre></div>')
            continue
        m = re.match(r"(#{1,3}) (.+)", s)
        if m:
            level, text = len(m.group(1)), inline(m.group(2))
            hid = slug(m.group(2))
            if level == 2:
                toc.append((hid, text))
            out.append(f'<h{level} id="{hid}">{text}</h{level}>')
            i += 1
            continue
        if s.startswith("|") and i + 1 < n and re.match(r"^\|?\s*:?-{3,}", lines[i + 1].strip()):
            head = _cells(s)
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            th = "".join(f"<th>{inline(c)}</th>" for c in head)
            tb = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows)
            out.append(f'<div class="tbl"><table><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table></div>')
            continue
        lm = re.match(r"(\d+)\. |- ", s)
        if lm:
            ordered = s[0].isdigit()
            start = int(lm.group(1)) if ordered else 1
            items: list[str] = []
            while i < n:
                cur = lines[i].strip()
                im = re.match(r"(\d+)\. (.*)|- (.*)", cur)
                if im and (cur[0].isdigit()) == ordered and not lines[i].startswith(" "):
                    items.append(im.group(2) if ordered else im.group(3))
                    i += 1
                elif cur and lines[i].startswith(" ") and not cur.startswith("```") and items:
                    items[-1] += " " + cur
                    i += 1
                else:
                    break
            tag = "ol" if ordered else "ul"
            st = f' start="{start}"' if ordered and start != 1 else ""
            out.append(f"<{tag}{st}>" + "".join(f"<li>{inline(t)}</li>" for t in items) + f"</{tag}>")
            continue
        para = [s]
        i += 1
        while i < n and lines[i].strip() and not re.match(r"(#{1,3} |```|\||- |\d+\. )", lines[i].strip()):
            para.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out), toc


def guide_video_inner(cfg: dict) -> str:
    url, length = cfg.get("video_url", "").strip(), cfg.get("video_length", "2:47")
    if url:
        u = html.escape(url, quote=True)
        return f'Demo video ({length}): <a href="{u}" rel="noopener">{u}</a>'
    return f"Demo video ({length}): link publishing shortly."


MD_PAGES = {"guide": "USER_GUIDE.md", "scheme": "PM_SURYA_GHAR_SCHEME.md"}


def _md_page(root: Path, cfg: dict, common: dict, md_name: str, key: str, title: str) -> Path:
    """Render docs/<md_name> into docs/site/dist/<key>.html with the shared guide template."""
    site = root / "docs" / "site"
    body, toc = markdown((root / "docs" / md_name).read_text(encoding="utf-8"), guide_video_inner(cfg))
    toc_html = "<ol>" + "".join(f'<li><a href="#{h}">{re.sub(r"^\d+\. ", "", t)}</a></li>' for h, t in toc) + "</ol>"
    g = (site / "guide.template.html").read_text(encoding="utf-8")
    g = g.replace("{{TOC}}", toc_html).replace("{{BODY}}", body).replace("{{TITLE}}", html.escape(title))
    for k in MD_PAGES:
        g = g.replace("{{CUR_" + k + "}}", ' aria-current="page"' if k == key else "")
    for k, v in common.items():
        g = g.replace(k, v)
    if "{{" in g:
        raise ValueError(f"unfilled placeholder in {key}.html")
    out = site / "dist" / f"{key}.html"
    out.write_text(g, encoding="utf-8", newline="\n")
    return out


def build(root: Path = ROOT) -> tuple[Path, Path]:
    cfg = load_config(root)
    site = root / "docs" / "site"
    dist = site / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    common = {"{{REPO_URL}}": html.escape(cfg["repo_url"], quote=True),
              "{{ATTRIBUTION}}": html.escape(cfg["attribution"])}

    page = (site / "index.template.html").read_text(encoding="utf-8")
    page = page.replace("{{VIDEO_CTA}}", video_cta(cfg))
    for k, v in common.items():
        page = page.replace(k, v)
    page = re.sub(r"\{\{IMG:(\w+)\}\}", lambda m: _img(root, m.group(1)), page)
    if "{{" in page:
        raise ValueError("unfilled placeholder in index.template.html")
    index = dist / "index.html"
    index.write_text(page, encoding="utf-8", newline="\n")

    guide = _md_page(root, cfg, common, "USER_GUIDE.md", "guide", "Surya Desk user guide · Team BilotaAI")
    _md_page(root, cfg, common, "PM_SURYA_GHAR_SCHEME.md", "scheme",
             "PM Surya Ghar: Muft Bijli Yojana reference · Surya Desk")
    return index, guide


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--refresh-assets", action="store_true", help="re-encode crops from video/assets/shots")
    a = ap.parse_args()
    if a.refresh_assets:
        refresh_assets()
    for p in build():
        print(p, f"{p.stat().st_size / 1024:.0f} KB")
