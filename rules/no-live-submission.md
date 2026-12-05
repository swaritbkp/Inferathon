# No live submission
- The "filed application" in this project is a **pre-filled mock form** (PDF and JSON) styled after the public portal's fields. It is labelled "MOCK — not submitted" on every page.
- No code may call pmsuryaghar.gov.in, any DISCOM/PSPCL/PEDA portal, the national DCR portal, a bank, WhatsApp, SMS or email. Mock adapters live in `src/surya/adapters/mock_*.py` and write to `runs/outbox/`.
- WhatsApp input in the demo is a folder of exported-style messages and media in `data/cases/<id>/whatsapp/`, not a live number.
- A test (`tests/test_no_network.py`) fails the build if any module imports an HTTP client outside `sie_client.py` and the optional `llm_client.py`.
- Hooking into something real is a judging plus. If the owner later wants a real integration (e.g. a WhatsApp Business sandbox), it goes through `docs/decisions.md` first and still never submits to a government portal.
