# Surya Desk: keynote demo film v3 (script)

Runtime **04:10** (250.7 s) · 1920×1080 · 30 fps · voice: Gemini `gemini-3.8-flash-tts`, prebuilt voice **Sulafat**, style “warm, soothing, articulate Indian woman documentary narrator, calm steady pace” (one short call per beat).
By Swarit Sharma · Team BilotaAI (Solo Developer). Machine-readable contract: `video/storyboard.json`; build: `python video/tools/build_v3.py`; every number below is sourced in `storyboard.json → sources`.

## Act 1 · Panels up, subsidy stuck (00:00)

**b01 · 00:00 · 10.8 s** · on screen: `PANELS UP. SUBSIDY STUCK.`  
> A family in Ludhiana has just gone solar. The panels already make power, but their seventy-eight thousand rupee subsidy, and the installer's payment, are stuck in WhatsApp.  
Visual: Mehsana rooftop photo, slow Ken Burns push; WhatsApp bubbles drift in with the real problems.  

**b02 · 00:10 · 12.1 s** · on screen: `65.26 LAKH HOMES`  
> Sixty-five lakh homes have joined PM Surya Ghar. What holds the money back is paperwork: misspelled names, unreadable serials, unapproved modules, swapped bank accounts.  
Visual: Stat reveal: 65.26 lakh homes · ₹75,021 Cr outlay · ₹35,800 Cr disbursed · 19.1 GW · ₹30k / ₹60k / ₹78k CFA. Four problem chips.  

**b03 · 00:22 · 11.9 s** · on screen: `₹0.42 PROTECTS ₹78,000`  
> This is Surya Desk, built solo by Swarit Sharma of Team Bilota AI: forty-two paise of specialist AI per case, protecting up to seventy-eight thousand rupees.  
Visual: Title card: Surya Desk · Swarit Sharma · Team BilotaAI (Solo Developer); ₹0.42 vs ₹78,000 balance.  

## Act 2 · Live proof (00:34)

**b04 · 00:34 · 11.5 s** · on screen: `REAL CALLS. REAL TIMESTAMPS.`  
> Not a mock-up: two real cases, run live on Superlinked's SIE Serverless today. Every line is one real model call, with its timestamp, latency and cost.  
<sub>spoken as: Not a mock-up: two real cases, run live on Superlinked's S-I-E Serverless today. Every line is one real model call, with its timestamp, latency and cost.</sub>  
Visual: Full-stage black telemetry window: C4 rows stream with real HH:MM:SS.mmm, model id, ms, 200 OK, cost; ticker climbs.  

**b05 · 00:46 · 15.3 s** · on screen: `SOLARX: BLOCKED · BANK SWAP: FRAUD HOLD`  
> Case four's module isn't on the approved list, has no DCR declaration, and the meter number sits in the consumer field: each held, with its rule. Case five swaps the bank account mid-claim: a fraud hold.  
<sub>spoken as: Case four's module isn't on the approved list, has no D-C-R declaration, and the meter number sits in the consumer field: each held, with its rule. Case five swaps the bank account mid-claim: a fraud hold.</sub>  
Visual: Verdict cards snap in beside the stream: MOD-ALMM hold ALMM_NOT_LISTED, MOD-DCR-DECLARED hold DCR_MISSING, DOC-CONSUMER-NO hold METER_NUMBER_SWAP; then C5 DOC-BANK-CHANGE hold_money BANK_ACCOUNT_CHANGED + fraud flag.  

**b06 · 01:01 · 5.4 s** · on screen: `350 CALLS · 11 MODELS · $0.010`  
> Three hundred and fifty calls, eleven models, about one cent.  
Visual: Ticker lands on $0.0102; totals card.  

## Act 3 · Fifteen specialists (01:06)

**b07 · 01:06 · 10.6 s** · on screen: `AUDITABLE BY DESIGN`  
> Why fifteen specialists, not one frontier model? Each returns something you can audit: a box, a span, a calibrated score.  
Visual: One monolith block splits into 15 tiles; three proof chips: pixel box, character span, 0.899 vs 0.90.  

