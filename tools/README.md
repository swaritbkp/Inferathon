# tools/ (built in T1)
- `forge_case.py <case.yaml> [--variants]` → renders documents (SPECIMEN watermark, phone-photo noise), stamps geo overlay + EXIF on site photos, writes `whatsapp/_chat.txt`.
- `scan_pii.py` → fails if a 12-digit number not starting with 0/1, a full account number, an email or a +91 phone appears outside `tests/fixtures`.
