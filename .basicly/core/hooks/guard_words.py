from __future__ import annotations

import re

from guard_shell import SHELL_RUNNERS, runner_inner

KEYWORDS = frozenset({
    *("do", "then", "else", "elif", "if", "while", "until", "!", "time"),
    *("export", "local", "readonly", "declare", "typeset"),
})
EVALUATORS = frozenset({"eval", "iex", "invoke-expression"})
SUDO_VALUE_FLAGS = frozenset({"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r", "-t"})
ASSIGNMENT = re.compile(r"([A-Za-z_]\w*)=(.*)", re.DOTALL)
POWERSHELL_ASSIGNMENT = re.compile(r"\$([A-Za-z_]\w*)=(.*)", re.DOTALL)
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
EXPANSION = re.compile(r"\$\{[^}]*\}")
ARITHMETIC = re.compile(r"\$?\(\((?:(?!\bapi\b)[^\n])*?\)\)")
HEREDOC = re.compile(r"<<-?[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|(\\?)([^\s'\"<>|;&()]+))")
REDIRECT = re.compile(r"&?[<>]{1,2}[&|]?")
UNKNOWN = "$()"
TICK = chr(96)


def name_of(word: str) -> str:
    return re.split(r"[\\/]", word)[-1].lower().removesuffix(".exe")


def marked(words: list[str]) -> list[str]:
    for index, word in enumerate(words):
        mark = ""
        if word == "-I":
            mark = "".join(words[index + 1 : index + 2])
        elif word.startswith("-I"):
            mark = word[2:]
        elif word.startswith("--replace") or word == "-i":
            mark = word.partition("=")[2] or "{}"
        if mark:
            rest = [later.replace(mark, UNKNOWN) for later in words[index + 1 :]]
            return [*words[: index + 1], *rest]
    return words


def without_sudo(words: list[str]) -> list[str]:
    rest = words[1:]
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in SUDO_VALUE_FLAGS else rest[1:]
    return rest


