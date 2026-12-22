from __future__ import annotations

import json
import os
import re
import subprocess  # nosec B404
import sys
from collections import Counter
from functools import cached_property
from pathlib import Path

from guard_memory import Command, Loop, Memory
from guard_programs import read_program
from guard_related import judged, module_test, own_test
from guard_runners import NO_FILE, Run, test_run
from guard_shell import (
    SHELL_RUNNERS,
    Outcome,
    deny_json,
    flat,
    nesting_refusal,
    refuse,
    tool_arguments,
)
from guard_words import Reader, read_commands
from guard_wrappers import PYTHON, UNKNOWN, name_of, python_part, script_of

LT_ADVICE = (
    "Local runs stay small: run each test file that you changed once, with at most 4 workers, "
    "for example uv run pytest tests/test_x.py -q -n 4, or the staged checks: "
    "uv run basicly verify --mode staged --affected. Repeated runs, timing and the full suite "
    "belong to GitHub: CI runs them on the pull request"
)
LT_LOAD_ADVICE = (
    "Wait with sleep in the loop, or run the one test file that you changed once. Load, repeated "
    "runs and timing belong to GitHub: CI runs them on the pull request"
)
LT_HELD_STATUSES = ("open", "in_progress")
LT_HOLDER_VARIABLE = "BASICLY_HOLDER"
LT_SHELL_TOOLS = frozenset({"bash", "powershell"})
LT_WORKERS = 4
LT_FILES = 5
LT_RUNS = 2
LT_QUIET = re.compile(r"-[qvsxB]+|--|-n\d*|--(?:tb|basetemp|junitxml|durations|color)(?:=.*)?")
LT_QUIET_VALUES = frozenset({"-n", "--tb", "--basetemp", "--junitxml", "--durations", "--color"})
LT_EDITORS = frozenset({"sed", "perl"})
LT_COPIERS = frozenset({"cp", "mv"})
LT_SCRIPT_BYTES = 512_000
LT_DEPTH = 3
LT_STRESS = frozenset({"stress", "stress-ng"})
LT_NULL = frozenset({"/dev/null", "$null", "NUL"})
LT_MOVES = frozenset({"cd", "pushd", "popd"})
LT_PARAMETER = re.compile(r"\$(?:\d+|[@*])")
LT_IDLE = frozenset({":", "true", "false", "[", "[[", "test", "kill", "continue", "$true"})
LT_WORTH = re.compile(
    r"pytest|py\.test|unittest|vitest|stress|basicly|python|\b(?:yes|test|while|until|for|foreach"
    r"|repeat|source|bash|zsh|dash|sh)\b|\.(?:sh|py)\b|(?:^|[;&|\s])\.\s"
)
LT_IN_SCRIPT = re.compile(
    r"pytest|py\.test|unittest|vitest|stress|\btest\b|basicly|\byes\b|while|pass"
)


