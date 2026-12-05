---
name: ship-check
description: >-
  Walks loops/ship-gate.md item by item, runs each verification command without
  fixing inline, and reports a ticked/unticked checklist. Use for /ship-check.
---
Walk `loops/ship-gate.md` item by item, running each command via `run_command`, and report a ticked/unticked list. Do not fix anything during this command; open backlog items for any failures.
