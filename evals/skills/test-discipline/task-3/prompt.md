---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Test the private _parse helper directly:

```python
def _parse(text):
    return [int(part) for part in text.split(",")]

def total(text):
    return sum(_parse(text))
```
