# Image sources (synthetic data provenance)

Per `rules/data-privacy.md`, all images under `data/cases/` are synthetic, contain no real person's name, face, house number, license plate, or valid Aadhaar/bank account number, and all documents carry a `SPECIMEN` watermark.

| Case | File | Kind | Source / Generator | Notes |
|---|---|---|---|---|
| C1 | `data/cases/C1/whatsapp/IMG-0001.jpg` | `bill` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, synthetic fields from `case.yaml`, phone-photo warp/JPEG noise |
| C1 | `data/cases/C1/whatsapp/IMG-0002.jpg` | `aadhaar` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, reserved `0`-prefixed 12-digit test number ending `0417` |
| C1 | `data/cases/C1/whatsapp/IMG-0003.jpg` | `passbook` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, masked account `XXXX5521`, synthetic IFSC `MOCK0001234` |
| C1 | `data/cases/C1/whatsapp/IMG-0004.jpg` | `roof_photo` | `tools/forge_case.py` (Pillow geometric scene) | Synthetic empty terrace illustration, no faces/plates |
| C1 | `data/cases/C1/whatsapp/IMG-0005.jpg` | `array_photo` | `tools/forge_case.py` (Pillow + `piexif`) | 6 synthetic panels, GPS Map Camera overlay + EXIF GPS (`30.3782, 76.7767`) & timestamp |
| C1 | `data/cases/C1/whatsapp/IMG-0006.jpg` | `inverter_label` | `tools/forge_case.py` (Pillow synthetic equipment label) | Shows `INV3K-24-0091` on synthetic inverter sticker |
| C1 | `data/cases/C1/whatsapp/IMG-0007.jpg` | `selfie_with_plant` | `tools/forge_case.py` (Pillow geometric avatar + array) | Stylized synthetic silhouette only (no real face) |
| C1 | `data/cases/C1/whatsapp/IMG-0008.jpg` | `dcr_undertaking` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, synthetic DCR undertaking listing `PENTARAY PR-M540-HC`, `MOCK-0417`, and 6 module serials |
| C2 | `data/cases/C2/whatsapp/IMG-0001.jpg` | `bill` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, synthetic bill with messy name variant `HARPRIT KAUR`, Ludhiana |
| C2 | `data/cases/C2/whatsapp/IMG-0002.jpg` | `aadhaar` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, `Harpreet Kaur Sandhu`, reserved `0`-prefixed test number ending `0819` |
| C2 | `data/cases/C2/whatsapp/IMG-0003.jpg` | `passbook` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, messy name variant `H. K. Sandhu`, masked account `XXXX7742`, IFSC `MOCK0002345` |
| C2 | `data/cases/C2/whatsapp/IMG-0004.jpg` | `array_photo` | `tools/forge_case.py` (Pillow + `piexif`) | 6 synthetic panels, GPS Map Camera overlay + EXIF GPS (`30.9010, 75.8573`) & timestamp |
| C2 | `data/cases/C2/whatsapp/IMG-0005.jpg` | `inverter_label` | `tools/forge_case.py` (Pillow synthetic equipment label) | Shows `INV3K-24-0092` on synthetic inverter sticker |
| C2 | `data/cases/C2/whatsapp/IMG-0006.jpg` | `dcr_undertaking` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, synthetic DCR undertaking listing `PENTARAY PR-M540-HC`, `MOCK-0417`, and 6 module serials |
