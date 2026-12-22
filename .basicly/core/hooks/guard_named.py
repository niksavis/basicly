from __future__ import annotations

import os
import re
import shlex
import tomllib
from functools import cache
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from guard_runners import HELP, python_part
from guard_shell import SHELL_RUNNERS
from guard_windows import config_files, config_root
from guard_words import simple_commands
from guard_wrappers import POWERSHELLS, PYTHON, name_of, script_of

KEY = "test_run"
WORKERS = "{workers}"
LOCAL = "basicly.local.toml"
PROGRAM_FOLDERS = frozenset({"bin", "Scripts"})
VERBS = frozenset({"run", "auto"})
SETTINGS = frozenset({
    ".ini",
    ".toml",
    ".cfg",
    ".conf",
    ".json",
    ".yaml",
    ".yml",
    ".xml",
    ".txt",
    ".log",
    ".mk",
})
LINE = re.compile(r"(?:::.*|:\d+)$")
MOVE = re.compile(r"\b(?:cd|pushd|directory|chdir|-C)[\s=]+['\"]?([^\s'\";&|)]+)")
FAULTS = (OSError, ValueError, TypeError, AttributeError, LookupError, RecursionError)


class Form(NamedTuple):
    kind: str
    name: str
    rest: list[str]


class Named(NamedTuple):
    check: str
    form: Form
    root: Path


def placed(word: str, folder: Path) -> str:
    path = folder / word
    try:
        return os.path.normpath(path) if path.exists() else word
    except OSError, ValueError:
        return word


def form(raw: list[str], folder: Path) -> Form:
    words = [word.replace("\\", "/") for word in raw]
    head, name = PurePosixPath(words[0]), name_of(words[0])
    kind, value, rest = "tool", name, words[1:]
    if PYTHON.fullmatch(name):
        kind, value, rest = python_part(words)
        module = value.replace(".", "/") + ".py"
        if kind == "module" and (folder / module).is_file():
            kind, value = "script", module
        kind = kind if kind == "script" else "tool"
    elif name in SHELL_RUNNERS and (script := script_of(words)):
        kind, value, rest = "script", script, words[words.index(script) + 1 :]
    elif len(head.parts) > 1 and head.parent.name not in PROGRAM_FOLDERS:
        kind, value = "script", words[0]
    value = placed(value, folder) if kind == "script" else value
    return Form(kind, value, [placed(word, folder) for word in rest])


def _wanted(command: list[str], root: Path) -> Form:
    fixed: list[str] = []
    for word in command:
        if WORKERS not in word:
            fixed.append(word)
        elif word == WORKERS and fixed[-1:] and fixed[-1].startswith("-"):
            fixed.pop()
    commands = [found for found in simple_commands(shlex.join(fixed)) if found]
    shells = SHELL_RUNNERS | POWERSHELLS
    starts = [index for index, words in enumerate(commands) if name_of(words[0]) in shells]
    several = starts and len(commands) - starts[0] > 2
    return form(commands[starts[0]] if several else commands[-1], root)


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
            found.append(Named(str(check.get("name")), _wanted(check["command"], root), root))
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
            folders.append((folders[-1] / Path(move[1]).expanduser()).absolute())
        except RuntimeError:
            continue
    return any(named_tests(Path(os.path.normpath(folder))) for folder in folders)


def _one_file(word: str, folder: Path) -> bool:
    path = folder / LINE.sub("", word)
    return bool(path.suffix) and path.suffix.lower() not in SETTINGS and path.is_file()


def _target(word: str) -> bool:
    fixed = word.startswith("-") or word.isdecimal() or Path(word).is_absolute()
    return not fixed and word not in VERBS


def _more(given: Form, check: Named, folder: Path) -> list[str] | None:
    wanted = check.form
    if given[:2] != wanted[:2]:
        return None
    if given.kind == "tool":
        named = [
            place for flag, place in zip(given.rest, given.rest[1:], strict=False) if flag == "-C"
        ]
        if Path(os.path.normpath(folder / (named or ["."])[0])) != check.root:
            return None
    more = list(given.rest)
    for word in wanted.rest:
        if word not in more:
            return None
        more.remove(word)
    choice = given.kind == "tool" and not wanted.rest and any(map(_target, more))
    return None if choice or any(_one_file(word, folder) for word in more) else more


def named_case(words: list[str], cwd: Path) -> str:
    folder = Path(os.path.normpath(cwd.absolute()))
    checks = named_tests(folder)
    if not checks or HELP.intersection(words):
        return ""
    given = form(words, folder)
    for check in checks:
        if _more(given, check, folder) is not None:
            return f"the check {check.check!r} of basicly.toml, a test run for full mode"
    return ""
