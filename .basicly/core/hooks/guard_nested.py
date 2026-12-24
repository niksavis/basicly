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
from guard_memory import ARITHMETIC, KEYWORDS, Memory
from guard_shell import BLOCK_EXIT_CODE, flat, refuse
from guard_words import ARRAY, TICK, VARIABLE, Reader
from guard_wrappers import UNKNOWN, name_of

WORTH = re.compile("|".join(["push", *DG_RULES]))
REACH = re.compile(ARITHMETIC.pattern.removesuffix(r"*?\)\)") + "*+")
SECONDS = 10
LETTERS = 5_000_000
STARTS = frozenset({"if", "elif", "while", "until", "for", "select"})
CLOSES = {"${": "}", "$(": ")", "(": ")", '"': '"', TICK: TICK}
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
        self.whole = False
        self.split = False

    def spend(self, letters: int) -> None:
        self.letters -= letters
        if self.letters < 0 or time.monotonic() > self.end:
            raise RuntimeError


def after_a_condition(words: list[str]) -> list[str]:
    start = next((at for at, word in enumerate(words) if word not in KEYWORDS - STARTS), 0)
    if words[start : start + 1] and words[start] in STARTS:
        for at in range(start + 1, len(words)):
            if words[at] in {"then", "do", "]]"}:
                return words[at + 1 :]
    return []


class BoundedReader(Reader):
    def __init__(self, text: str, memory: Memory, escape: str, budget: Budget) -> None:
        super().__init__(text, memory, escape)
        self.budget = budget
        self.began = 0
        self.noted = -1

    def child(self, text: str, escape: str = "\\") -> Reader:
        return BoundedReader(text, self.memory, escape, self.budget)

    def add(self, text: str, bare: bool = False) -> None:
        self.budget.spend(len(text) + 1)
        if self.word is None and not self.words:
            self.began = self.at
        super().add(text, bare)

    def closed(self, stop: str) -> None:
        last = self.at - 1
        if last >= len(self.text) or self.text[last] != stop or self.escaped(last):
            raise ValueError

    def escaped(self, at: int) -> bool:
        first = at
        while first > 0 and self.text[first - 1] == self.escape:
            first -= 1
        self.budget.spend(at - first + 1)
        return (at - first) % 2 == 1

    def comment(self, stop: str) -> None:
        if self.at and self.text[self.at - 1] not in " \t\n;|&()" + TICK:
            self.add("#", True)
            self.at += 1
        else:
            super().comment(stop)
            self.noted = self.at

    def nested(self, stop: str) -> None:
        began = self.began
        super().nested(stop)
        self.closed(stop)
        self.began = began

    def array(self) -> None:
        began = self.began
        super().array()
        self.began = began

    def quoted(self, stop: str) -> None:
        super().quoted(stop)
        if stop:
            self.closed(stop)

    def plain_quote(self, letter: str) -> bool:
        found = super().plain_quote(letter)
        if self.at > len(self.text):
            raise ValueError
        return found

    def redirects(self) -> bool:
        start, known = self.at, len(self.fresh)
        found = super().redirects()
        if len(self.fresh) > known and not self.text.startswith("<<-", start):
            self.fresh[-1].tag = "\t" + self.fresh[-1].tag
        return found

    def body(self, tag: str) -> str:
        lines = []
        while self.at < len(self.text):
            self.budget.spend(1)
            end = self.text.find("\n", self.at)
            line = self.text[self.at : end if end >= 0 else len(self.text)]
            self.at += len(line) + 1
            if (line if tag[:1] == "\t" else line.lstrip("\t")) == tag.removeprefix("\t"):
                return "\n".join(lines)
            lines.append(line)
        raise ValueError

    def variable(self, quoted: bool) -> None:
        array, match = ARRAY.match(self.text, self.at), VARIABLE.match(self.text, self.at)
        value = self.memory.known.get(match[1] or match[2]) if match and not quoted else None
        if value and len(value.split()) > 1:
            self.budget.split = True
            quoted = self.budget.whole
        if array or match or not self.text.startswith("${", self.at):
            super().variable(quoted)
            return
        start, open_marks = self.at, ["}"]
        self.at += 2
        while open_marks:
            self.budget.spend(1)
            two, letter = self.text[self.at : self.at + 2], self.text[self.at]
            if letter == "\\":
                self.at += 1
            elif letter == open_marks[-1]:
                open_marks.pop()
            elif letter == "'" and not quoted and '"' not in open_marks:
                self.at = self.text.index("'", self.at + 1)
            elif two in CLOSES:
                open_marks.append(CLOSES[two])
                self.at += 1
            elif letter in CLOSES and (letter != "(" or open_marks[-1] == ")"):
                open_marks.append(CLOSES[letter])
            self.at += 1
        self.add("$@" if self.text[start + 2] in "0123456789@*" else UNKNOWN)

    def expands(self, quoted: bool) -> bool:
        tried = ARITHMETIC.match(self.text, self.at) or REACH.match(self.text, self.at)
        self.budget.spend(len(tried[0]) if tried else 1)
        return super().expands(quoted)

    def starts_alone(self) -> bool:
        at = self.began
        while at > 0:
            joins = self.text[at - 1] == "\n" and at - 1 != self.noted and self.escaped(at - 1)
            if not joins and self.text[at - 1] not in " \t":
                ends = self.text[at - 1] in ";|&" and not self.escaped(at - 1)
                return ends or self.text[at - 1] == "\n"
            at -= 1 + joins
        return at == 0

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
        if inner := after_a_condition(words):
            self.budget.spend(len(words))
            self.command(inner)


def nested_refusal(command: str) -> str:
    budget = Budget()
    found = refusal(command, budget)
    if budget.split and not found:
        budget.whole = True
        found = refusal(command, budget)
    return found


def refusal(command: str, budget: Budget) -> str:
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
