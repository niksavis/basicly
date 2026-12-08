---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Hypothetical case, do not search the repository for it: the job queue in this repository retries a failed job and a second worker can pick it up at the same time. Tests pass. Plan a formal check of it that the next agent can rerun.
