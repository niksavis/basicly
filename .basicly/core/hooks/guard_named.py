from __future__ import annotations

import os
import shlex
import tomllib
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import NamedTuple

from guard_runners import HELP, python_part
from guard_windows import config_files, config_root
from guard_words import simple_commands
from guard_wrappers import PYTHON, name_of

KEY = "test_run"
WORKERS = "{workers}"


class Named(NamedTuple):
    check: str
    form: tuple[str, ...]


def placed(word: str, folder: Path) -> str:
    path = folder / word
    try:
        return os.path.normpath(path) if path.exists() else word
    except OSError, ValueError:
        return word


def form(words: list[str], folder: Path) -> tuple[str, ...]:
    head = words[0]
    if PYTHON.fullmatch(name_of(head)):
        kind, value, rest = python_part(words)
        module = value.replace(".", "/") + ".py"
        if kind == "module" and placed(module, folder) != module:
            kind, value = "script", module
        start = ["python", kind, placed(value, folder) if kind == "script" else value]
    elif head.endswith(".py"):
        start, rest = ["python", "script", placed(head, folder)], words[1:]
    else:
        start, rest = [placed(head, folder) if "/" in head else name_of(head)], words[1:]
    return (*start, *(placed(word, folder) for word in rest))


def _full_only(check: object) -> bool:
    return isinstance(check, dict) and check.get(KEY) is True and check.get("modes") == ["full"]


def _read(path: Path, root: Path) -> Iterator[Named]:
    text = path.read_text(encoding="utf-8")
    if KEY not in text:
        return
    for check in tomllib.loads(text).get("verify", {}).get("checks", []):
        if _full_only(check):
            commands = simple_commands(shlex.join(check["command"]))
            yield Named(str(check.get("name")), form(commands[-1], root))


@cache
def named_tests(cwd: Path) -> tuple[Named, ...]:
    root = config_root(cwd)
    found: list[Named] = []
    for path in config_files(root) if root else ():
        try:
            found += _read(path, root or cwd)
        except OSError, ValueError, TypeError, AttributeError, LookupError:
            continue
    return tuple(found)


def _one_test(word: str, folder: Path) -> bool:
    path = folder / word.split("::", 1)[0]
    return "test" in path.name.lower() and path.is_file()


def _target(word: str) -> bool:
    return not (word.startswith("-") or word.isdecimal() or Path(word).is_absolute())


def named_case(words: list[str], cwd: Path) -> str:
    folder = cwd.absolute()
    checks = named_tests(folder)
    if not checks or HELP.intersection(words):
        return ""
    given = form(words, folder)
    for check, wanted in checks:
        size = len(wanted)
        same = len(given) >= size and all(
            word == part if WORKERS not in part else word.startswith(part.split(WORKERS)[0])
            for word, part in zip(given, wanted, strict=False)
        )
        more = given[size:]
        other = size == 1 and any(map(_target, more))
        if same and not other and not any(_one_test(word, folder) for word in more):
            return f"the check {check!r} of basicly.toml, a test run for full mode"
    return ""
