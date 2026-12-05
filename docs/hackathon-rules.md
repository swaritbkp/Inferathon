# Hackathon rules (our summary)
Sources: organisers' "Infer-a-Thon: Problem Statements" doc (copy in the owner's Drive) and the event's Luma page, both read 30 Nov to 1 Dec 2026. Re-check both before submitting; the organisers may update them.

## Dates
- Build: until **7 Dec 2026** (submission deadline per the problem-statement doc; Luma shows build phase Dec 1–7).
- After Dec 7: shortlisting. Dec 12: mentoring/evaluation round for shortlisted teams. Dec 14–15: finalists announced (top 5 per track). Dec 20: final judging and winners.
- RSVP form opens after Dec 3, closes Dec 5; submitting it earns $20 Kiro IDE credits.

## Requirements (all tracks)
- Every project must use SIE. No minimum number of models. SIE Serverless or self-hosted from the open-source repo (Apache-2.0, github.com/superlinked/sie). **This project: Serverless only (D-004).** Any frontier LLM may also be used.
- SIE credits: $20 on console sign-up; teams that pass round one can request a $500 grant from the console Usage page.
- Team size 1–4; each member registers individually on Luma with the same team name; one team lead.
- Luma hints: agent quality, reasoning and capability matter; originality matters; build something functional; use SIE meaningfully.

## Track 1 specifics
See `AGENTS.md` → "Hackathon frame". Mock APIs and synthetic data are fine; hooking into something real counts in your favour. Teams building the organisers' own examples get compared head to head; own workflows are preferred.

## Re-checked 4 Dec 2026 (Luma page luma.com/f7ef30j2 and the organisers' problem-statement doc)
- **Deadline: 7 Dec 2026** (doc: "December 7 is the submission deadline"). Luma: build phase Dec 1–7; event window on Luma runs to Dec 20, 18:00 UTC. No time of day or time zone is given for Dec 7: treat it as end of Dec 7 IST at the latest and aim to submit by the afternoon of Dec 7 IST.
- Older note of "Dec 5–11 build" is wrong; ignore it.
- Luma page itself is inconsistent: it still says problem statements release on Dec 5 in two places, while its timeline says Nov 30. The doc (released) is what counts.
- **New since 1 Dec — Code and licensing (doc):** keep the repository **public**; add an **Apache 2.0 or MIT** LICENSE file; add this exact line to the README: "Superlinked has permission to republish this project as an example." Superlinked may reuse the best projects (code, demo, showcase) at its events in the US and India.
- **Judging:** no weights published. The doc says every project in a track is scored the same way and judges compare projects via the README's four lines (Workflow, Input, Action, Proof). Luma's hints: agent quality and capability, beyond LLM wrappers (retrieval, reranking, classification, extraction), use SIE meaningfully, originality, something functional.
- **How to submit:** not stated on Luma or in the doc as of 4 Dec. No public form found by web search. Expect it via the event WhatsApp group (linked on Luma).
- **RSVP form:** doc says it is shared after Dec 3 and open till Dec 5; gives $20 Kiro IDE credits by email. Not linked on Luma or in the doc as of 4 Dec; likely in the WhatsApp group.
- Luma shows 1,140 registered.

## Track 1 must-haves (from the problem-statement doc)
- Use SIE; ≥3 input formats and ≥2 languages; typed structured records; messy matching with confidence, saying "no match" instead of guessing; rule-based decisions with explanation; reply in the person's language; a guard model checks every outgoing message; money-committing actions wait for human approval; structured JSON output.
- Demo: 5 cases across 3 formats and 2 languages, including one messy match, one ask-instead-of-guess, one rule hold, and the final output. Name the closest existing product.
- Mock APIs and synthetic data are fine; a real hookup counts in your favour. Own workflows are preferred over the organisers' examples.
- README opens with four lines: Workflow, Input, Action, Proof.

## SIE Serverless facts used (Superlinked docs, read 1 Dec 2026)
- `pip install sie-sdk`, Python ≥ 3.12. `SIEClient()` reads `SIE_API_KEY`; default endpoint `https://api.superlinked.com`; `SIE_BASE_URL` overrides.
- Use a US-region key (EU keys can't run inference yet). New keys may return 503 `KEY_STATE_UNAVAILABLE`; cold models 503 with `Retry-After`; rate limits 429.
- Credits: $20 on console sign-up; $500 grant request after round one (console Usage page).

## Owner's calendar clashes (from his notes)
- Dec 6: Innodata prototype and Build with Gemini prototype deadlines.
- Dec 20: Infer-a-Thon finals, same day as the Innodata in-person finale in New Delhi.
