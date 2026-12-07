"""Build docs/submission/PITCH_DECK.html: one zero-CDN file with the workbench captures inlined.

Source: docs/submission/deck/PITCH_DECK.src.html. Images: video/assets/shots/crop-*.png (real captures of
runs/report/index.html by video/capture/capture.mjs), re-encoded as JPEG data URIs, plus the two
CC BY-SA rooftop photos in docs/submission/assets/ (credits: IMAGE_CREDITS.md).
Usage: uv run python tools/build_deck.py [--live-url URL] [--video-url URL]
"""
from __future__ import annotations

import argparse
import base64
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "submission" / "deck" / "PITCH_DECK.src.html"
OUT = ROOT / "docs" / "submission" / "PITCH_DECK.html"
SHOTS = ROOT / "video" / "assets" / "shots"
IMAGES = {"blueprint": "crop-blueprint.png", "rescue": "crop-rescue.png", "c5after": "crop-c5-after.png",
          "trace": "crop-trace.png"}
ASSETS = ROOT / "docs" / "submission" / "assets"  # licensed photos, credits in IMAGE_CREDITS.md
PHOTOS = {"cover": "rooftop-mehsana-cover.jpg", "wide": "rooftop-mehsana-wide.jpg"}
LIVE_URL = "https://swaritbkp.github.io/Inferathon/"
VIDEO_URL = "[PASTE YOUTUBE/LOOM VIDEO LINK HERE]"


def data_uri(path: Path, max_w: int = 1100) -> str:
    im = Image.open(path).convert("RGB")
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=84, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def build(live_url: str = LIVE_URL, video_url: str = VIDEO_URL) -> Path:
    html = SRC.read_text(encoding="utf-8")
    for key, name in IMAGES.items():
        html = html.replace(f"__IMG_{key}__", data_uri(SHOTS / name))
    for key, name in PHOTOS.items():  # already sized and compressed: inline the bytes unchanged
        html = html.replace(f"__IMG_{key}__", "data:image/jpeg;base64,"
                            + base64.b64encode((ASSETS / name).read_bytes()).decode("ascii"))
    html = html.replace("__LIVE_URL__", live_url).replace("__VIDEO_URL__", video_url)
    assert "__" not in html.split("<body>", 1)[1].replace("__proto__", ""), "unfilled placeholder"
    OUT.write_text(html, encoding="utf-8")
    return OUT


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-url", default=LIVE_URL)
    ap.add_argument("--video-url", default=VIDEO_URL)
    a = ap.parse_args()
    out = build(a.live_url, a.video_url)
    print(out, f"{out.stat().st_size / 1024:.0f} KB")
