---
name: photo-check
description: >-
  Checks site photos like a DISCOM inspector (solar array count, edge cut,
  geo-tag overlay/EXIF, inverter label, net meter, blur, and crop provenance).
  Use for T9–T10 or site photo verification stages.
---
- Array photo: detect "solar panel" boxes (detector, box ≥ `detector_box_min`); count; any box within `module_edge_margin_px` of the frame edge → `edge_cut=true`; compare count with declared `module_count`. Low agreement → run `detector_alt`; still unsure → verdict `ask`, never pass.
- Geo-tag: OCR the overlay band (usually bottom third) for place, lat/long, time; read EXIF GPS/time with piexif; both missing → PH-GEO-OVERLAY fail; distance to site > `geo_max_distance_m` → ask.
- Inverter/meter: detect "inverter label" / "electricity meter", crop with 10% padding, upscale ×2, OCR the crop with `ocr`; if conf < `ocr_serial_min_conf` or pattern check fails, OCR with `ocr_fallback`; disagreement → `ask` + reply asking for a close-up.
- Blur: Laplacian variance (Pillow) < `blur_laplacian_min` → ask for a sharper photo.
- Always write boxes and crops to the artefact so the UI can show provenance.
