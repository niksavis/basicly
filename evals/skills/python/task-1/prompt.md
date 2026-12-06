---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

In this Python 3.14 module, tidy this handler:

```python
try:
    value = int(text)
except ValueError, TypeError:
    return None
```
