---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

This setup step crashes halfway sometimes. How do I test that running it again is safe?

```python
def install(root):
    (root / "cache").mkdir()
    (root / "config.toml").write_text(render())
```
