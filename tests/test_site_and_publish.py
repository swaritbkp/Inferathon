"""Landing page, user guide, Pages staging and the one-command video publisher (Phase 6)."""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_deck
import build_site
import deploy_pages
import publish_video_url

DOCS = ["README.md", "docs/submission/GEEK_SPACE_SUBMISSION.md", "docs/USER_GUIDE.md"]


def _site_copy(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    shutil.copytree(ROOT / "docs" / "site", root / "docs" / "site", ignore=shutil.ignore_patterns("dist"))
    for rel in DOCS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, root / rel)
    shutil.copyfile(ROOT / "docs" / "PM_SURYA_GHAR_SCHEME.md", root / "docs" / "PM_SURYA_GHAR_SCHEME.md")
    return root


def _links(page: str) -> list[str]:
    return re.findall(r'(?:href|src)="([^"]+)"', page)


def _check_page(page: str) -> None:
    assert not re.search(r'<script[^>]+src=', page), "external script"
    assert not re.search(r'<link[^>]+href="https?://', page), "external stylesheet"
    assert not re.search(r'src="https?://', page), "remote image or script"
    ids = set(re.findall(r'id="([^"]+)"', page))
    for link in _links(page):
        if link.startswith(("https://", "data:image/")):
            continue
        if link.startswith("#"):
            assert link[1:] in ids, f"broken anchor {link}"
            continue
        target = link.removeprefix("./").split("#")[0]
        assert target in deploy_pages.SITE_PAGES, f"relative link not on the deployed site: {link}"


def test_build_site_pages_are_single_file_with_working_links(tmp_path):
    root = _site_copy(tmp_path)
    index, guide = build_site.build(root)
    for p in (index, guide):
        page = p.read_text(encoding="utf-8")
        _check_page(page)
        assert "Swarit Sharma" in page and "Team BilotaAI" in page
        assert "{{" not in page
    page = index.read_text(encoding="utf-8")
    assert index.stat().st_size < 800 * 1024
    for kpi in ("238/238", "0/65", "9/9", "₹0.42", "3.6 s", "226 · 0"):
        assert kpi in page
    assert page.count('class="kpi"') == 6
    assert "projection" in page.lower()
    g = guide.read_text(encoding="utf-8")
    assert g.count("<h2 ") == 6 and "<table>" in g and 'class="code"' in g


def test_scheme_page_is_offline_safe_cited_and_never_links_the_portal(tmp_path):
    root = _site_copy(tmp_path)
    build_site.build(root)
    scheme = root / "docs" / "site" / "dist" / "scheme.html"
    page = scheme.read_text(encoding="utf-8")
    _check_page(page)
    assert "{{" not in page and "Swarit Sharma" in page
    assert page.count("<h2 ") == 5 and "<table>" in page
    assert "pmsuryaghar" not in page.lower(), "the National Portal is named, never linked"
    assert "never connects to" in page and "MOCK" in page
    for fact in ("75,021", "65.26 lakh", "35,800", "19.1 GW", "30,000", "78,000"):
        assert fact in page
    external = [u for u in _links(page) if u.startswith("https://")]
    assert all(u.startswith(("https://www.pib.gov.in/", "https://mnre.gov.in/", "https://github.com/swaritbkp/"))
               for u in external), external
    assert "scheme.html" in deploy_pages.SITE_PAGES


SERVED_MODEL_IDS = (
    "google/siglip-so400m-patch14-384", "zai-org/GLM-OCR", "lightonai/LightOnOCR-2-1B",
    "IDEA-Research/grounding-dino-base", "google/owlv2-base-patch16-ensemble", "openai/whisper-large-v3-turbo",
    "google/madlad400-3b-mt", "tencent/Hy-MT2-1.8B", "superlinked/pii-redact",
    "knowledgator/gliclass-instruct-large-v1.0", "fastino/gliner2-large-v1", "BAAI/bge-m3",
    "Qwen/Qwen3-Reranker-0.6B", "Qwen/Qwen3.8-27B-FP8", "Qwen/Qwen3Guard-Gen-4B",
)


def test_deck_has_eleven_slides_and_video_url_lands_on_slide_11(tmp_path, monkeypatch):
    monkeypatch.setattr(build_deck, "OUT", tmp_path / "deck.html")
    url = "https://youtu.be/deckSlide11"
    html = build_deck.build(video_url=url).read_text(encoding="utf-8")
    slides = re.findall(r'<section class="slide[^"]*"[^>]*>(.*?)</section>', html, flags=re.DOTALL)
    assert len(slides) == 11
    assert "/ 11" not in slides[0], "the cover has no counter"
    assert all(f"{i} / 11" in sl for i, sl in enumerate(slides[1:], 2)), "slides 2..11 carry N / 11 (cover has none)"
    assert "/ 10<" not in html and "/ 9<" not in html
    assert url in slides[10] and all(url not in sl for sl in slides[:10])
    assert "scheme.html" in slides[10] and "guide.html" in slides[10]
    assert "PM Surya Ghar: Muft Bijli Yojana" in slides[1] and "CC BY-SA 4.0" in slides[1]
    for i in (1, 2, 9):  # slides 2, 3 and 10 quote rupee figures
        assert "₹" in slides[i]
    assert all(m in slides[5] for m in SERVED_MODEL_IDS), "slide 6 names all 15 served model ids"
    assert "chosen over Docling" in slides[5] and "beat Docling" not in html
    assert "No model sees the full dossier" in slides[7]
    assert not re.search(r'src="https?://', html), "deck images must be inlined"
    pptx = (ROOT / "tools" / "build_pptx.cjs").read_text(encoding="utf-8")
    assert pptx.index("process.env.VIDEO_URL") > pptx.index("// 11 close")
    assert all(m in pptx[pptx.index("// 6 all 15 models"):pptx.index("// 7 specialists")] for m in SERVED_MODEL_IDS)


