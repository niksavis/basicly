from __future__ import annotations

import os
import re
import shlex
import tomllib
from functools import cache
from pathlib import Path
from typing import NamedTuple

from guard_shell import RUNNER_VALUE_FLAGS
from guard_windows import config_files, config_root
from guard_words import ASSIGNMENT
from guard_wrappers import folder_of, name_of, unwrapped

KEY = "test_run"
WORKERS = "{workers}"
LOCAL = "basicly.local.toml"
COUNT = re.compile(r"\d+%?|auto|logical|\{workers\}|\$\(\)|\$[\w:]+")
SHORT = frozenset({"-j", "-n", "-p"})
LONG = frozenset({"--jobs", "--max-workers", "--maxWorkers", "--numprocesses", "--parallel"})
LONG |= {"--workers"}
ALONE = frozenset({"--", "-j", "--jobs", "--parallel"})
RUNNERS = frozenset(RUNNER_VALUE_FLAGS) - {"xargs"}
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


def _inside(words: list[str]) -> list[str]:
    inner = unwrapped(words)
    if len(inner) != 1:
        return []
    if isinstance(inner[0], list):
        return inner[0]
    return shlex.split(inner[0]) if name_of(words[0]) in RUNNERS else []


def _named(name: str, command: list[str], root: Path) -> list[Named]:
    if not all(isinstance(word, str) for word in command):
        raise TypeError(name)
    found: list[Named] = []
    folder, words = root, command
    while words:
        if ASSIGNMENT.fullmatch(words[0]):
            words = words[1:]
            continue
        found.append(Named(name, Path(os.path.normpath(folder)), words))
        folder, words = folder / folder_of(words), _inside(words)
    return found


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
            found += _named(str(check.get("name")), check["command"], root)
        except FAULTS:
            continue
    return found


@cache
def named_tests(cwd: Path) -> tuple[Named, ...]:
    found: list[Named] = []
    try:
        root = config_root(cwd.absolute())
        paths = config_files(root) if root else []
    except FAULTS:
        return ()
    for path in paths:
        try:
            found = _read(path, root or cwd, found)
        except FAULTS:
            continue
    return tuple(found)


def named_case(words: list[str], cwd: Path, checks: tuple[Named, ...]) -> str:
    if not checks or "$" in str(cwd):
        return ""
    try:
        folder = Path(os.path.normpath(cwd.absolute()))
    except FAULTS:
        return ""
    for check in checks:
        if check.folder == folder and same_run(check.words, words):
            return f"the check {check.check!r} of basicly.toml, a test run for full mode"
    return ""
