from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from guard_memory import Document, Memory

ASSIGNMENT = re.compile(r"([A-Za-z_]\w*)=(.*)", re.DOTALL)
POWERSHELL_ASSIGNMENT = re.compile(r"\$([A-Za-z_]\w*)=(.*)", re.DOTALL)
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
ARRAY = re.compile(r"\$\{(\w+)\[[@*]\]\}")
EXPANSION = re.compile(r"\$\{[^}]*\}")
QUOTED_EXPANSION = re.compile(r"\$\{(?:[^}'\"\\]|\\.|'[^']*'|\"[^\"]*\")*\}", re.DOTALL)
ARITHMETIC = re.compile(
    r"\$?\(\((?:(?![A-Za-z_]\w*[ \t]+-?[A-Za-z_./])[\w\s$+*/%<>=!&|^~?:;,()\[\]{}#.-])*?\)\)"
)
ESCAPED_QUOTE = re.compile(r"\$'((?:[^'\\]|\\.)*)'?", re.DOTALL)
HEREDOC = re.compile(r"<<-?[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|(\\?)([^\s'\"<>|;&()]+))")
HERE_STRING = re.compile(r"@(['\"])[ \t]*\n(.*?)\n\1@", re.DOTALL)
BLOCK_COMMENT = re.compile(r"<#.*?(?:#>|\Z)", re.DOTALL)
REDIRECT = re.compile(r"&?[<>]{1,2}[&|]?")
TICK = chr(96)


class Cursor:
    def __init__(self, text: str, memory: Memory, escape: str = "\\") -> None:
        self.text = text.replace("\r\n", "\n")
        self.memory = memory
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
        self.word = (self.word or "") + text
        self.bare = self.bare and bare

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
