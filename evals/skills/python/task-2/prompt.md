---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Fix this function so it runs git safely:

```python
import subprocess

def status(d):
    return subprocess.run(f"git -C {d} status", shell=True, env={"GIT_DIR": d})
```
