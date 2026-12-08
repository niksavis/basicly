---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Hypothetical case, do not search the repository for it: our AGENTS.md says 'Run ruff before every commit' and 'Never write the API token to a log'. The pre-commit hook already runs ruff, and no check scans logs for the token. Audit this text only, change nothing.