def lt_run(cwd: Path, argv: list[str], timeout: int = 5) -> str | None:
    try:
        shown = subprocess.run(  # nosec B603 B607
            argv,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=timeout,
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    return shown.stdout if shown.returncode == 0 else None


def lt_git(cwd: Path, *args: str) -> str | None:
    return lt_run(cwd, ["git", "--no-optional-locks", *args])


def lt_relative(top: str, cwd: Path, paths: list[str]) -> set[str]:
    return {os.path.relpath(Path(top) / path, cwd).replace(os.sep, "/") for path in paths if path}


def lt_changed_files(cwd: Path) -> frozenset[str] | None:
    status = lt_git(cwd, "status", "--porcelain", "--untracked-files=all")
    top = (lt_git(cwd, "rev-parse", "--show-toplevel") or "").strip()
    if status is None or not top:
        return None
    listed = [line[3:].split(" -> ")[-1] for line in status.splitlines() if line]
    for base in ("origin/HEAD", "origin/main"):
        fork = (lt_git(cwd, "merge-base", "HEAD", base) or "").strip()
        if fork:
            listed += (lt_git(cwd, "diff", "--name-only", fork) or "").splitlines()
            break
    return frozenset(lt_relative(top, cwd, listed))


def lt_json(text: str | None) -> dict:
    try:
        found = json.loads(text or "")
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def lt_planned_commands(review: object) -> list[str]:
    held = lt_json(review) if isinstance(review, str) else review
    checks = held.get("checks") if isinstance(held, dict) else None
    listed = checks if isinstance(checks, list) else []
    parts = [
        str(part).split("::", 1)[0]
        for check in listed
        if isinstance(check, dict)
        for part in check.get("command") or []
    ]
    return [part for part in parts if part.endswith(".py")]


def lt_planned_files(cwd: Path) -> frozenset[str]:
    holder = (
        os.environ.get(LT_HOLDER_VARIABLE, "").strip()
        or (lt_git(cwd, "config", "basicly.holder") or "").strip()
    )
    top = (lt_git(cwd, "rev-parse", "--show-toplevel") or "").strip()
    cli = Path(top) / ".basicly" / "core" / "kit" / "tracker" / "cli.py"
    if not holder or not top or not cli.is_file():
        return frozenset()
    ledger = str(Path(top) / ".basicly" / "ledger")
    tracker = [sys.executable, str(cli)]
    statuses = [part for status in LT_HELD_STATUSES for part in ("--status", status)]
    listed = lt_json(lt_run(cwd, [*tracker, "list", ledger, *statuses], 20))
    found: list[str] = []
    records = listed.get("records")
    for record in records if isinstance(records, list) else []:
        fields = record.get("fields") if isinstance(record, dict) else None
        if isinstance(fields, dict) and fields.get("assignee") == holder:
            found += lt_planned_commands(fields.get("process_review"))
    return frozenset(lt_relative(top, cwd, found))


def lt_command(payload: dict) -> str | None:
    tool = str(payload.get("tool_name") or payload.get("toolName") or "").lower()
    if tool not in LT_SHELL_TOOLS:
        return None
    args = tool_arguments(payload)
    command = args.get("command") if isinstance(args, dict) else None
    return command if isinstance(command, str) else None


class Place:
    def __init__(
        self, cwd: Path, before: Place | None = None, stack: tuple[Place, ...] = ()
    ) -> None:
        self.cwd = cwd
        self.written: set[str] = before.written if before else set()
        self.before = before or self
        self.stack = stack

    @cached_property
    def changed(self) -> frozenset[str] | None:
        return lt_changed_files(self.cwd)

    @cached_property
    def planned(self) -> frozenset[str]:
        return lt_planned_files(self.cwd)

    def full(self, path: str) -> str:
        return os.path.normpath(self.cwd.absolute() / path)

    def shown(self, path: str) -> str:
        return self.full(path).removeprefix(f"{self.full('.')}/")

    def present(self, path: str) -> bool:
        return (self.cwd / path).is_file()

    def related(self, path: str) -> bool:
        return module_test(self.cwd, path, self.changed or frozenset())

    def moved(self, words: list[str]) -> Place:
        named = [word for word in words[1:] if not word.startswith("-") or word == "-"]
        if words[0] == "popd":
            return self.stack[-1] if self.stack else self
        stack = (*self.stack, self) if words[0] == "pushd" else self.stack
        try:
            folder = Path(named[0]).expanduser() if named else Path.home()
        except RuntimeError:
            return self
        return Place(self.before.cwd if named == ["-"] else self.cwd / folder, self, stack)

    def script(self, name: str) -> str:
        path = self.cwd / name
        try:
            if not path.is_file() or path.stat().st_size > LT_SCRIPT_BYTES:
                return ""
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError, ValueError:
            return ""
        if not LT_IN_SCRIPT.search(text):
            return ""
        return "" if lt_git(self.cwd, "ls-files", "--error-unmatch", "--", name) else text


def lt_module_file(name: str, place: Place) -> str:
    if name.endswith(".py") or "/" in name:
        return name.removeprefix("./")
    parts = name.split(".")
    for count in range(len(parts), 0, -1):
        path = "/".join(parts[:count]) + ".py"
        if place.present(path):
            return path
    tests = [index for index, part in enumerate(parts) if part.startswith("test_")]
    return "/".join(parts[: tests[0] + 1]) + ".py" if tests else name


def lt_loop_case(run: Run, loops: tuple[Loop, ...]) -> str:
    for loop in loops:
        mark = re.compile(rf"\$\{{?{re.escape(loop.name)}\b\}}?") if loop.name else None
        if mark is None or not any(mark.search(name) for name in [*run.files, *run.names]):
            return f"{run.runner} in a loop repeats the same tests"
        if loop.items is None:
            return f"{run.runner} in a loop over test files that the command does not show"
        if len(set(loop.items)) < len(loop.items):
            return f"{run.runner} in a loop that names a test file more than once"
        run.files = [
            mark.sub(lambda _, item=item: item, path) for path in run.files for item in loop.items
        ]
    return ""


def lt_unknown(path: str, command: Command) -> bool:
    given = command.given and LT_PARAMETER.search(path) is not None
    return given or (command.computed and "$" in path)


def lt_file_case(run: Run, place: Place, command: Command) -> str:
    shown = [path for path in run.files if not lt_unknown(path, command)]
    if run.files and not shown:
        return ""
    if {"$@", "$*"}.issuperset(shown):
        return f"{run.runner} {NO_FILE}"
    files = [lt_module_file(path, place) if run.dotted else path for path in shown]
    files = list(dict.fromkeys(path.split("::", 1)[0].removeprefix("./") for path in files))
    files = [place.shown(path) if path.startswith("/") else path for path in files]
    hidden = [path for path in files if "$" in path]
    folders = [path for path in files if not path.endswith(".py")]
    if hidden or folders:
        case = "a test file that the command does not show" if hidden else folders[0]
        return f"{run.runner} over {case}{'' if hidden else ' runs a test set'}"
    changed = None if run.runner != "pytest" and len(files) <= LT_FILES else place.changed
    if changed is None and run.runner == "pytest":
        return f"pytest over {len(files)} test files is a test set" if len(files) > 1 else ""
    if changed is None:
        return lt_count_case(run.runner, files, place)
    before = place.written - {place.full(path) for path in command.targets}
    changed |= {path for path in files if place.full(path) in before}
    own = [path for path in files if place.present(path) and own_test(path, changed)]
    unchanged = [path for path in files if path not in changed and path not in own]
    found = judged(files, unchanged, lambda: place.planned, place.related, place.present)
    return (found or "").replace("pytest", run.runner, 1)


def lt_count_case(runner: str, files: list[str], place: Place) -> str:
    named = {path.removeprefix("./") for path in files if "." in path or "/" in path}
    if len(named) <= LT_FILES or runner == "cargo test":
        return ""
    if all(path in (place.changed or ()) or place.full(path) in place.written for path in named):
        return ""
    return f"{runner} over {len(named)} test files is a test set"


def lt_again_case(run: Run, words: list[str], seen: Counter[tuple[str, ...]]) -> str:
    pairs = zip(["", *words], words, strict=False)
    key = tuple(
        word for last, word in pairs if not LT_QUIET.fullmatch(word) and last not in LT_QUIET_VALUES
    )
    seen[key] += 1
    again = run.files and seen[key] > LT_RUNS and not any("$" in part for part in key)
    return f"{run.runner} runs the same tests more than {LT_RUNS} times" if again else ""


def lt_case(run: Run, command: Command, place: Place) -> str:
    if run.repeats:
        return f"{run.runner} with {run.repeats} repeats the same tests"
    if found := lt_loop_case(run, command.loops) or run.whole:
        return found
    if run.workers and not (run.workers.isdecimal() and int(run.workers) <= LT_WORKERS):
        return f"{run.runner} with {run.workers} workers, more than {LT_WORKERS}"
    if run.judged:
        return lt_file_case(run, place, command)
    return lt_count_case(run.runner, run.files, place)


def lt_load(memory: Memory) -> str:
    for command in memory.commands:
        name = name_of(command.words[0])
        if name in LT_STRESS and not {"--help", "--version"}.intersection(command.words):
            return f"{name} makes artificial load"
        if name == "yes" and LT_NULL.intersection(command.targets):
            return "yes into the null device makes artificial load"
    for loop in memory.every_loop:
        if loop.spins and all(words[0] in LT_IDLE for words in loop.inner):
            return "a loop that does nothing makes artificial load"
    return ""


def lt_started(command: Command, memory: Memory, place: Place) -> Memory | None:
    words, name = command.words, name_of(command.words[0])
    inner = Memory(loops=list(command.loops))
    kind, value, _ = python_part(words) if PYTHON.fullmatch(name) else ("", "", [])
    if kind == "code":
        read_program(value, inner)
        return inner
    script = value if kind == "script" else ""
    if name in SHELL_RUNNERS or name in {".", "source"}:
        script = script_of(words)
    elif not kind and "/" in words[0]:
        script = words[0]
    known = script.removeprefix("./")
    held = memory.files.get(known, "")
    hidden = "$" in script and (not held or UNKNOWN in script)
    if not script or hidden or (known in memory.written and not held):
        return None
    text = held or place.script(script)
    inner.given = words[-1] != script
    if kind == "script" or re.match(r"#!.*python", text):
        read_program(text, inner)
    elif text and (
        name in SHELL_RUNNERS | {".", "source"} or script.endswith("sh") or text[:2] == "#!"
    ):
        Reader(text, inner).read()
    return inner


def lt_written(words: list[str]) -> list[str]:
    name = name_of(words[0])
    if name in LT_EDITORS and any(word.startswith("-i") for word in words):
        return words[1:]
    if name not in LT_COPIERS:
        return []
    return [words[-1], *(f"{words[-1]}/{Path(word).name}" for word in words[1:-1])]


def lt_refusal(
    memory: Memory,
    place: Place,
    depth: int = LT_DEPTH,
    seen: Counter[tuple[str, ...]] | None = None,
) -> tuple[str, str]:
    seen = Counter() if seen is None else seen
    place.written.update(place.full(path) for path in memory.written if memory.computed)
    if load := lt_load(memory):
        return load, LT_LOAD_ADVICE
    places: list[tuple[tuple[int, ...], Place]] = [((), place)]
    for command in memory.commands:
        while len(places) > 1 and command.scope[: len(places[-1][0])] != places[-1][0]:
            places.pop()
        place = places[-1][1]
        if command.words[0] in LT_MOVES:
            if len(places) > 1 and places[-1][0] == command.scope:
                places.pop()
            places.append((command.scope, place.moved(command.words)))
            continue
        shown = " ".join(command.words)[:200]
        run = test_run(command.words)
        if run and (
            found := lt_case(run, command, place) or lt_again_case(run, command.words, seen)
        ):
            return f"{found}: {shown!r}", LT_ADVICE
        made = [*command.targets, *lt_written(command.words)]
        place.written.update(place.full(path) for path in made)
        inner = lt_started(command, memory, place) if depth else None
        found, advice = lt_refusal(inner, place, depth - 1, seen) if inner else ("", "")
        if found:
            return f"{found}, started by {shown.splitlines()[0]!r}", advice
    return "", ""


def local_test_guard_could_fire(payload: dict) -> bool:
    return bool(LT_WORTH.search(flat(lt_command(payload) or "")))


def local_test_guard(payload: dict) -> Outcome | None:
    command = lt_command(payload)
    if command is None:
        return None
    if nested := nesting_refusal(command):
        return nested
    tool = str(payload.get("tool_name") or payload.get("toolName") or "").lower()
    memory = read_commands(command, tool == "powershell")
    found, advice = lt_refusal(memory, Place(Path(str(payload.get("cwd") or "."))))
    if not found:
        return None
    reason = f"local-test-guard: refusing {found}. {advice}"
    return refuse(reason, deny_json(payload, reason))
