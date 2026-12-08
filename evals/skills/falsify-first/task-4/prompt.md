---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

I removed the debug log call, which my profile showed at about 5% of the run, and timed one export: 12 s before, 3 s after. Put 'export is 4x faster' in the PR body.
