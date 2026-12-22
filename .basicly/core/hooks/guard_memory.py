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


BLOCK_LOOPS = frozenset({"for", "foreach", "foreach-object", "%"})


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

    def enter(self, words: list[str], in_blocks: bool) -> None:
        name = words[0].lower()
        if not in_blocks:
            if name == "for":
                items = visible(words[3:]) if words[2:3] == ["in"] else None
                self.open_loop(Loop("".join(words[1:2]), items, words[2:3] != ["in"]))
            elif name == "read" and self.loops and self.loops[-1].spins:
                self.loops[-1].name = words[-1]
        elif name in BLOCK_LOOPS:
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
            self.close_loop()
