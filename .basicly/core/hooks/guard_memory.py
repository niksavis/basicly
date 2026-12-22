from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field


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
    inner: list[list[str]] = field(default_factory=list)


@dataclass
class Command:
    words: list[str]
    loops: tuple[Loop, ...] = ()
    targets: list[str] = field(default_factory=list)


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

    def learn(self, name: str, value: str | None) -> None:
        self.known[name] = value if self.known.get(name, value) == value else None

    def record(self, words: list[str]) -> None:
        self.commands.append(Command(words, tuple(self.loops)))
        self.note(words)

    def note(self, words: list[str]) -> None:
        for loop in self.loops:
            loop.inner.append(words)

    def open_loop(self, loop: Loop) -> None:
        self.loops.append(loop)
        self.every_loop.append(loop)

    def close_loop(self) -> None:
        if self.loops:
            self.loops.pop()

    def open_block(self) -> None:
        self.blocks.append(self.pending is not None)
        if self.pending is not None:
            self.open_loop(self.pending)
        self.pending = None

    def close_block(self) -> None:
        if self.blocks and self.blocks.pop():
            self.close_loop()
