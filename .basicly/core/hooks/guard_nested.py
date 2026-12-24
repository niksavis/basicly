from __future__ import annotations

import re
import shlex
import time
from datetime import UTC, datetime
from itertools import takewhile
from typing import Any

from guard_git import (
    DG_ADVICE,
    DG_ASSIGNMENT,
    DG_FORCE_ADVICE,
    DG_RULES,
    DG_STASH_ADVICE,
    dg_approval_of,
    dg_command,
    dg_discards,
    dg_forces,
    dg_git_words,
    dg_wrong_date,
)
from guard_memory import ARITHMETIC, Memory
from guard_shell import BLOCK_EXIT_CODE, flat, refuse
from guard_words import Reader
from guard_wrappers import name_of

WORTH = re.compile("|".join(["push", *DG_RULES]))
REACH = re.compile(ARITHMETIC.pattern.removesuffix(r"*?\)\)") + "*+")
SECONDS = 10
LETTERS = 5_000_000
FAULTS = (OSError, ValueError, TypeError, AttributeError, LookupError, RuntimeError, MemoryError)
ALONE = (
    " An approval counts only for a git command that starts directly after a line end or a "
    "separator such as ; or &&, not after a word such as do or then and not after a bracket."
)
UNREAD = (
    "discard-guard: refusing a command that the guard cannot read to its end, with git and a "
    "word such as push or reset in it. Split it into several commands, or give a long text "
    "from a file."
)


class Budget:
    def __init__(self) -> None:
        self.letters = LETTERS
        self.end = time.monotonic() + SECONDS
        self.given: dict[int, tuple[str | None, str]] = {}

    def spend(self, letters: int) -> None:
        self.letters -= letters
        if self.letters < 0 or time.monotonic() > self.end:
            raise RuntimeError


class BoundedReader(Reader):
    def __init__(self, text: str, memory: Memory, escape: str, budget: Budget) -> None:
        super().__init__(text, memory, escape)
        self.budget = budget
        self.began = 0

    def child(self, text: str, escape: str = "\\") -> Reader:
        return BoundedReader(text, self.memory, escape, self.budget)

    def add(self, text: str, bare: bool = False) -> None:
        self.budget.spend(len(text) + 1)
        if self.word is None and not self.words:
            self.began = self.at
        super().add(text, bare)

    def nested(self, stop: str) -> None:
        began = self.began
        super().nested(stop)
        self.began = began

    def expands(self, quoted: bool) -> bool:
        tried = ARITHMETIC.match(self.text, self.at) or REACH.match(self.text, self.at)
        self.budget.spend(len(tried[0]) if tried else 1)
        return super().expands(quoted)

    def starts_alone(self) -> bool:
        at = self.began
        while at > 0 and (self.text[at - 1] in " \t" or self.text.startswith("\\\n", at - 2)):
            at -= 1 if self.text[at - 1] in " \t" else 2
        return at == 0 or (at > 0 and self.text[at - 1] in ";|&\n")

    def command(self, words: list[str]) -> None:
        given = [word for word in words if word.startswith("BASICLY_APPROVAL=")]
        assigned = list(takewhile(DG_ASSIGNMENT.match, words)) if self.starts_alone() else []
        before, self.began = len(self.memory.commands), -1
        super().command(words)
        if given and before < len(self.memory.commands):
            self.budget.given[id(self.memory.commands[before])] = (
                dg_approval_of(assigned, datetime.now(UTC)),
                dg_wrong_date(shlex.join(given)),
            )


def nested_refusal(command: str) -> str:
    budget = Budget()
    memory = BoundedReader(command, Memory(), "\\", budget).read()
    found = [found for found in memory.commands if name_of(found.words[0]) == "git"]
    read = [(" ".join(one.words)[:200], dg_git_words(one.words), id(one)) for one in found]
    if forced := [shown for shown, words, _key in read if dg_forces(words)]:
        return f"discard-guard: refusing {forced[0]!r}: {DG_FORCE_ADVICE}"
    for shown, words, key in read:
        approval, wrong = budget.given.get(key, (None, ""))
        if dg_discards(words) and not approval:
            advice = DG_STASH_ADVICE if words[0] == "stash" else DG_ADVICE
            return f"discard-guard: refusing {shown!r}: {wrong}{advice}{ALONE}"
    return ""


def nested(checks: tuple[Any, ...], payload: dict, errors: list[str]) -> int:
    known = "discard-guard" in [check.check_id for check in checks]
    command = dg_command(payload) if known else None
    text = flat((command or "").replace("\\\n", ""))
    if command is None or "git" not in text or not WORTH.search(text):
        return 0
    try:
        found = nested_refusal(command)
    except FAULTS:
        found = UNREAD
    if found:
        errors.append(refuse(found).err)
    return BLOCK_EXIT_CODE if found else 0
