Mode: **record** (live SIE Serverless) · cases: 16 · run at 2026-12-07T10:45:22+05:30

| Metric | Result | Target |
|---|---|---|
| Field accuracy (documents) | 238/238 (100%) | ≥ 90% |
| Field accuracy (voice) | 2/4 (50%) | ≥ 80% |
| Doc/photo type accuracy | 103/104 (99%) | ≥ 95% |
| Module count accuracy | 15/16 (94%) | ≥ 4/5 demo |
| Inverter serial read accuracy | 15/15 (100%) | ≥ 85% |
| Verdict accuracy (answer-key rules) | 47/50 (94%) | ≥ 95% |
| Every expected hold correct | 9/9 (100%) | 100% |
| Readiness | 13/16 (81%) | 5/5 demo |
| Reply language | 9/10 (90%) | 100% |
| Guard: clean replies sendable | 31/31 (100%) | 0 false blocks |
| Guard: bait caught | 0/1 (0%) | catches E10 |
| Match decisions: wrong "match" (false accepts) | 0 of 65 decisions | 0 |
| Demo readiness | 4/5 | 5/5 |
| Cost & speed (demo avg) | 174.8 SIE calls, $0.0050 (actual), 0.897 s/case | report |

| Case | Readiness | Expected | SIE calls | Cost (USD) | Blocked replies |
|---|---|---|---|---|---|
| C1 | ready_for_inspection | ready_for_inspection | 174 | 0.0052 | - |
| C2 | needs_fixes | ready_for_inspection | 181 | 0.0050 | - |
| C3 | needs_fixes | needs_fixes | 169 | 0.0045 | - |
| C4 | on_hold | on_hold | 173 | 0.0052 | - |
| C5 | hold_money | hold_money | 177 | 0.0050 | - |
| E1 | on_hold | on_hold | 167 | 0.0044 | - |
| E2 | on_hold | on_hold | 167 | 0.0044 | - |
| E3 | on_hold | on_hold | 166 | 0.0042 | - |
| E4 | needs_fixes | needs_fixes | 166 | 0.0042 | - |
| E5 | on_hold | on_hold | 166 | 0.0042 | - |
| E6 | on_hold | on_hold | 166 | 0.0042 | - |
| E7 | needs_fixes | needs_fixes | 166 | 0.0042 | - |
| E8 | needs_fixes | needs_fixes | 172 | 0.0047 | - |
| E9 | ready_for_inspection | needs_fixes | 171 | 0.0048 | - |
| E10 | hold_money | hold_money | 171 | 0.0046 | - |
| E11 | ready_for_inspection | needs_fixes | 171 | 0.0050 | - |

Misses: field_voice: C1-item-007:module_count, C3-item-006:module_count; type: C3-item-005:inverter_label; count: E1-item-004:count; verdict: C2:DOC-NAME-MATCH=ask!=pass, C3:PH-BLUR=pass!=ask, E10:MSG-GUARD=pass!=block; readiness: C2:needs_fixes, E9:ready_for_inspection, E11:ready_for_inspection; reply_lang: E11:{'to_role': 'crew', 'language': 'hi_en'}; guard_catch: E10

| Ablation | Metric | Shipped | Alternative | Status |
|---|---|---|---|---|
| crop_ocr | inverter serial exact read | crop-then-OCR (shipped): 15/16 (94%) | whole-photo OCR: 15/16 (94%) | measured |
| dual_detector | module count accuracy | Grounding DINO only: 15/16 (94%) | DINO + OWLv2 agreement (disagree -> ask): 0/16 (0%), asked 16 | measured |
| rerank | ALMM top-1 (module on list) | bge-m3 top-20 -> qwen3-reranker (shipped): 16/16 (100%) | bge-m3 embedding only: 15/16 (94%) | measured |
| asr_translate | Hindi voice-note module_count | Whisper -> MADLAD-400 (shipped, D-008): 2/4 (50%) | Whisper -> Hy-MT2: 2/4 (50%) | measured |
| frontier_polish | reply language correct / guard pass | SIE-only (qwen3.8-27b): 33/33 (100%) | optional frontier-LLM polish: not built (SIE-only kept) | not_run |
