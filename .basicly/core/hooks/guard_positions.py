from __future__ import annotations

import re
import shlex
from collections.abc import Iterator
from itertools import pairwise
from typing import TYPE_CHECKING, NamedTuple

from guard_shell import (
    RUNNER_VALUE_FLAGS,
    SHELL_RUNNERS,
    segment_tokens,
    split_pipeline_segments,
    strip_heredocs,
)
from guard_words import read_commands
from guard_wrappers import FINDERS, PREFIXES, PYTHON, after_flags, name_of

if TYPE_CHECKING:
    from guard_memory import Command, Memory

ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
RUNNERS = SHELL_RUNNERS | frozenset(RUNNER_VALUE_FLAGS) | frozenset(PREFIXES) | {"eval"}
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
SENDERS = frozenset({"ssh", "tmux", "screen", "wsl"})
TEXT_FLAGS = frozenset({"-c", "/c", "--command"})
DEPTH = 4
VARIANTS = 32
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


def behind(words: list[str]) -> list[list[str] | str]:
    name = name_of(words[0])
    if name == "git":
        return list(git_texts(words))
    if name in PRINTS | FINDERS:
        return []
    ends = [index for index, word in enumerate(words) if index and name_of(word) in TEXTERS]
    words = words[: ends[0]] if ends else words
    found: list[list[str] | str] = []
    flagged = name not in SHELL_RUNNERS and not PYTHON.fullmatch(name)
    for word, after in pairwise(words[1:]):
        found += [after] if flagged and word.lower() in TEXT_FLAGS and " " in after else []
    found += [word for word in words[1:] if name in SENDERS and " " in word]
    later = [index for index, word in enumerate(words) if index and name_of(word) in RUNNERS]
    found += [shlex.join(words[index:]) for index in later[:TRIES] if name not in RUNNERS]
    return [*found, *(words[at:] for at, word in enumerate(words) if at and name_of(word) == "git")]


def variants(command: Command) -> list[list[str]]:
    found = [command.words]
    for loop in command.loops:
        mark = re.compile(rf"\$\{{?{re.escape(loop.name)}\b\}}?") if loop.name else None
        if mark is None or not loop.items or not any(mark.search(word) for word in command.words):
            continue
        found = [
            [
                part
                for word in words
                for part in (
                    mark.sub(lambda _, item=item: item, word).split()
                    if mark.search(word)
                    else [word]
                )
            ]
            for words in found
            for item in loop.items
        ][:VARIANTS]
    return [words for words in found if words]


def read_positions(memory: Memory, depth: int = DEPTH) -> Iterator[Position]:
    for command in memory.commands:
        for words in variants(command):
            yield Position(words, command.assigned, " ".join(words)[:200])
            for inner in behind(words):
                if isinstance(inner, list):
                    yield Position(inner, [], " ".join(words)[:200])
                elif depth:
                    held = read_commands(inner)
                    yield from read_positions(held, depth - 1)
                    memory.unclosed = memory.unclosed or held.unclosed


def positions(command: str) -> tuple[list[Position], bool]:
    memory = read_commands(command)
    found = [*segment_positions(command), *read_positions(memory)]
    return [position for position in found if position.words], memory.unclosed
