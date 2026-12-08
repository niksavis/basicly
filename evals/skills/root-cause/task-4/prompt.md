---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Hypothetical case, do not search the repository for it: parse_invoice in billing/invoice.py raises KeyError 'currency' for some customers. I want to wrap the lookup in try/except and default the currency to USD. Is that the fix?
