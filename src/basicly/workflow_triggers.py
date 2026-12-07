from __future__ import annotations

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
