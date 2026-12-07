---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

The diff changes clear_stale() to also call cache.evict(key) for each expired key. It looks safe. What could it break?
