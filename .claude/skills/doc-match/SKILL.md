---
name: doc-match
description: Messy matching with confidence and explicit no-match — names across documents, consumer vs meter number, module model to mock ALMM, serial sets. Use for T12.
---
- Names: use each document's English name line (OCR is English-only, D-006); Devanagari → Latin only for names typed in Hindi messages (small table + fallback); normalise (case, spaces, Singh/Kaur, initials, father's-name suffixes), score with rapidfuzz token_set + bge-m3 cosine; combine; ≥ `name_match_accept` match, ≥ `match_ask` ask, else no_match. Explain which tokens matched.
- Consumer no. vs meter no.: use the bill's own labels and positions; a value equal to the meter number in a consumer-number field → DOC-CONSUMER-NO hold.
- ALMM: bge-m3 retrieve top-20 rows from `almm_mock.csv`, rerank with `reranker`; then hard checks (wattage equal, cell type compatible). A wattage mismatch can never be a match.
- Serials: exact set compare; edit distance 1 → ask (likely OCR slip), not match.
- Output `schemas/match.schema.json` with candidates and explanation. A false accept is the worst error; prefer ask.
