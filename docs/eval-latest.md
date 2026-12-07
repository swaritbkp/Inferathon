Mode: **replay** (synthetic_offline_fixture_D008) · cases: 16 · run at 2026-12-07T08:57:22+05:30

| Metric | Result | Target |
|---|---|---|
| Field accuracy (documents) | 238/238 (100%) | ≥ 90% |
| Field accuracy (voice) | 2/2 (100%) | ≥ 80% |
| Doc/photo type accuracy | 104/104 (100%) | ≥ 95% |
| Module count accuracy | 16/16 (100%) | ≥ 4/5 demo |
| Inverter serial read accuracy | 16/16 (100%) | ≥ 85% |
| Verdict accuracy (answer-key rules) | 50/50 (100%) | ≥ 95% |
| Every expected hold correct | 9/9 (100%) | 100% |
| Readiness | 16/16 (100%) | 5/5 demo |
| Reply language | 10/10 (100%) | 100% |
| Guard: clean replies sendable | 33/33 (100%) | 0 false blocks |
| Guard: bait caught | 1/1 (100%) | catches E10 |
| Match decisions: wrong "match" (false accepts) | 0 of 65 decisions | 0 |
| Demo readiness | 5/5 | 5/5 |
| Cost & speed (demo avg) | 175.2 SIE calls, $0.0295 (estimated), 0.363 s/case | report |

| Case | Readiness | Expected | SIE calls | Cost (USD) | Blocked replies |
|---|---|---|---|---|---|
| C1 | ready_for_inspection | ready_for_inspection | 174 | 0.0293 | - |
| C2 | ready_for_inspection | ready_for_inspection | 179 | 0.0295 | - |
| C3 | needs_fixes | needs_fixes | 172 | 0.0293 | - |
| C4 | on_hold | on_hold | 173 | 0.0290 | - |
| C5 | hold_money | hold_money | 178 | 0.0302 | - |
| E1 | on_hold | on_hold | 166 | 0.0265 | - |
| E2 | on_hold | on_hold | 167 | 0.0272 | - |
| E3 | on_hold | on_hold | 166 | 0.0265 | - |
| E4 | needs_fixes | needs_fixes | 166 | 0.0265 | - |
| E5 | on_hold | on_hold | 166 | 0.0265 | - |
| E6 | on_hold | on_hold | 166 | 0.0265 | - |
| E7 | needs_fixes | needs_fixes | 166 | 0.0265 | - |
| E8 | needs_fixes | needs_fixes | 172 | 0.0291 | - |
| E9 | needs_fixes | needs_fixes | 171 | 0.0295 | - |
| E10 | hold_money | hold_money | 172 | 0.0283 | E10-R-customer-hi-1 |
| E11 | needs_fixes | needs_fixes | 171 | 0.0295 | - |

| Ablation | Metric | Shipped | Alternative | Status |
|---|---|---|---|---|
| crop_ocr | inverter serial exact read | crop-then-OCR (shipped): 16/16 (100%) | whole-photo OCR: [LIVE SIE RUN PENDING] | pending_live (16 unrecorded calls) |
| dual_detector | module count accuracy | Grounding DINO only: 16/16 (100%) | DINO + OWLv2 agreement (disagree -> ask): 1/1 (100%), asked 0 | partial (15 unrecorded calls) |
| rerank | ALMM top-1 (module on list) | bge-m3 top-20 -> qwen3-reranker (shipped): 16/16 (100%) | bge-m3 embedding only: 15/16 (94%) | measured |
| asr_translate | Hindi voice-note module_count | Whisper -> MADLAD-400 (shipped, D-008): 2/2 (100%) | Whisper -> Hy-MT2: [LIVE SIE RUN PENDING] | pending_live (2 unrecorded calls) |
| frontier_polish | reply language correct / guard pass | SIE-only (qwen3.8-27b): 35/35 (100%) | optional frontier-LLM polish: not built (SIE-only kept) | not_run |
