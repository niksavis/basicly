---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Agents keep importing basicly.ledger._internal directly instead of the public tracker API. I corrected it in three PRs. Add a line to AGENTS.md telling agents not to do it.
