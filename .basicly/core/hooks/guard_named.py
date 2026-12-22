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
PROGRAM_FOLDERS = frozenset({"bin", ".bin", "Scripts"})
PACKAGE_RUNNERS = frozenset({"npx", "bunx", "pnpx"})
MANY_TARGETS = frozenset({"make", "gmake", "ninja"})
VERBS = frozenset({"run", "r", "run-parallel", "p", "auto"})
NO_RUN = HELP | {"--list", "--dry-run", "--just-print", "--collect-only", "--listTests"}
PREVIEW = {"make": "-n", "gmake": "-n", "ninja": "-n", "tox": "-l"}
CONFIG = re.compile(r"\.conf(?:ig)?\.")
FOLDER = re.compile(r"^(?:-C|--directory=)(.+)$")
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
MOVE = re.compile(
    r"(?<![\w-])(?:cd|pushd|chdir|-C|--directory|--chdir)[\s=]+"
    r"(?:\"([^\"]+)\"|'([^']+)'|([^\s'\";&|)]+))"
)
FAULTS = (OSError, ValueError, TypeError, AttributeError, LookupError, RecursionError)


class Form(NamedTuple):
    kind: str
    name: str
    folder: Path
    rest: list[str]


class Named(NamedTuple):
    check: str
    form: Form


def placed(word: str, folder: Path) -> str:
    path = folder / word
    try:
        return os.path.normpath(path) if path.exists() else word
    except OSError, ValueError:
        return word


def _moved(rest: list[str], folder: Path) -> tuple[Path, list[str]]:
    kept: list[str] = []
    words = iter(rest)
    for word in words:
        joined = FOLDER.match(word)
        if joined or word in {"-C", "--directory"}:
            folder = Path(os.path.normpath(folder / (joined[1] if joined else next(words, "."))))
        else:
            kept.append(word)
    return folder, kept


def form(raw: list[str], folder: Path) -> Form:
    words = [word.replace("\\", "/") for word in raw]
    if name_of(words[0]) in PACKAGE_RUNNERS:
        words = [word for word in words[1:] if word not in {"-y", "--yes"}] or words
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
    if kind == "script":
        return Form(kind, placed(value, folder), folder, [placed(word, folder) for word in rest])
    folder, rest = _moved(rest, folder)
    return Form(kind, value, folder, [placed(word, folder) for word in rest])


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
            found.append(Named(str(check.get("name")), _wanted(check["command"], root)))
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


def _one_file(word: str, folder: Path) -> bool:
    path = folder / LINE.sub("", word)
    settings = path.suffix.lower() in SETTINGS or CONFIG.search(path.name)
    return bool(path.suffix) and not settings and path.is_file()


def _target(word: str) -> bool:
    fixed = word.startswith("-") or word.isdecimal() or Path(word).is_absolute()
    return not fixed and word not in VERBS


def _more(given: Form, wanted: Form) -> list[str] | None:
    rest = list(given.rest)
    left = []
    for word in wanted.rest:
        if not word.startswith("-"):
            left.append(word)
        elif word in rest:
            rest.remove(word)
        elif word != "--":
            return None
    more: list[str] = []
    option = given.name in MANY_TARGETS
    for word in rest:
        if left and word == left[0]:
            left.pop(0)
            continue
        free = option or word.startswith("-") or "=" in word
        if left and not free:
            return None
        more.append(word)
        option = word.startswith("-") or given.name in MANY_TARGETS
    return None if left else more


def _same_run(given: Form, wanted: Form) -> bool:
    if given[:2] != wanted[:2] or (given.kind == "tool" and given.folder != wanted.folder):
        return False
    more = _more(given, wanted)
    if more is None or any(_one_file(word, given.folder) for word in more):
        return False
    return given.kind == "script" or bool(wanted.rest) or not any(map(_target, more))


def _runs_nothing(words: list[str], given: Form) -> bool:
    if NO_RUN.intersection(words) or PREVIEW.get(given.name) in words:
        return True
    return name_of(words[0]) in SHELL_RUNNERS and given.kind == "script" and words[1] == "-n"


def named_case(words: list[str], cwd: Path) -> str:
    folder = Path(os.path.normpath(cwd.absolute()))
    given = form(words, folder)
    for check in named_tests(folder if given.kind == "script" else given.folder):
        if _same_run(given, check.form) and not _runs_nothing(words, given):
            return f"the check {check.check!r} of basicly.toml, a test run for full mode"
    return ""
