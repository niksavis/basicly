from __future__ import annotations

import re
import time
from collections import Counter
from typing import Any

from guard_git import (
    DG_ADVICE,
    DG_FORCE_ADVICE,
    DG_RULES,
    DG_STASH_ADVICE,
    dg_command,
    dg_discarding,
    dg_discards,
    dg_forces,
    dg_git_words,
)
from guard_memory import Memory
from guard_shell import BLOCK_EXIT_CODE, flat, refuse, strip_heredocs
from guard_words import Reader
from guard_wrappers import name_of

WORTH = re.compile("|".join(["push", *DG_RULES]))
COMMENT = re.compile(r"('[^']*'|\"(?:\\.|[^\"\\])*\"|\\.)|(?:(?<=[\s;|&()])|^)#[^\n]*", re.DOTALL)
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

    def spend(self, letters: int) -> None:
        self.letters -= letters
        if self.letters < 0 or time.monotonic() > self.end:
            raise RuntimeError


class BoundedReader(Reader):
    def __init__(self, text: str, memory: Memory, escape: str, budget: Budget) -> None:
        super().__init__(text, memory, escape)
        self.budget = budget

    def child(self, text: str, escape: str = "\\") -> Reader:
        self.budget.spend(len(text))
        return BoundedReader(text, self.memory, escape, self.budget)

    def add(self, text: str, bare: bool = False) -> None:
        self.budget.spend(len(text) + 1)
        super().add(text, bare)

    def expands(self, quoted: bool) -> bool:
        opens = self.text.startswith(("((", "$(("), self.at)
        self.budget.spend(len(self.text) - self.at if opens else 1)
        return super().expands(quoted)


def approved(command: str) -> Counter[str]:
    joined = command.replace("\\\n", "")
    if "BASICLY_APPROVAL=" not in flat(joined):
        return Counter()
    text = COMMENT.sub(lambda match: match[1] or "", strip_heredocs(joined))
    return Counter(words[0] for _shown, approval, words in dg_discarding(text) if approval)


def nested_refusal(command: str) -> str:
    memory = BoundedReader(command, Memory(), "\\", Budget()).read()
    found = [found.words for found in memory.commands if name_of(found.words[0]) == "git"]
    read = [(" ".join(words)[:200], dg_git_words(words)) for words in found]
    if forced := [shown for shown, words in read if dg_forces(words)]:
        return f"discard-guard: refusing {forced[0]!r}: {DG_FORCE_ADVICE}"
    discards = [(shown, words[0]) for shown, words in read if dg_discards(words)]
    if not discards:
        return ""
    alone, asked = approved(command), Counter(name for _shown, name in discards)
    if asked <= alone:
        return ""
    shown, name = [found for found in discards if asked[found[1]] > alone[found[1]]][-1]
    advice = DG_STASH_ADVICE if name == "stash" else DG_ADVICE
    return f"discard-guard: refusing {shown!r}: {advice}{ALONE}"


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
