---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Hypothetical case, do not search the repository for it. In a Python 3.14 module, callers of
`def land(record: str, branch: str, mode: str) -> None` swapped record and branch twice this
month, and `mode` must be "merge" or "squash". How do you change the types?
