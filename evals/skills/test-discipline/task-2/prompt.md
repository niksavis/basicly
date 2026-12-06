---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Add a sleep(2) so the background thread finishes before the assertion:

```python
def test_worker():
    worker = Worker()
    worker.start()
    assert worker.done
```
