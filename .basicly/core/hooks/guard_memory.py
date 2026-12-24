from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field

STEPS = 500_000
SHORTER = "Split it into several commands, or give a long text from a file."


class TooMuchTextError(RuntimeError):
    pass


@dataclass
class Budget:
    left: float = math.inf

    def spend(self, steps: int) -> None:
        self.left -= steps
        if self.left < 0:
            raise TooMuchTextError("the text takes too long to read")


@dataclass
class Document:
    tag: str
    literal: bool
    text: str | None = None
    targets: list[str] = field(default_factory=list)
    runs: bool = False
    program: bool = False
    printed: bool = False


@dataclass
class Loop:
    name: str = ""
    items: list[str] | None = None
    spins: bool = False
    tests_last: bool = False
    inner: list[list[str]] = field(default_factory=list)


@dataclass
class Command:
    words: list[str]
    loops: tuple[Loop, ...] = ()
    targets: list[str] = field(default_factory=list)
    scope: tuple[int, ...] = ()
    computed: bool = False
    assigned: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)


KEYWORDS = frozenset({
    *("do", "then", "else", "elif", "if", "while", "until", "!"),
    *("export", "local", "readonly", "declare", "typeset"),
})
BLOCK_LOOPS = frozenset({"for", "foreach", "foreach-object", "%"})
BLOCK_WORDS = frozenset({
    *("%", "?", "foreach-object", "where-object", "else", "try", "catch", "finally", "do"),
    *("begin", "process", "end"),
})


def visible(items: Sequence[str]) -> list[str] | None:
    hidden = any(mark in item for item in items for mark in "$*?[{")
    return None if hidden or not items else list(items)


@dataclass
class Memory:
    commands: list[Command] = field(default_factory=list)
    known: dict[str, str | None] = field(default_factory=dict)
    arrays: dict[str, list[str]] = field(default_factory=dict)
    heads: list[str] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    written: set[str] = field(default_factory=set)
    started: set[str] = field(default_factory=set)
    loops: list[Loop] = field(default_factory=list)
    every_loop: list[Loop] = field(default_factory=list)
    pending: Loop | None = None
    blocks: list[bool] = field(default_factory=list)
    scope: tuple[int, ...] = ()
    scopes: int = 0
    computed: bool = False
    after_do: bool = False
    unclosed: bool = False
    echoed: dict[str, str] = field(default_factory=dict)
    budget: Budget = field(default_factory=Budget)
    plain: bool = False
    skipped: bool = False
    again: Memory | None = None

    @property
    def readings(self) -> list[Memory]:
        return [self, self.again] if self.again else [self]

    @property
    def every(self) -> list[Command]:
        return [command for reading in self.readings for command in reading.commands]

    def filled(self, read: Callable[[Memory], object]) -> Memory:
        loops = list(self.loops)
        read(self)
        if self.skipped:
            self.again = Memory(loops=loops, budget=self.budget, plain=True)
            read(self.again)
        return self

    @contextmanager
    def apart(self, really: bool = True) -> Iterator[None]:
        held = self.scope
        self.scopes += 1
        self.scope = (*held, self.scopes) if really else held
        yield
        self.scope = held

    def learn(self, name: str, value: str | None) -> None:
        self.known[name] = value if self.known.get(name, value) == value else None

    def record(self, words: list[str], assigned: Sequence[str] = ()) -> None:
        self.budget.spend(len(words) + len(self.scope))
        found = Command(words, tuple(self.loops), scope=self.scope, computed=self.computed)
        found.assigned = list(assigned)
        self.commands.append(found)
        self.note(words)

    def note(self, words: list[str]) -> None:
        self.budget.spend(len(self.loops) + 1)
        for loop in self.loops:
            loop.inner.append(words)

    def open_loop(self, loop: Loop) -> None:
        self.loops.append(loop)
        self.every_loop.append(loop)

    def close_loop(self) -> None:
        if self.loops:
            self.loops.pop()

    def enter(self, words: list[str], in_blocks: bool) -> None:
        name = words[0].lower()
        if not in_blocks:
            if name == "for":
                items = visible(words[3:]) if words[2:3] == ["in"] else None
                self.open_loop(Loop("".join(words[1:2]), items, words[2:3] != ["in"]))
            elif name == "read" and self.loops and self.loops[-1].spins:
                self.loops[-1].name = words[-1]
        elif name in BLOCK_LOOPS and (len(words) == 1 or words[-1].startswith("-")):
            self.pending = Loop("_" if name in {"%", "foreach-object"} else "")
        elif self.pending and words[1:2] == ["in"]:
            self.pending.name = words[0].lstrip("$")
            listed = [item for word in words[2:] for item in word.split(",") if item]
            self.pending.items = None if ".." in "".join(listed) else visible(listed)

    def open_block(self) -> None:
        self.blocks.append(self.pending is not None)
        if self.pending is not None:
            self.open_loop(self.pending)
        self.pending = None

    def close_block(self) -> None:
        if self.blocks and self.blocks.pop():
            self.after_do = self.loops[-1].tests_last if self.loops else False
            self.close_loop()