class Reader:
    def __init__(self, text: str, parent: Reader | None = None, escape: str = "\\") -> None:
        self.text = text.replace("\r\n", "\n")
        self.escape = escape
        self.at = 0
        self.is_child = parent is not None
        self.found: list[list[str]] = parent.found if parent else []
        self.known: dict[str, str | None] = parent.known if parent else {}
        self.heads: list[str] = parent.heads if parent else []
        self.documents: list[tuple[str, bool]] = []
        self.strings: list[str] = []
        self.words: list[str] = []
        self.word: str | None = None
        self.bare = True
        self.dropping = ""

    def add(self, text: str, bare: bool = False) -> None:
        self.word = (self.word or "") + text
        self.bare = self.bare and bare

    def end_word(self) -> None:
        word, bare = self.word, self.bare
        self.word, self.bare = None, True
        if word is None:
            return
        if self.dropping:
            if self.dropping == "<<<":
                self.strings.append(word)
            self.dropping = ""
        elif bare and word in {"{", "}"}:
            self.end_command()
        else:
            self.words.append(word)

    def end_command(self) -> None:
        self.end_word()
        self.dropping = ""
        words, self.words = self.words, []
        if words:
            self.command(words)

    def learn(self, name: str, value: str | None) -> None:
        self.known[name] = value if self.known.get(name, value) == value else None

    def after_assignments(self, words: list[str]) -> list[str]:
        if joined := POWERSHELL_ASSIGNMENT.fullmatch(words[0]) if words else None:
            words = ["$" + joined[1], "=", *([joined[2]] if joined[2] else []), *words[1:]]
        if len(words) > 1 and words[0].startswith("$") and words[1] == "=":
            if len(words) == 3:
                self.learn(words[0][1:], words[2])
            return words[2:]
        index = 0
        pairs = [ASSIGNMENT.fullmatch(word) for word in words]
        while index < len(pairs) and pairs[index]:
            index += 1
        for pair in pairs if index == len(pairs) else []:
            if pair:
                self.learn(pair[1], pair[2])
        return words[index:]

    def command(self, words: list[str]) -> None:
        while words and words[0] in KEYWORDS:
            words = words[1:]
        words = self.after_assignments(words)
        if not words:
            return
        if words[0] in {"for", "read"}:
            for name in words[1:2] if words[0] == "for" else words[1:]:
                self.known[name] = None
        self.found.append(words)
        name = name_of(words[0])
        self.heads.append(name)
        if name == "sudo":
            self.command(without_sudo(words))
        elif name in EVALUATORS:
            Reader(" ".join(words[1:]), self, self.escape).read()
        elif inner := runner_inner(marked(words) if name == "xargs" else words):
            Reader(inner, self).read()

    def nested(self, stop: str) -> None:
        held = (self.words, self.word, self.bare, self.dropping)
        self.words, self.word, self.bare, self.dropping = [], None, True, ""
        self.read_until(stop)
        self.words, self.word, self.bare, self.dropping = held
        self.add(UNKNOWN)

    def variable(self, quoted: bool) -> None:
        match = VARIABLE.match(self.text, self.at)
        if match is None:
            other = EXPANSION.match(self.text, self.at)
            self.at = other.end() if other else self.at + 1
            self.add(UNKNOWN if other else "$")
            return
        self.at = match.end()
        name = match[1] or match[2]
        value = self.known.get(name)
        if value is None or quoted:
            self.add("$" + name if value is None else value)
            return
        for index, piece in enumerate(value.split()):
            if index:
                self.end_word()
            self.add(piece)

    def expands(self, quoted: bool) -> bool:
        letter = self.text[self.at]
        arithmetic = ARITHMETIC.match(self.text, self.at)
        if arithmetic and (letter == "$" or not quoted):
            self.at = arithmetic.end()
            self.add(UNKNOWN)
        elif self.text.startswith("$(", self.at):
            self.at += 2
            self.nested(")")
        elif letter == TICK and self.escape != TICK:
            self.at += 1
            self.nested(TICK)
        elif letter == "$":
            self.variable(quoted)
        else:
            return False
        return True

    def quoted(self, stop: str) -> None:
        self.add("")
        while self.at < len(self.text):
            letter = self.text[self.at]
            if letter == stop:
                self.at += 1
                return
            if letter == self.escape:
                after = self.text[self.at + 1 : self.at + 2]
                self.at += 2
                if after != "\n":
                    self.add(after if after in {'"', "$", TICK, "\\"} else letter + after)
            elif not self.expands(True):
                self.add(letter)
                self.at += 1

    def document(self, tag: str) -> str:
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

    def end_line(self) -> None:
        runs = not SHELL_RUNNERS.isdisjoint(self.heads)
        documents, self.documents = self.documents, []
        strings, self.strings = self.strings, []
        if not self.is_child:
            self.heads.clear()
        for text in strings if runs else []:
            Reader(text, self).read()
        for tag, literal in documents:
            body = Reader(self.document(tag), self)
            if runs:
                body.read()
            elif not literal:
                body.quoted("")

    def redirects(self) -> bool:
        document = HEREDOC.match(self.text, self.at)
        operator = REDIRECT.match(self.text, self.at)
        if operator is None:
            return False
        if self.bare and self.word and self.word.isdigit():
            self.word = None
        self.end_word()
        if document:
            tag = document[1] or document[2] or document[4] or ""
            self.documents.append((tag, not document[4] or bool(document[3])))
            self.at = document.end()
            return True
        self.dropping = "<<<" if self.text.startswith("<<<", self.at) else operator[0]
        self.at += max(len(self.dropping), len(operator[0]))
        return True

    def separates(self, letter: str) -> bool:
        if letter in " \t":
            self.end_word()
        elif letter in ";|&)\n":
            self.end_command()
        elif letter != "(":
            return False
        self.at += 1
        if letter == "\n":
            self.end_line()
        elif letter == "(" and self.word and self.word.endswith("="):
            self.nested(")")
        elif letter == "(":
            self.end_command()
            self.read_until(")")
        return True

    def read_until(self, stop: str) -> None:
        while self.at < len(self.text):
            letter = self.text[self.at]
            if letter == stop:
                self.at += 1
                break
            if letter == self.escape:
                after = self.text[self.at + 1 : self.at + 2]
                self.at += 2
                if after != "\n":
                    self.add(after)
            elif letter == "'":
                end = self.text.find("'", self.at + 1)
                end = len(self.text) if end < 0 else end
                self.add(self.text[self.at + 1 : end])
                self.at = end + 1
            elif letter == '"':
                self.at += 1
                self.quoted('"')
            elif letter == "#" and self.word is None:
                end = self.text.find("\n", self.at)
                self.at = len(self.text) if end < 0 else end
            elif self.text.startswith(("<(", ">("), self.at):
                self.at += 2
                self.nested(")")
            elif not (self.expands(False) or self.redirects() or self.separates(letter)):
                self.add(letter, True)
                self.at += 1
        self.end_command()

    def read(self) -> list[list[str]]:
        self.read_until("")
        self.end_line()
        return self.found


def simple_commands(command: str, powershell: bool = False) -> list[list[str]]:
    return Reader(command, escape=TICK if powershell else "\\").read()
