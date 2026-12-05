# SIE model map (Serverless only)

Sources: SIE model catalogue on superlinked.com (read 1 Dec 2026, "S" = price listed for Serverless), the superlinked/sie README task table, and the Serverless quickstart (which uses `BAAI/bge-m3`). **T0 task: confirm every id below with the console's "On Serverless" filter and one live call each; write the confirmed id into `config/models.yaml`.**

## Used (11 models, each with one job)
| Key | Model (catalogue name → likely id) | Serverless | Job | Why this and not an LLM |
|---|---|---|---|---|
| `image_classifier` | SigLIP (`siglip`) | S | Zero-shot photo/document type: bill, Aadhaar, passbook, cheque, roof, array, inverter label, net meter, selfie-with-plant, screenshot-of-screen | One cheap call per image; labels are plain text so new types need no training |
| `text_classifier` | GLiClass instruct large (`gliclass-instruct-large`) | S | Intent of text/voice: status update, document sent, question, complaint, payment talk | Fast, multilingual-ish, gives scores we can threshold |
| `ocr` | GLM-OCR (`glm-ocr`) | S | English text on bill, Aadhaar, passbook, nameplate crops, geo-tag overlays → text/markdown (names no Indian script) | Tutorial-proven OCR → GLiNER pattern |
| `ocr_fallback` | LightOnOCR (`lightonocr`, 1B or 3-4B) | S | Second read when GLM-OCR confidence low or serial fails checksum/pattern | Disagreement between two OCRs = ask a human, a nice explainable signal |
| `asr` | Whisper large-v3-turbo (`whisper-large-v3-turbo`) | S | Crew/customer voice notes in Hindi; language ID to spot Punjabi | On SIE Serverless, $0.00276/audio min (SIE model page, 3 Dec). Card's language list names `hi` (and `pa`); quality checked in T00 |
| `translator` | MADLAD-400 3B (`madlad400-3b-mt`) | S | hi → en working copy; en → hi replies; back-translation check | SIE's translation page serves Hy-MT2 1.8B and MADLAD-400 3B. Both cards name Hindi (Hy-MT2's table has no Punjabi). T00 picks one |
| `pii` | `superlinked/pii-redact` (alt: `gliner_multi_pii-v1`) | S | Mask Aadhaar, phone, account no., names before any non-SIE model | Keeps the frontier LLM optional and blind |
| `extractor` | GLiNER2 large (`gliner2`) | S | Schema extraction: consumer no., sanctioned load, category, names, IFSC, account last4, module make/model/W, serials, inverter serial, meter no. | Structured output with spans → provenance |
| `detector` | Grounding DINO (`grounding-dino`) | S | Boxes for "solar panel", "inverter label", "electricity meter"; module count | Open-vocabulary, no training |
| `embedder` + `reranker` | BGE-M3 (`BAAI/bge-m3`) + Qwen3 reranker (`qwen3-reranker`) | bge-m3 S (in quickstart); reranker **verify** | Module model string → mock ALMM list; name variants | Docs' own two-stage pattern; if reranker not serverless, use bge-m3 + string rules |
| `guard` | Qwen3Guard-Gen-4B (`qwen3guard-gen-4b`) | S | Every outgoing message | Required by Track 1 |
| `llm` | Qwen3.8-27B-FP8 (`qwen3.8-27b`) or Qwen3.5 4B for speed | S | Draft replies from a structured ask list; summarise case for the installer | Only place free text is generated |

Optional 12th: `decider` = GLiNER2.5-Decide (`gliner2.5-multi-decide`) for typed yes/no from crew text ("are all panels installed?"). Add only if a demo case needs it.
Optional: `detector_alt` = OWLv2 to cross-check module count when Grounding DINO is unsure (two detectors agreeing → higher confidence).

## Cut (and why — say this in the video)
- **SAM 3**: segmentation adds nothing over boxes for counting and cropping; costs time.
- **Docling**: our documents are phone photos, not born-digital PDFs; GLM-OCR handles them.
- **NuNER Zero / gliner-relex**: GLiNER2 covers extraction; relations not needed.
- **Granite Guardian / gliguard**: one guard is enough; keep as fallback if Qwen3Guard misfires on Hindi.
- **Qwen3-Embedding-4B**: bge-m3 is smaller and enough for a few hundred catalogue rows.
- **Parakeet** (`nvidia/parakeet-tdt-0.6b-v3`, the cookbook's speech model): 25 European languages only (model card, read 4 Dec); no Hindi or Punjabi.
- **Hy-MT2**: not cut; it is `translator_alt`, tested head to head with MADLAD in T00.

## Ablations to report (measured number for judges)
1. Crop-then-OCR vs whole-photo OCR → serial read accuracy.
2. One detector vs DINO+OWLv2 agreement → module count accuracy.
3. Embedding-only vs embed+rerank → ALMM match top-1.
4. Hindi voice-note field extraction accuracy: Whisper→Hy-MT2 vs Whisper→MADLAD.
5. SIE-only replies vs optional frontier polish → language correctness, guard pass rate (keep SIE-only if equal).

## Fallbacks if a model under-performs (decide in D-T00, before any language-dependent build)
| Problem | Fallback |
|---|---|
| Punjabi voice note or text arrives | Out of scope (D-006): tag `pa`, extract nothing, reply in Hindi + English asking for the detail as text or a photo |
| Whisper Hindi poor (T00) | Stop and tell the owner before building |
| Detector miscounts panels | Count from crew voice note + DCR serial list; photo check only for "all visible" via boxes touching edges |
| Serial OCR fails | LightOnOCR second read; else ask crew for close-up (demo case) |
| Reranker not serverless | bge-m3 cosine + exact token rules on wattage/model code |
| Guard flags normal Hindi | Guard on English back-translation as well; block only if both flag |