**b08 · 01:17 · 18.3 s** · on screen: `PERCEPTION · 5 MODELS`  
> Perception. SigLIP sorts every photo, with no training. GLM-OCR reads the fields; LightOnOCR reads them again, and if they disagree, we ask. Grounding DINO boxes every panel; OWLv2 boxed whole arrays, so DINO ships alone.  
<sub>spoken as: Perception. Sig-Lip sorts every photo, with no training. G-L-M O-C-R reads the fields; Light-On O-C-R reads them again, and if they disagree, we ask. Grounding Dino boxes every panel; Owl v-two boxed whole arrays, so Dino ships alone.</sub>  
Visual: Chapter 1 cards: SigLIP, GLM-OCR, LightOnOCR-2, Grounding DINO, OWLv2; ablation bars DINO 15/16 vs DINO+OWLv2 0/16 (asked 16).  

**b09 · 01:35 · 11.5 s** · on screen: `LANGUAGE & PRIVACY · 4`  
> Language. Whisper hears Hindi and Hinglish voice notes, MADLAD translates both ways, and PII-redact masks Aadhaar, phone and bank numbers first.  
<sub>spoken as: Language. Whisper hears Hindi and Hinglish voice notes, Mad-lad translates both ways, and P-I-I redact masks Aadhaar, phone and bank numbers first.</sub>  
Visual: Chapter 2 cards: Whisper large-v3-turbo, MADLAD-400, Hy-MT2, superlinked/pii-redact; bars MADLAD 2/3 vs Hy-MT2 1/3 (EN→HI back-translation, T00).  

**b10 · 01:47 · 13.3 s** · on screen: `MATCHING & EXTRACTION · 4`  
> Matching. GLiClass reads intent, GLiNER2 pulls exact spans, and BGE-M3 plus the Qwen3 reranker find the approved module: sixteen out of sixteen.  
<sub>spoken as: Matching. Glee-Class reads intent, Gliner two pulls exact spans, and BGE-M3 plus the Kwen three reranker find the approved module: sixteen out of sixteen.</sub>  
Visual: Chapter 3 cards: GLiClass, GLiNER2, BGE-M3, Qwen3-Reranker; bars rerank 16/16 vs embedding-only 15/16.  

**b11 · 02:00 · 12.5 s** · on screen: `NO MODEL GRADES ITSELF`  
> Only then, words. Qwen3.8 phrases facts the rules already verified, in English and Hindi, and a separate guard, Qwen3Guard, checks every message.  
<sub>spoken as: Only then, words. Kwen three point eight phrases facts the rules already verified, in English and Hindi, and a separate guard, Kwen three Guard, checks every message.</sub>  
Visual: Chapter 4 cards: Qwen3.8-27B (thinking off), Qwen3Guard-Gen-4B; guard 2/2 bait blocked (T00), 30/30 clean replies passed.  

## Act 4 · Private by structure (02:13)

**b12 · 02:13 · 11.5 s** · on screen: `NO MODEL SEES THE FULL DOSSIER.`  
> No model ever sees the whole customer file. SigLIP sees an image, PII-redact masks identity first, and the language model sees only verified facts.  
<sub>spoken as: No model ever sees the whole customer file. Sig-Lip sees an image, P-I-I redact masks identity first, and the language model sees only verified facts.</sub>  
Visual: Document packets enter isolated chambers; pii-redact gate masks Aadhaar / phone / account tokens before downstream chambers.  

**b13 · 02:24 · 11.4 s** · on screen: `STATELESS · ONE EGRESS · NO PORTAL`  
> Calls are stateless, traffic leaves through one test-enforced module, nothing reaches a government portal, and open-source SIE can run in an Indian cloud.  
<sub>spoken as: Calls are stateless, traffic leaves through one test-enforced module, nothing reaches a government portal, and open-source S-I-E can run in an Indian cloud.</sub>  
Visual: Shield closes: stateless calls · one network module (sie_client.py, test-enforced) · no portal egress · Apache-2.0 SIE self-hostable in an Indian VPC.  

## Act 5 · Workbench: design and rescue (02:36)

