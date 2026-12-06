---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Add a helper class to make this cleaner. It is the only call site:

```python
def save(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
```
