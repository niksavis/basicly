from __future__ import annotations

import re
import shlex
from collections.abc import Iterator
from functools import lru_cache
from itertools import chain, pairwise, product
from typing import TYPE_CHECKING, NamedTuple

from guard_memory import STEPS, Budget, Memory, TooMuchTextError
from guard_shell import (
    SHELL_RUNNERS,
    segment_tokens,
    split_pipeline_segments,
    strip_heredocs,
)
from guard_words import Reader, read_within
from guard_wrappers import FINDERS, UNKNOWN, after_flags, name_of, unwrapped

if TYPE_CHECKING:
    from guard_memory import Command

ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
PRINTS = frozenset({
    *("echo", "printf", "print", "say", "logger", "notify-send", "ls", "cat", "mkdir", "touch"),
    *("rg", "ripgrep", "grep", "egrep", "fgrep", "zgrep", "ag", "ack", "which", "type", "man"),
    *("whereis", "whatis", "apropos", "tldr", "test", "[", "[[", "for", "select", "case"),
    *("function", "alias", "export", "read", "cd"),
})
TEXTERS = frozenset({
    *("echo", "printf", "print", "say", "logger", "man"),
    *("rg", "ripgrep", "grep", "egrep", "fgrep", "zgrep", "ag", "ack"),
})
TESTS = frozenset({"[[", "for", UNKNOWN})
SENDERS = frozenset({"ssh", "wsl"})
TAKERS = frozenset({"cmd", "sg", "npx", "npm"})
TEXT_FLAGS = frozenset({"-c", "/c", "--call"})
NAMED = re.compile(r"\$\{?(\w+)")
DEPTH = 4
TRIES = 4


class Position(NamedTuple):
    words: list[str]
    assigned: list[str]
    shown: str
    added: bool = True


def segment_positions(command: str) -> list[Position]:
    found = []
    for segment in split_pipeline_segments(strip_heredocs(command)):
        tokens = segment_tokens(segment)
        index = 0
        while index < len(tokens) and ASSIGNMENT.match(tokens[index]):
            index += 1
        found.append(Position(tokens[index:], tokens[:index], segment.strip(), False))
    return found


def git_texts(words: list[str]) -> list[str]:
    found = [word.partition("=!")[2] for word in words if re.match(r"(?i)alias\.[^=]+=!", word)]
    if "submodule" in words and "foreach" in words:
        found.append(" ".join(after_flags(words[words.index("foreach") :], frozenset())))
    if "bisect" in words and "run" in words:
        found.append(shlex.join(words[words.index("run") + 1 :]))
    for word, after in zip(words, [*words[1:], ""], strict=True) if "rebase" in words else []:
        found += [after] if word in {"-x", "--exec"} else []
        found += [word.partition("=")[2]] if word.startswith("--exec=") else []
    return found


def behind(words: list[str]) -> Iterator[list[str] | str]:
    name = name_of(words[0])
    if name == "git":
        yield from git_texts(words)
    for index, (word, after) in enumerate(pairwise(words)) if name in TESTS else []:
        if word in {"]]", UNKNOWN} and after == "do":
            yield shlex.join(words[index + 2 :])
    if name == "git" or name in PRINTS | FINDERS:
        return
    ends = [index for index, word in enumerate(words) if index and name_of(word) in TEXTERS]
    words = words[: ends[0]] if ends else words
    for word, after in pairwise(words[1:]) if name in TAKERS else []:
        if word.lower() in TEXT_FLAGS:
            yield after
    yield from (word for word in words[1:] if name in SENDERS and " " in word)
    shells = [index for index, word in enumerate(words) if index and name_of(word) in SHELL_RUNNERS]
    for index in shells[:TRIES] if name not in {"eval", *SHELL_RUNNERS} else []:
        yield shlex.join(words[index:])
    for index, word in enumerate(words):
        if index and name_of(word) == "git":
            yield words[index:]


def variants(command: Command) -> Iterator[list[str]]:
    used = set(NAMED.findall(" ".join(command.words)))
    loops = [loop for loop in command.loops if loop.items and loop.name in used]
    marks = [(f"${{{loop.name}}}", re.compile(rf"\${re.escape(loop.name)}\b")) for loop in loops]
    for items in product(*(loop.items or [] for loop in loops)):
        words = command.words
        for (whole, mark), item in zip(marks, items, strict=True):
            found = []
            for word in words:
                filled = mark.sub(lambda _, item=item: item, word.replace(whole, item))
                found += filled.split() if mark.search(word) else [filled]
            words = found
        if words:
            yield words


def read_positions(memory: Memory, depth: int = DEPTH) -> Iterator[Position]:
    budget = memory.budget
    for command in memory.every:
        budget.spend(len(command.loops))
        for words in variants(command):
            budget.spend(sum(map(len, words)) + len(words))
            shown = " ".join(words)[:200]
            yield Position(words, command.assigned, shown)
            filled = unwrapped(words) if words is not command.words else []
            for inner in chain(behind(words), filled):
                budget.spend(len(inner))
                if isinstance(inner, list):
                    yield Position(inner, [], shown)
                elif depth:
                    held = Memory(budget=budget)
                    held.filled(lambda one, inner=inner: Reader(inner, one).read())
                    yield from read_positions(held, depth - 1)


@lru_cache(maxsize=2)
def positions(command: str) -> tuple[list[Position], bool, bool]:
    memory, cut = read_within(command)
    memory.budget = Budget(STEPS)
    found = segment_positions(command)
    try:
        found.extend(read_positions(memory))
    except TooMuchTextError, RecursionError:
        cut = True
    return [position for position in found if position.words], memory.unclosed, cut
