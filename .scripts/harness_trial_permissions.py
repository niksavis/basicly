from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

VALUE_FLAGS = frozenset({"--permission-mode", "--permission-prompts", "--permission-prompt-tool"})
LIST_FLAGS = frozenset({
    "--allowed-tools",
    "--allowedTools",
    "--disallowed-tools",
    "--disallowedTools",
})
SWITCH_FLAGS = frozenset({"--dangerously-skip-permissions", "--allow-dangerously-skip-permissions"})
SETTINGS_FLAG = "--settings"


def _tools(texts: list[str]) -> str:
    items, depth, current = [], 0, ""
    for character in ",".join(texts):
        depth += {"(": 1, ")": -1}.get(character, 0)
        if character == "," and depth == 0:
            items.append(current.strip())
            current = ""
        else:
            current += character
    return ",".join(sorted({item for item in [*items, current.strip()] if item}))


def _settings(text: str) -> str:
    try:
        loaded = json.loads(text)
    except json.JSONDecodeError:
        path = Path(text)
        if not path.is_file():
            return f"missing settings file {text}"
        return "file sha256 " + hashlib.sha256(path.read_bytes()).hexdigest()
    rules = loaded.get("permissions") if isinstance(loaded, dict) else None
    return "permissions " + json.dumps(rules, sort_keys=True)


def permission_flags(arguments: list[str]) -> list[tuple[str, str]]:
    found = []
    index = 0
    while index < len(arguments):
        name, equals, text = arguments[index].partition("=")
        index += 1
        if name not in VALUE_FLAGS | LIST_FLAGS | SWITCH_FLAGS | {SETTINGS_FLAG}:
            continue
        values = [text] if equals else []
        if not equals and name not in SWITCH_FLAGS:
            while index < len(arguments) and not arguments[index].startswith("-"):
                values.append(arguments[index])
                index += 1
                if name not in LIST_FLAGS:
                    break
        key = name.replace("Tools", "-tools").lower()
        if name in LIST_FLAGS:
            found.append((key, _tools(values)))
        elif name == SETTINGS_FLAG:
            found.append((key, _settings(values[0] if values else "")))
        else:
            found.append((key, values[0] if values else ""))
    return sorted(found)


def require_permission_parity(controls: dict[str, dict[str, Any]]) -> None:
    seen = {name: permission_flags(control["arguments"]) for name, control in controls.items()}
    if len({tuple(flags) for flags in seen.values()}) > 1:
        detail = "; ".join(f"{name}: {flags or 'none'}" for name, flags in seen.items())
        raise ValueError(f"arms must use the same permission flags ({detail})")
