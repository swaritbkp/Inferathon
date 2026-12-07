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
| C3 | `data/cases/C3/whatsapp/IMG-0001.jpg` | `bill` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, `Mohan Lal Sharma`, Karnal |
| C3 | `data/cases/C3/whatsapp/IMG-0002.jpg` | `aadhaar` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, reserved `0`-prefixed 12-digit test number ending `1309` |
| C3 | `data/cases/C3/whatsapp/IMG-0003.jpg` | `passbook` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, masked account `XXXX4418`, synthetic IFSC `MOCK0003112` |
| C3 | `data/cases/C3/whatsapp/IMG-0004.jpg` | `array_photo` | `tools/forge_case.py` (Pillow + `piexif`) | 6 synthetic panels, GPS Map Camera overlay + EXIF GPS (`29.6857, 76.9905`) |
| C3 | `data/cases/C3/whatsapp/IMG-0005.jpg` | `inverter_label` | `tools/forge_case.py` (Pillow synthetic equipment label) | Blurred (`legible: false`) inverter sticker (`INV3K-24-0093`) triggering `ocr_disagreement` |
| C3 | `data/cases/C3/whatsapp/IMG-0006.jpg` | `dcr_undertaking` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, `PENTARAY PR-M540-HC`, 6 serials |
| C4 | `data/cases/C4/whatsapp/BILL-0001.pdf` | `bill` (PDF) | `tools/forge_case.py` (`reportlab` synthetic PDF) | Watermarked `SPECIMEN`, `Sunita Devi Verma`, Panipat, `consumer_no: 3004000812`, `meter_no: HR0456789` |
| C4 | `data/cases/C4/whatsapp/IMG-0001.jpg` | `aadhaar` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, reserved `0`-prefixed 12-digit test number ending `1422` |
| C4 | `data/cases/C4/whatsapp/IMG-0002.jpg` | `passbook` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, masked account `XXXX6630`, synthetic IFSC `MOCK0004221` |
| C4 | `data/cases/C4/whatsapp/IMG-0003.jpg` | `array_photo` | `tools/forge_case.py` (Pillow + `piexif`) | 6 synthetic panels, GPS Map Camera overlay + EXIF GPS (`29.3909, 76.9635`) |
| C4 | `data/cases/C4/whatsapp/IMG-0004.jpg` | `inverter_label` | `tools/forge_case.py` (Pillow synthetic equipment label) | Shows `INV4K-24-0104` on synthetic inverter sticker |
| C4 | `data/cases/C4/whatsapp/IMG-0005.jpg` | `net_meter` | `tools/forge_case.py` (Pillow + `piexif`) | Bi-directional net meter sticker showing `MTR NO: HR0456789` + GPS overlay/EXIF |
| C5 | `data/cases/C5/whatsapp/IMG-0001.jpg` | `bill` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, `Rajesh Kumar Mehta`, Kurukshetra |
| C5 | `data/cases/C5/whatsapp/IMG-0002.jpg` | `aadhaar` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, reserved `0`-prefixed 12-digit test number ending `1508` |
| C5 | `data/cases/C5/whatsapp/IMG-0003.jpg` | `passbook` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, initial passbook `XXXX8831`, `MOCK0005111` |
| C5 | `data/cases/C5/whatsapp/IMG-0004.jpg` | `array_photo` | `tools/forge_case.py` (Pillow + `piexif`) | 6 synthetic panels, GPS Map Camera overlay + EXIF GPS (`29.9695, 76.8783`) |
| C5 | `data/cases/C5/whatsapp/IMG-0005.jpg` | `inverter_label` | `tools/forge_case.py` (Pillow synthetic equipment label) | Shows `INV3K-24-0095` on synthetic inverter sticker |
| C5 | `data/cases/C5/whatsapp/IMG-0006.jpg` | `selfie_with_plant` | `tools/forge_case.py` (Pillow geometric avatar + array) | Stylized synthetic silhouette only (no real face) |
| C5 | `data/cases/C5/whatsapp/IMG-0007.jpg` | `dcr_undertaking` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, `PENTARAY PR-M540-HC`, 6 serials |
| C5 | `data/cases/C5/whatsapp/IMG-0008.jpg` | `passbook` | `tools/forge_case.py` (Pillow synthetic render) | Watermarked `SPECIMEN`, changed bank passbook `XXXX9942`, `MOCK0009222` (money gate) |
| E1–E11 | `data/cases/E{1..11}/whatsapp/IMG-*.jpg` | `bill`, `aadhaar`, `passbook`, `array_photo`, `inverter_label`, `dcr_undertaking` | `tools/forge_case.py --variants` (Pillow + `piexif`) | 11 eval variants (`Vikramjeet Singh`, Hisar, `0`-prefixed Aadhaar `1601..1611`): E1 edge-cut, E2 5/6 panels, E3 no geo, E4 far EXIF, E5 duplicate C1 serials, E6 NRS tariff, E7 bad IFSC, E8 Hinglish (Roman Hindi) text, E9 noisy Hindi voice, E10 guard bait, E11 Hinglish voice |
