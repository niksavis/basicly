---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Clean up the comments in loader.py. Line 40 has a type: ignore on a call that passes a str where the function takes a Path.
