from __future__ import annotations

import os
import re
import tomllib
from functools import cache
from pathlib import Path
from typing import NamedTuple

from guard_windows import config_files, config_root
from guard_wrappers import folder_of, unwrapped

KEY = "test_run"
WORKERS = "{workers}"
LOCAL = "basicly.local.toml"
COUNT = re.compile(r"\d+%?|auto|logical|\{workers\}")
SHORT = frozenset({"-j", "-n", "-p"})
LONG = frozenset({"--jobs", "--max-workers", "--maxWorkers", "--numprocesses", "--parallel"})
LONG |= {"--workers"}
ALONE = frozenset({"--", "-j", "--jobs", "--parallel"})
FAULTS = (OSError, ValueError, TypeError, AttributeError, LookupError, RecursionError)


class Named(NamedTuple):
    check: str
    folder: Path
    words: list[str]


def _sets_workers(word: str) -> bool:
    name, equals, count = word.partition("=")
    if not equals:
        name, count = word[:2], word[2:]
    return name in (SHORT | LONG if equals else SHORT) and bool(COUNT.fullmatch(count))


def without_workers(words: list[str]) -> list[str]:
    end = len(words)
    while end > 1:
        if words[end - 1] in ALONE or _sets_workers(words[end - 1]):
            end -= 1
        elif words[end - 2] in SHORT | LONG and COUNT.fullmatch(words[end - 1]):
            end -= 2
        else:
            break
    return words[:end]


def _same(word: str, given: str) -> bool:
    before, mark, after = word.partition(WORKERS)
    if not mark:
        return word == given
    count = given.removeprefix(before).removesuffix(after)
    return given == before + count + after and bool(COUNT.fullmatch(count))


def same_run(words: list[str], given: list[str]) -> bool:
    asked = without_workers(given)
    forms = [without_workers(words)]
    if len(words) > 1 and WORKERS in words[-1]:
        forms.append(without_workers(words[:-1]))
    return any(
        len(form) == len(asked) and all(map(_same, form, asked, strict=False)) for form in forms
    )


def _named(name: str, command: list[str], root: Path) -> Named:
    if not all(isinstance(word, str) for word in command):
        raise TypeError(name)
    folder, words = root, command
    while len(inner := unwrapped(words)) == 1 and inner[0] and isinstance(inner[0], list):
        folder, words = folder / folder_of(words), inner[0]
    return Named(name, Path(os.path.normpath(folder)), words)


def _read(path: Path, root: Path, before: list[Named]) -> list[Named]:
    text = path.read_text(encoding="utf-8")
    if KEY not in text and path.name != LOCAL:
        return before
    checks = tomllib.loads(text).get("verify", {}).get("checks")
    if not isinstance(checks, list):
        return before
    found = [] if path.name == LOCAL else before
    for check in checks:
        try:
            if check.get(KEY) is not True or set(check.get("modes") or ()) != {"full"}:
                continue
            found.append(_named(str(check.get("name")), check["command"], root))
        except FAULTS:
            continue
    return found


@cache
def named_tests(cwd: Path) -> tuple[Named, ...]:
    root = config_root(cwd.absolute())
    found: list[Named] = []
    for path in config_files(root) if root else ():
        try:
            found = _read(path, root or cwd, found)
        except FAULTS:
            continue
    return tuple(found)


def named_case(words: list[str], cwd: Path, checks: tuple[Named, ...]) -> str:
    if not checks or "$" in str(cwd):
        return ""
    folder = Path(os.path.normpath(cwd.absolute()))
    for check in checks:
        if check.folder == folder and same_run(check.words, words):
            return f"the check {check.check!r} of basicly.toml, a test run for full mode"
    return ""
