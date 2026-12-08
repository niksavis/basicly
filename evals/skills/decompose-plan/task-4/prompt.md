---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Hypothetical case, do not search the repository for it: we add load_config_v2 in config/loader.py to replace load_config, which 14 internal modules call and no outside user imports. Plan the children, and keep load_config as a wrapper for safety.