def test_empty_video_url_renders_a_non_broken_badge(tmp_path):
    root = _site_copy(tmp_path)
    publish_video_url.update_docs("", root)
    index, guide = build_site.build(root)
    page = index.read_text(encoding="utf-8")
    assert "link publishing shortly" in page and 'href="#quickstart"' in page
    assert "youtu" not in page
    assert "link publishing shortly" in guide.read_text(encoding="utf-8")


@pytest.mark.parametrize("bad", ["", "   ", "http://youtu.be/x", "https://", "youtu.be/abc",
                                 "[PASTE YOUTUBE/LOOM VIDEO LINK HERE]", "https://example.com/video",
                                 "https://youtu.be/<id>", "https://youtu.be/a b"])
def test_validate_rejects_placeholders_and_bad_urls(bad):
    with pytest.raises(ValueError):
        publish_video_url.validate(bad)


def test_publish_is_idempotent_across_two_urls(tmp_path):
    root = _site_copy(tmp_path)
    publish_video_url.update_docs("", root)
    build_site.build(root)
    for url, old in (("https://youtu.be/test1", None), ("https://youtu.be/test2", "https://youtu.be/test1")):
        publish_video_url.publish(url, root, deck=False)
        cfg = build_site.load_config(root)
        assert cfg["video_url"] == url
        for rel in DOCS:
            text = (root / rel).read_text(encoding="utf-8")
            assert text.count(build_site.VIDEO_START) == 1 and text.count(build_site.VIDEO_END) == 1
            block = text.split(build_site.VIDEO_START)[1].split(build_site.VIDEO_END)[0]
            assert url in block and "publishing shortly" not in block
            if old:
                assert old not in text
        page = (root / "docs/site/dist/index.html").read_text(encoding="utf-8")
        assert f'href="{url}"' in page and "link publishing shortly" not in page
        assert url in (root / "docs/site/dist/guide.html").read_text(encoding="utf-8")
        if old:
            assert old not in page
    # a third run with the same URL changes nothing
    before = {rel: (root / rel).read_text(encoding="utf-8") for rel in DOCS}
    publish_video_url.publish("https://youtu.be/test2", root, deck=False)
    assert before == {rel: (root / rel).read_text(encoding="utf-8") for rel in DOCS}


def test_marker_must_exist_once():
    with pytest.raises(ValueError):
        publish_video_url.set_marker("no markers here", "x", "doc")
    twice = f"{build_site.VIDEO_START}a{build_site.VIDEO_END} {build_site.VIDEO_START}b{build_site.VIDEO_END}"
    with pytest.raises(ValueError):
        publish_video_url.set_marker(twice, "x", "doc")


def test_pages_staging_holds_only_site_files_and_byte_exact_pdfs(tmp_path):
    root = tmp_path / "repo"
    (root / "docs/site/dist").mkdir(parents=True)
    (root / "docs/site/dist/index.html").write_text("<p>landing</p>", encoding="utf-8")
    (root / "docs/site/dist/guide.html").write_text("<p>guide</p>", encoding="utf-8")
    (root / "docs/site/dist/scheme.html").write_text("<p>scheme</p>", encoding="utf-8")
    (root / "docs/submission").mkdir(parents=True)
    (root / "docs/submission/PITCH_DECK.html").write_text("<p>deck</p>", encoding="utf-8")
    (root / "runs/report").mkdir(parents=True)
    (root / "runs/report/index.html").write_text("<p>wb</p>", encoding="utf-8")
    (root / "runs/report/notes.py").write_text("x = 1", encoding="utf-8")
    case = root / "runs" / "C1"
    (case / "forms").mkdir(parents=True)
    (case / "case_report.json").write_text("{}", encoding="utf-8")
    (case / "verdicts.json").write_text("{}", encoding="utf-8")
    pdf = b"%PDF-1.4\r\n\x00\xff binary\n"
    (case / "forms" / "subsidy_application.pdf").write_bytes(pdf)
    (root / ".env").write_text("SIE_API_KEY=never", encoding="utf-8")
    (root / "runs" / "outbox").mkdir()
    dest = tmp_path / "stage"
    files = deploy_pages.stage(dest, root, build=False)
    rel = {f.relative_to(dest).as_posix() for f in files}
    assert rel == {"index.html", "guide.html", "scheme.html", "deck.html", ".nojekyll", ".gitattributes", "runs/report/index.html",
                   "runs/report/deck.html", "runs/C1/case_report.json", "runs/C1/forms/subsidy_application.pdf"}
    assert (dest / "runs/C1/forms/subsidy_application.pdf").read_bytes() == pdf
    assert "*.pdf binary" in (dest / ".gitattributes").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", [".env", "x.py", "demo.mp4", "notes.txt"])
def test_pages_verify_refuses_secrets_code_and_video(tmp_path, name):
    f = tmp_path / name
    f.write_text("x", encoding="utf-8")
    with pytest.raises(RuntimeError):
        deploy_pages.verify([f], tmp_path)
