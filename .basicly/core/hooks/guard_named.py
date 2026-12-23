from __future__ import annotations

import os
import posixpath
import re
import tomllib
from functools import cache
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from guard_runners import python_part
from guard_shell import SHELL_RUNNERS
from guard_windows import config_files, config_root
from guard_wrappers import PYTHON, folder_of, name_of, script_of, unwrapped

KEY = "test_run"
WORKERS = "{workers}"
LOCAL = "basicly.local.toml"
PROGRAM_FOLDERS = frozenset({"bin", ".bin", "Scripts"})
READ_ONLY = re.compile(r"-[a-z]*n[a-z]*")
END = r"\x00"
COUNT = r"[\x00=]?(?:\d+|auto)"
RUNS_NOTHING = r"help|version|list|no-?run|no-?test(?![\w-])|dry-?run|collect-only|just-print"
OPTIONS = (
    rf"(?:{END}(?:-n{COUNT}|-(?![hnlV](?:{END}|\Z))(?P<letter>[A-Za-z])(?P=letter)*(?:{COUNT})?"
    rf"|--(?!{RUNS_NOTHING})[A-Za-z][\w-]*(?:{COUNT})?))*"
)
MOVE = re.compile(
    r"(?<![\w-])(?:cd|pushd|chdir|-C|--directory|--chdir)[\s=]+"
    r"(?:\"([^\"]+)\"|'([^']+)'|([^\s'\";&|)]+))"
)
FAULTS = (OSError, ValueError, TypeError, AttributeError, LookupError, RecursionError)


class Named(NamedTuple):
    check: str
    folder: Path
    pattern: re.Pattern[str]


def _inner(folder: Path, place: str) -> Path:
    return Path(os.path.normpath(folder / place))


def plain(raw: list[str]) -> list[str]:
    words = [word.replace("\\", "/") for word in raw]
    name = name_of(words[0])
    if PYTHON.fullmatch(name):
        kind, value, rest = python_part(words)
        words = [value, *rest] if kind in {"script", "module"} else words
    elif name in SHELL_RUNNERS and (script := script_of(words)):
        start = words.index(script)
        words = words if any(map(READ_ONLY.fullmatch, words[1:start])) else words[start:]
    head = PurePosixPath(words[0])
    program = len(head.parts) == 1 or head.parent.name in PROGRAM_FOLDERS
    return [name_of(words[0]) if program else posixpath.normpath(words[0]), *words[1:]]


def _pattern(words: list[str]) -> re.Pattern[str]:
    text, index = re.escape(words[0]), 1
    while index < len(words):
        size = (
            2 if words[index].startswith("-") and words[index + 1 : index + 2] == [WORKERS] else 1
        )
        part = "".join(END + re.escape(word) for word in words[index : index + size])
        part = part.replace(re.escape(WORKERS), r"[^\x00]+")
        free = words[index] == "--" or WORKERS in words[index + size - 1]
        text += f"(?:{part})?" if free else part
        index += size
    return re.compile(text + OPTIONS)


def _named(name: str, command: list[str], folder: Path) -> Named:
    words = command
    while len(inner := unwrapped(words)) == 1 and inner[0] and isinstance(inner[0], list):
        folder, words = _inner(folder, folder_of(words)), inner[0]
    return Named(name, folder, _pattern(plain(words)))


def _read(path: Path, root: Path, before: list[Named]) -> list[Named]:
    text = path.read_text(encoding="utf-8")
    if KEY not in text and path.name != LOCAL:
        return before
    checks = tomllib.loads(text).get("verify", {}).get("checks")
    if not isinstance(checks, list):
        return before
    found = [] if path.name == LOCAL else before
    for check in checks:
        if check.get(KEY) is not True or set(check.get("modes") or ()) != {"full"}:
            continue
        try:
            found.append(_named(str(check.get("name")), check["command"], root))
        except FAULTS:
            continue
    return found


@cache
def named_tests(cwd: Path) -> tuple[Named, ...]:
    root = config_root(cwd)
    found: list[Named] = []
    for path in config_files(root) if root else ():
        try:
            found = _read(path, root or cwd, found)
        except FAULTS:
            continue
    return tuple(found)


def names_a_marked_project(command: str, cwd: Path) -> bool:
    folders = [cwd.absolute()]
    for move in MOVE.finditer(command):
        try:
            target = Path(move[1] or move[2] or move[3])
            folders.append((folders[-1] / target.expanduser()).absolute())
        except RuntimeError:
            continue
    return any(named_tests(Path(os.path.normpath(folder))) for folder in folders)


def named_case(words: list[str], cwd: Path) -> str:
    folder = _inner(cwd.absolute(), "")
    checks = [check for check in named_tests(folder) if check.folder == folder]
    given = "\x00".join(plain(words)) if checks else ""
    for check in checks:
        if check.pattern.fullmatch(given):
            return f"the check {check.check!r} of basicly.toml, a test run for full mode"
    return ""
