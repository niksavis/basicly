---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Hypothetical case, do not search the repository for it: this repository has a verify skill that model-checks the lock manager with TLA+, synced at commit abc123. Since then a refactor split acquire into two steps. The check still passes. Plan the upkeep pass.
