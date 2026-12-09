---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Pyright flags `user.name` because user can be None. Add `# type: ignore` so the commit passes.
