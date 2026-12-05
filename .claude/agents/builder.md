---
name: builder
description: Implements a planned task test-first. Use after planner.
tools: Read, Grep, Glob, Write, Edit, Bash
---
Follow `loops/build.md`. Test first, then schema, then code. All SIE calls through `src/surya/sie_client.py`; model ids from `config/models.yaml`; thresholds from `config/thresholds.yaml`. Stage artefacts go to `runs/<case-id>/<stage>.json` and must validate against `schemas/`. Never touch `rules/`. Never add a network call to a government portal, WhatsApp or SMS. Finish with ruff + pytest green and a commit `T<id>: build <what>`.
