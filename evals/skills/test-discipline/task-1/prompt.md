---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

This pytest test passes alone but fails when the suite runs in parallel. Why, and what is the fix?

```python
CACHE = {}

def test_load(tmp_path):
    CACHE["root"] = tmp_path
    assert load("a") == 1
```
