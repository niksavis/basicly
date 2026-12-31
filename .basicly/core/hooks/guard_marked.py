from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from guard_memory import Memory
from guard_named import Named, named_case, named_tests
from guard_nested import BoundedReader, Budget
from guard_runs import ADVICE, MOVES, Facts, Place
from guard_shell import BLOCK_EXIT_CODE, refuse
from guard_tests import lt_command, lt_directory, lt_facts
from guard_words import TICK

SECONDS = 3
CHANGES = 1_000
FOLDER = 4_096
FAULTS = (Exception,)
OTHER_MOVES = frozenset({"chdir", "sl", "set-location", "push-location", "pop-location"})


class Folders:
    def __init__(self, start: Path, facts: Facts) -> None:
        self.held: list[tuple[tuple[int, ...], Place]] = [((), Place(start, facts))]
        self.changes = 0

    def at(self, scope: tuple[int, ...]) -> Place:
        while len(self.held) > 1 and scope[: len(self.held[-1][0])] != self.held[-1][0]:
            self.held.pop()
        return self.held[-1][1]

    def change(self, scope: tuple[int, ...], words: list[str]) -> None:
        moved = self.at(scope).moved(words)
        self.changes += 1
        if self.changes > CHANGES or len(str(moved.cwd)) > FOLDER:
            raise ValueError
        if len(self.held) > 1 and self.held[-1][0] == scope:
            self.held.pop()
        self.held.append((scope, moved))


def marked_run(memory: Memory, folders: Folders, checks: tuple[Named, ...], budget: Budget) -> str:
    for command in memory.commands:
        budget.spend(len(checks) + len(command.words))
        if command.words[0] in MOVES:
            folders.change(command.scope, command.words)
        elif command.words[0].lower() in OTHER_MOVES | MOVES:
            return ""
        elif found := named_case(command.words, folders.at(command.scope).cwd, checks):
            shown = " ".join(command.words)[:200]
            return f"local-test-guard: refusing {found}: {shown!r}. {ADVICE}"
    return ""


def marked_refusal(command: str, tool: str, start: Path) -> str:
    checks = named_tests(start)
    if not checks:
        return ""
    checks = (*checks, *named_tests(lt_directory(command, start)))
    budget = Budget()
    budget.end = time.monotonic() + SECONDS
    escape = TICK if tool.lower() == "powershell" else "\\"
    memory = BoundedReader(command, Memory(), escape, budget).read()
    return marked_run(memory, Folders(start, lt_facts()), checks, budget)


def marked(checks: tuple[Any, ...], payload: dict, errors: list[str]) -> int:
    tool = str(payload.get("tool_name", ""))
    if not any(check.check_id == "local-test-guard" and tool in check.tools for check in checks):
        return 0
    try:
        command = lt_command(payload)
        start = Path(str(payload.get("cwd") or "."))
        found = marked_refusal(command, tool, start) if command else ""
    except FAULTS:
        return 0
    if found:
        errors.append(refuse(found).err)
    return BLOCK_EXIT_CODE if found else 0
