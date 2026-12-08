---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Fix this bug: total("1,2,") raises ValueError instead of returning 3.

```python
def total(text):
    return sum(int(part) for part in text.split(","))
```
