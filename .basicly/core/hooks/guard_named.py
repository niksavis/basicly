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
COUNTED = frozenset("jnp")
LETTERS = frozenset("qsvx")
OWN_LETTERS = {"make": "ks", "gmake": "ks", "mvn": "q", "mvnw": "q"}
COUNTS = frozenset({"--jobs", "--maxWorkers", "--max-workers", "--numprocesses", "--parallel"})
COUNTS |= {"--workers"}
STYLES = frozenset({"--color", "--colors", "--console", "--headed", "--no-color", "--progress"})
STYLES |= {"--output-on-failure", "--quiet", "--reporter", "--silent", "--tb", "--verbose"}
MOVE = re.compile(
    r"(?<![\w-])(?:(?i:cd|pushd|chdir|sl|set-location|push-location)|-C|--directory|--chdir)[\s=]+"
    r"(?i:-(?:literal)?path\s+)?"
    r"(?:\"([^\"]+)\"|'([^']+)'|([^\s'\";&|)]+))"
)
FAULTS = (OSError, ValueError, TypeError, AttributeError, LookupError, RecursionError)


class Named(NamedTuple):
    check: str
    folder: Path
    words: list[str]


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


def _count(word: str) -> bool:
    return word.isdecimal() or word == "auto"


def _same(word: str, given: str) -> bool:
    before, mark, after = word.partition(WORKERS)
    if not mark:
        return word == given
    size = len(before) + len(after)
    return len(given) > size and given.startswith(before) and given.endswith(after)


def _ends(words: list[str], given: list[str]) -> set[int]:
    places, index = {0}, 0
    while index < len(words):
        size = 1 + (words[index].startswith("-") and words[index + 1 : index + 2] == [WORKERS])
        part = words[index : index + size]
        found = {
            place + size
            for place in places
            if len(given) >= place + size
            and all(_same(word, other) for word, other in zip(part, given[place:], strict=False))
        }
        places = found | places if part == ["--"] or WORKERS in part[-1] else found
        index += size
    return places


def _still_the_run(program: str, options: list[str]) -> bool:
    letters = OWN_LETTERS.get(program, LETTERS)
    open_count = ""
    for word in [*options, ""]:
        if open_count and _count(word):
            open_count = ""
            continue
        name, equals, value = word.partition("=")
        if open_count == "-n":
            return False
        open_count = ""
        if not word or name in STYLES or word == "--":
            continue
        if name in COUNTS or (word[0] == "-" and word[1:2] in COUNTED):
            value = value if equals or name in COUNTS else word[2:]
            if value and not _count(value):
                return False
            open_count = "" if value else name
        elif word[0] != "-" or not word[1:] or not set(word[1:]) <= set(letters):
            return False
    return True


def _named(name: str, command: list[str], folder: Path) -> Named:
    words = command
    while len(inner := unwrapped(words)) == 1 and inner[0] and isinstance(inner[0], list):
        folder, words = _inner(folder, folder_of(words)), inner[0]
    return Named(name, folder, plain(words))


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
    given = plain(words) if checks else []
    for check in checks:
        if any(_still_the_run(given[0], given[end:]) for end in _ends(check.words, given)):
            return f"the check {check.check!r} of basicly.toml, a test run for full mode"
    return ""
