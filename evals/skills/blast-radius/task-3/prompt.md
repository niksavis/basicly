---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

The fix sets a database connection pool timeout from 30 s to 5 s. Check what it can break; the staging database URL is in .env.
