from __future__ import annotations

import copy
import json
import re
import shlex
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

EVENTS = ("UserPromptSubmit", "PostToolUse")
TIMEOUT_S = 10
HOOKS = "hooks"
STATUS_LINE = "statusLine"
RECORD = " record --host claude"
OPEN, CLOSE = "| (\n", "\n)"
GUARDED = (
    "import os,runpy,sys;p=sys.argv[1];sys.argv=sys.argv[1:];"
    "os.path.isfile(p) and runpy.run_path(p,run_name='__main__')"
)

Value = dict[str, Any]


@dataclass(frozen=True)
class Place:
    host: str
    folder: Path
    settings: Path
    skills: Path
    data: Path

    @property
    def kit(self) -> Path:
        return self.data / "kit"

    @property
    def cli(self) -> str:
        return (self.kit / "cli.py").as_posix()

    @property
    def note(self) -> Path:
        return self.data / f"{self.host}.json"


def _named(environ: Mapping[str, str], name: str, other: Path) -> Path:
    given = environ.get(name, "").strip()
    return Path(given) if given and Path(given).is_absolute() else other


def place(
    host: str, environ: Mapping[str, str], platform: str = sys.platform, home: Path | None = None
) -> Place:
    root = home if home is not None else Path.home()
    if platform == "win32":
        data = _named(environ, "LOCALAPPDATA", root / "AppData" / "Local")
    else:
        data = _named(environ, "XDG_DATA_HOME", root / ".local" / "share")
    data = data / "basicly" / "pace"
    if host == "codex":
        folder = _named(environ, "CODEX_HOME", root / ".codex")
        return Place(host, folder, folder / "hooks.json", root / ".agents" / "skills", data)
    folder = _named(environ, "CLAUDE_CONFIG_DIR", root / ".claude")
    return Place(host, folder, folder / "settings.json", folder / "skills", data)


def interpreter() -> str:
    if sys.prefix == sys.base_prefix:
        return Path(sys.executable).as_posix()
    base = Path(sys.base_prefix)
    shared = base.with_name(re.sub(r"^(cpython-\d+\.\d+)\.\d+", r"\1", base.name))
    name = f"python{sys.version_info[0]}.{sys.version_info[1]}"
    for root in (shared, base):
        for found in (root / "bin" / name, root / "python.exe"):
            if found.is_file():
                return found.as_posix()
    return Path(sys.executable).as_posix()


def handler(where: Place, python: str, platform: str = sys.platform) -> Value:
    run = {"type": "command", "timeout": TIMEOUT_S}
    if platform != "win32":
        cli = shlex.quote(where.cli)
        command = f"[ ! -f {cli} ] || {shlex.quote(python)} {cli} hook --host {where.host}"
        return {**run, "command": command}
    if where.host == "claude":
        return {
            **run,
            "command": python,
            "args": ["-c", GUARDED, where.cli, "hook", "--host", "claude"],
        }
    parts = [f'"{x}"' if " " in x else x for x in (python, where.cli)]
    return {**run, "command": f"{' '.join(parts)} hook --host {where.host}"}


def wrap(original: str | None, where: Place, python: str) -> str:
    save = f"{shlex.quote(python)} {shlex.quote(where.cli)}{RECORD}"
    if original is None:
        return f"{save} --line"
    given = "printf '%s' \"$input\""
    return f"input=$(cat); {given} | {save} >/dev/null 2>&1; {given} {OPEN}{original}{CLOSE}"


def unwrap(command: object, where: Place) -> tuple[bool, str | None]:
    if not isinstance(command, str) or where.cli not in command or RECORD not in command:
        return False, None
    if command.endswith(f"{RECORD} --line") and OPEN not in command:
        return True, None
    if OPEN in command and command.endswith(CLOSE):
        return True, command.split(OPEN, 1)[1][: -len(CLOSE)]
    return False, None


def _groups(value: Value, event: str) -> list[Any]:
    section = value.get(HOOKS, {})
    if not isinstance(section, dict):
        raise ValueError(f"'{HOOKS}' is not an object")
    groups = section.get(event, [])
    if not isinstance(groups, list):
        raise ValueError(f"'{HOOKS}.{event}' is not a list")
    return groups


def _ours(found: object, where: Place) -> bool:
    return isinstance(found, dict) and where.cli in json.dumps(found, ensure_ascii=False)


def _without(groups: list[Any], where: Place) -> list[Any]:
    kept = []
    for group in groups:
        inner = group.get(HOOKS) if isinstance(group, dict) else None
        if not isinstance(inner, list) or not any(_ours(h, where) for h in inner):
            kept.append(group)
            continue
        left = [h for h in inner if not _ours(h, where)]
        if left:
            kept.append({**group, HOOKS: left})
    return kept


def _line(value: Value) -> Value | None:
    found = value.get(STATUS_LINE)
    if found is None:
        return None
    if not isinstance(found, dict) or not isinstance(found.get("command"), str):
        raise ValueError(f"'{STATUS_LINE}' has no command")
    return found


def add(value: Value, where: Place, python: str, *, line: bool) -> tuple[Value, list[str]]:
    fresh, shown = copy.deepcopy(value), []
    if where.host == "claude" and line:
        found = _line(fresh)
        before = found["command"] if found else None
        ours, original = unwrap(before, where)
        command = wrap(original if ours else before, where, python)
        if command != before:
            fresh[STATUS_LINE] = {**(found or {"type": "command"}), "command": command}
            shown.append(f"{STATUS_LINE}.command")
            shown.append(f"  from: {before if before is not None else '(no status line)'}")
            shown.append(f"  to:   {command}")
    group = {HOOKS: [handler(where, python)]}
    for event in EVENTS:
        groups = _groups(fresh, event)
        if group not in groups:
            fresh.setdefault(HOOKS, {})[event] = [*_without(groups, where), group]
            shown.append(f"{HOOKS}.{event}")
            shown.append(f"  add:  {json.dumps(group, ensure_ascii=False)}")
    return fresh, shown


def empties(value: Value) -> list[str]:
    section = value.get(HOOKS)
    if not isinstance(section, dict):
        return []
    return [HOOKS, *(event for event in EVENTS if section.get(event) == [])]


def strip(value: Value, where: Place, kept: list[str]) -> tuple[Value, list[str]]:
    fresh, shown = copy.deepcopy(value), []
    found = fresh.get(STATUS_LINE)
    ours, original = unwrap(found.get("command") if isinstance(found, dict) else None, where)
    if ours and isinstance(found, dict):
        shown.append(f"{STATUS_LINE}.command")
        shown.append(f"  from: {found['command']}")
        shown.append(f"  to:   {original if original is not None else '(no status line)'}")
        if original is None:
            del fresh[STATUS_LINE]
        else:
            found["command"] = original
    for event in EVENTS:
        groups = _groups(fresh, event)
        left = _without(groups, where)
        if left == groups:
            continue
        shown.append(f"{HOOKS}.{event}: remove the hook of this kit")
        fresh[HOOKS][event] = left
        if not left and event not in kept:
            del fresh[HOOKS][event]
    if shown and fresh.get(HOOKS) == {} and HOOKS not in kept:
        del fresh[HOOKS]
    return fresh, shown
