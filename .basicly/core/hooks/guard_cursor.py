from __future__ import annotations

import re
from typing import TYPE_CHECKING

from guard_memory import KEYWORDS, Loop
from guard_wrappers import UNKNOWN

if TYPE_CHECKING:
    from guard_memory import Document, Memory

ASSIGNMENT = re.compile(r"([A-Za-z_]\w*)=(.*)", re.DOTALL)
POWERSHELL_ASSIGNMENT = re.compile(r"\$([A-Za-z_]\w*)=(.*)", re.DOTALL)
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
ARRAY = re.compile(r"\$\{(\w+)\[[@*]\]\}")
EXPANSION = re.compile(r"\$\{[^}]*\}")
DEFAULT = re.compile(r"\$\{\w+:?[-=]([\w./+-]+)\}")
QUOTED_EXPANSION = re.compile(r"\$\{(?:[^}'\"\\]|\\.|'[^']*'|\"[^\"]*\")*\}", re.DOTALL)
NUMBERS = re.compile(
    r"[A-Za-z_]\w*+(?![ \t]+-?[A-Za-z_./])|[0-9]\w*+|[\s$+*/%<>=!&|^~?:;,(\[\]{}#.-]++|\)"
)
ESCAPED_QUOTE = re.compile(r"\$'((?:[^'\\]|\\.)*)'?", re.DOTALL)
HEREDOC = re.compile(r"<<-?[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|(\\?)([^\s'\"<>|;&()]+))")
HERE_STRING = re.compile(r"@(['\"])[ \t]*\n(.*?)\n\1@", re.DOTALL)
BLOCK_COMMENT = re.compile(r"<#.*?(?:#>|\Z)", re.DOTALL)
REDIRECT = re.compile(r"&?[<>]{1,2}[&|]?")
PLAIN = re.compile(r"[\w./=:,%+-]+")
PLAIN_QUOTED = re.compile(r"[^\"\\$`]+")
CODE = re.compile(
    r"\\(?:x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})|([0-7]{1,3})|(.))", re.DOTALL
)
LETTERS = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "e": "\x1b"}
WINDOW = 2000
TICK = chr(96)


def _letter(code: re.Match[str]) -> str:
    if code[5]:
        return LETTERS.get(code[5], code[5])
    number = int(code[4], 8) & 255 if code[4] else int(code[1] or code[2] or code[3], 16)
    return "" if number > 0x10FFFF or 0xD800 <= number < 0xE000 else chr(number)


def decoded(text: str) -> str:
    return CODE.sub(_letter, text)


class Cursor:
    def __init__(self, text: str, memory: Memory, escape: str = "\\") -> None:
        self.text = text.replace("\r\n", "\n")
        self.memory = memory
        memory.budget.spend(len(text) + 1)
        self.escape = escape
        self.at = 0
        self.documents: list[Document] = []
        self.printed: str | None = None
        self.cases = 0
        self.clear()

    def clear(self) -> None:
        self.words: list[str] = []
        self.word: str | None = None
        self.bare = True
        self.dropping = ""
        self.targets: list[str] = []
        self.sources: list[str] = []
        self.fresh: list[Document] = []
        self.piped: list[Document] = []
        self.collected: list[str] | None = None
        self.braces = 0

    def add(self, text: str, bare: bool = False) -> None:
        held = self.word or ""
        self.memory.budget.spend(len(text) + 1 + (len(held) >> 10))
        self.word = held + text
        self.bare = self.bare and bare

    def near(self, *patterns: re.Pattern[str]) -> re.Match[str] | None:
        for pattern in patterns:
            if match := pattern.match(self.text, self.at, self.at + WINDOW):
                return match
            self.memory.budget.spend(min(WINDOW, len(self.text) - self.at))
        return None

    def arithmetic(self) -> int:
        at = self.text.index("((", self.at) + 2
        stop = self.at + WINDOW
        while not self.text.startswith("))", at):
            step = NUMBERS.match(self.text, at, stop)
            if step is None:
                return 0
            self.memory.budget.spend(step.end() - at)
            at = step.end()
        return at + 2

    def body(self, tag: str) -> str:
        lines = []
        while self.at < len(self.text):
            end = self.text.find("\n", self.at)
            end = len(self.text) if end < 0 else end
            line = self.text[self.at : end]
            self.at = end + 1
            if line.lstrip("\t") == tag:
                break
            lines.append(line)
        return "\n".join(lines)

    def comment(self, stop: str) -> None:
        ends = [self.text.find(mark, self.at) for mark in ("\n", stop if stop == TICK else "\n")]
        self.at = min([end for end in ends if end >= 0], default=len(self.text))

    def tested(self, word: str) -> bool:
        ends = self.words[-1:] in (["]]"], [UNKNOWN]) and self.collected is None
        return ends and word == "then" and self.words[0] in KEYWORDS

    def after_assignments(self, words: list[str]) -> list[str]:
        if joined := POWERSHELL_ASSIGNMENT.fullmatch(words[0]) if words else None:
            words = ["$" + joined[1], "=", *([joined[2]] if joined[2] else []), *words[1:]]
        if len(words) > 1 and words[0].startswith(("$", "[")) and words[1] in {"=", "+="}:
            if len(words) == 3:
                self.memory.learn(words[0].partition("$")[2], words[2])
            return words[2:]
        index = 0
        pairs = [ASSIGNMENT.fullmatch(word) for word in words]
        while index < len(pairs) and pairs[index]:
            index += 1
        for pair in pairs if index == len(pairs) else []:
            if pair:
                self.memory.learn(pair[1], pair[2])
        return words[index:]

    def after_keywords(self, words: list[str]) -> list[str]:
        memory = self.memory
        after_do, memory.after_do = memory.after_do, memory.after_do and not words
        if self.escape == TICK and [word.lower() for word in words] == ["do"]:
            memory.pending = Loop(spins=True, tests_last=True)
        index = 0
        while index < len(words) and (word := words[index].lower()) in KEYWORDS:
            index += 1
            if word in {"while", "until"} and not after_do:
                memory.pending = Loop(spins=True)
                if self.escape != TICK:
                    memory.open_loop(memory.pending)
                    memory.pending = None
        return words[index:]
