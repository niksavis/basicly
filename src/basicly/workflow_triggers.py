from __future__ import annotations

import glob
import re
from pathlib import Path

import yaml


def read(path: Path, event: str) -> dict | None:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError, yaml.YAMLError:
        return None
    triggers = loaded.get("on", loaded.get(True)) if isinstance(loaded, dict) else None
    if triggers == event or (isinstance(triggers, list) and event in triggers):
        return {}
    if not isinstance(triggers, dict) or event not in triggers:
        return None
    found = triggers[event]
    return found if isinstance(found, dict) else {}


def _globs(value: object) -> re.Pattern[str] | None:
    names = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    patterns = [glob.translate(str(n), recursive=True, include_hidden=True) for n in names]
    return re.compile("|".join(f"(?:{p})" for p in patterns)) if patterns else None


def applies(trigger: dict, base: str, changed: list[str]) -> bool:
    branches = _globs(trigger.get("branches"))
    names_tags = not trigger.keys().isdisjoint({"tags", "tags-ignore"})
    if branches is None and "branches-ignore" not in trigger and names_tags:
        return False
    if branches is not None and not branches.match(base):
        return False
    skipped = _globs(trigger.get("branches-ignore"))
    if skipped is not None and skipped.match(base):
        return False
    paths = _globs(trigger.get("paths"))
    if paths is not None and not any(paths.match(p) for p in changed):
        return False
    ignored = _globs(trigger.get("paths-ignore"))
    return ignored is None or not changed or not all(ignored.match(p) for p in changed)