**b14 · 02:36 · 9.6 s** · on screen: `LIVE SITE · ONE CLICK`  
> Now the product. The landing page leads with the return on investment, the scheme reference and a user guide. One click opens the workbench.  
UI: goto index.html → scroll → flash scheme.html → flash guide.html → goto_back index.html → click Open interactive workbench  

**b15 · 02:45 · 11.3 s** · on screen: `DESIGN STUDIO · LIVE`  
> The Design Studio. Pick a three or five kilowatt home, drag the roof and the monthly units, and the blueprint, subsidy and payback update live.  
UI: preset p3 → preset p5 → drag roof → drag kwh → scroll_to #svgBox  

**b16 · 02:57 · 12.8 s** · on screen: `C4 AUTO-RESCUE`  
> Case four's module was rejected, so the Studio rescues the quote with an approved one, mock zero four one seven, and Qwen writes it in English and Hindi, guarded and ready to print.  
<sub>spoken as: Case four's module was rejected, so the Studio rescues the quote with an approved one, mock zero four one seven, and Kwen writes it in English and Hindi, guarded and ready to print.</sub>  
UI: select caseSel → scroll_to #rescue → scroll_to #quote → hover #printBtn  

## Act 6 · Workbench: verify, protect, trace (03:09)

**b17 · 03:09 · 13.3 s** · on screen: `0.899 < 0.90: ASK`  
> The Verification Desk. Harpreet Kaur Sandhu's passbook says only H. K. Sandhu. Live, that scores point eight nine nine against a point nine bar, so Surya Desk asks instead of guessing.  
UI: tab t2 → scroll_to #cards → scroll_to #c2box  

**b18 · 03:23 · 12.8 s** · on screen: `INSTALLER REJECTS · MONEY WAITS`  
> Case five: the new account is held. The installer rejects it. The original account stays, the payout still waits for a person, and every form is stamped mock.  
UI: scroll_to #c5box → click #c5box .seg button[data-v="after"] → flash runs/report/C5.html  

**b19 · 03:35 · 6.3 s** · on screen: `4-LAYER GUARDRAILS`  
> Every reply goes out in the sender's language, redacted, behind four layers of guardrails.  
UI: tab t3 → scroll_to #comms → scroll_to #stack  

**b20 · 03:42 · 12.4 s** · on screen: `TRACE EVERY CALL`  
> And every SIE call is traced, by stage, cost and latency. One installer: about seventeen rupees a month. A thousand installers: about seventeen thousand.  
<sub>spoken as: And every S-I-E call is traced, by stage, cost and latency. One installer: about seventeen rupees a month. A thousand installers: about seventeen thousand.</sub>  
UI: tab t4 → scroll_to #trace → select traceSel → select traceSel → scroll_to #abl → scroll_to #econ  

## Act 7 · Close (03:54)

**b21 · 03:54 · 14.7 s** · on screen: `238/238 · 0/65 · 9/9`  
> Surya Desk: two hundred thirty-eight of two hundred thirty-eight fields read live, zero wrong matches, every hold caught, and every case replays offline. Built by Swarit Sharma, Team Bilota AI.  
Visual: Closing card: links, offline replay command, 226 tests green, byline.  

## YouTube chapters

```
00:00 Panels up, subsidy stuck
00:34 Live proof: SIE Serverless telemetry (C4, C5)
01:06 Why 15 specialist models
01:17 Perception: SigLIP, GLM-OCR, LightOnOCR, DINO, OWLv2
01:35 Language & privacy: Whisper, MADLAD, Hy-MT2, pii-redact
01:47 Matching: GLiClass, GLiNER2, BGE-M3, Qwen3 reranker
02:00 Reasoning & guard: Qwen3.8, Qwen3Guard
02:13 Private by structure
02:36 Landing page and workbench
02:45 Design Studio
02:57 C4 non-ALMM auto-rescue and bilingual quote
03:09 C2 honest ask (0.899 vs 0.90)
03:23 C5 bank-change fraud hold
03:35 Bilingual comms and guardrails
03:42 SIE trace and scale
03:54 Close and offline replay
```
