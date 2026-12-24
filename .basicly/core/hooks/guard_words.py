from __future__ import annotations

import re
from collections.abc import Sequence
from functools import lru_cache

from guard_cursor import (
    ARRAY,
    BLOCK_COMMENT,
    DEFAULT,
    ESCAPED_QUOTE,
    EXPANSION,
    HERE_STRING,
    HEREDOC,
    PLAIN,
    PLAIN_QUOTED,
    QUOTED_EXPANSION,
    REDIRECT,
    TICK,
    VARIABLE,
    Cursor,
    decoded,
)
from guard_memory import (
    BLOCK_WORDS,
    KEYWORDS,
    STEPS,
    Budget,
    Command,
    Document,
    Loop,
    Memory,
    TooMuchTextError,
)
from guard_shell import SHELL_RUNNERS
from guard_wrappers import (
    EVALUATORS,
    POWERSHELLS,
    PYTHON,
    REPEATING,
    UNKNOWN,
    after_flags,
    folder_of,
    name_of,
    script_of,
    unwrapped,
)

PRINTERS = frozenset({"echo", "printf", "print"})
STATE = (
    *("words", "word", "bare", "dropping", "targets", "sources", "fresh", "piped", "collected"),
    "braces",
)


class Reader(Cursor):
    def end_word(self) -> None:
        word, bare = self.word, self.bare
        self.word, self.bare = None, True
        if word is None:
            return
        if self.dropping == "<<<":
            self.fresh.append(Document("", True, word))
        elif self.dropping:
            kept = ">" in self.dropping and self.dropping[0] != "2"
            self.targets += [word.removeprefix("./")] if kept else []
            self.sources += [word] if self.dropping == "<" else []
        elif bare and word in {"{", "}"}:
            self.end_command()
        else:
            closes = word == "done" and not self.words and self.collected is None
            if bare and closes and self.escape != TICK:
                self.memory.close_loop()
            if bare and word in {"case", "esac"} and self.starts():
                self.cases = self.cases + 1 if word == "case" else max(self.cases - 1, 0)
            if bare and self.tested(word):
                self.end_command()
            self.words.append(word)
        self.dropping = ""

    def starts(self) -> bool:
        shell = self.escape != TICK and self.collected is None
        return shell and all(word in KEYWORDS for word in self.words)

    def closes(self, stop: str) -> bool:
        ends = self.word == "esac" and self.bare and self.starts()
        if stop != ")" or not self.cases or self.memory.plain or (self.cases == 1 and ends):
            return True
        self.memory.skipped = True
        return False

    def print_text(self, command: Command, targets: list[str], piped: bool) -> list[Document]:
        if name_of(command.words[0]) not in PRINTERS or self.escape == TICK:
            return []
        text = " ".join(after_flags(command.words, frozenset())).replace("\\n", "\n")
        for target in targets:
            self.memory.echoed[target] = f"{self.memory.echoed.get(target, '')}\n{text}"
        return [Document("", True, text)] if piped and text else []

    def end_command(self, piped: bool = False) -> None:
        self.end_word()
        words, targets, fresh, sources = self.words, self.targets, self.fresh, self.sources
        self.words, self.targets, self.fresh, self.sources = [], [], [], []
        self.dropping = ""
        if self.collected is not None:
            self.collected += words
            return
        before, recorded = len(self.memory.heads), len(self.memory.commands)
        self.command(words)
        heads = self.memory.heads[before:]
        targets += words[1:] if words[:1] == ["tee"] else []
        for command in self.memory.commands[recorded:]:
            command.targets = [*command.targets, *targets]
            command.sources = [*command.sources, *sources]
        for command in self.memory.commands[recorded : recorded + 1]:
            fresh = [*fresh, *self.print_text(command, targets, piped)]
        self.piped += fresh
        self.memory.budget.spend(len(self.piped) + len(targets))
        for document in self.piped:
            document.runs = document.runs or not SHELL_RUNNERS.isdisjoint(heads)
            document.program = document.program or any(PYTHON.fullmatch(head) for head in heads)
        for document in fresh:
            document.targets = targets
            document.printed = words == ["cat"] and not targets
        self.documents += fresh
        self.piped = self.piped if piped else []

    def start(self, script: str) -> None:
        name = script.removeprefix("./")
        self.memory.started.add(name)
        for held in (self.memory.files, self.memory.echoed):
            if text := held.pop(name, ""):
                with self.memory.apart():
                    self.child(text).read()

    def child(self, text: str, escape: str = "\\") -> Reader:
        return Reader(text, self.memory, escape)

    def command(self, words: list[str], given: Sequence[str] = ()) -> None:
        kept = self.after_keywords(words)
        words = self.after_assignments(kept)
        if not words:
            self.memory.note(["="]) if kept else None
            return
        if words[0] == "repeat" and self.escape != TICK:
            self.memory.open_loop(Loop())
            if len(words) > 2:
                self.command(words[2:])
                self.memory.close_loop()
            return
        if words[0] in {"for", "read"}:
            for name in words[1:2] if words[0] == "for" else words[1:]:
                self.memory.known[name] = None
        assigned = [*given, *kept[: len(kept) - len(words)]]
        self.memory.record(words, assigned)
        self.memory.enter(words, self.escape == TICK)
        name = name_of(words[0])
        self.memory.heads.append(name)
        self.start(words[0])
        if name in SHELL_RUNNERS or name in {".", "source"}:
            self.start(script_of(words))
        same = name in POWERSHELLS or (name in EVALUATORS and self.escape == TICK)
        if name in REPEATING:
            self.memory.open_loop(Loop())
        folder = folder_of(words)
        with self.memory.apart(bool(folder) or name in SHELL_RUNNERS | POWERSHELLS | REPEATING):
            if folder:
                self.memory.record(["cd", folder])
            for inner in unwrapped(words):
                if isinstance(inner, str):
                    self.child(inner, TICK if same else "\\").read()
                else:
                    self.command(inner, assigned)
        if name in REPEATING:
            self.memory.close_loop()

    def nested(self, stop: str) -> None:
        held = [getattr(self, name) for name in STATE]
        self.clear()
        self.printed = None
        with self.memory.apart(self.escape != TICK):
            self.read_until(stop)
        for name, value in zip(STATE, held, strict=True):
            setattr(self, name, value)
        self.add(UNKNOWN if self.printed is None else self.printed)

    def array(self) -> None:
        name, adds = (self.word or "").rstrip("+="), (self.word or "").endswith("+=")
        held = [getattr(self, state) for state in STATE]
        self.clear()
        self.collected = values = []
        self.read_until(")")
        for state, value in zip(STATE, held, strict=True):
            setattr(self, state, value)
        self.word = None
        self.memory.arrays[name] = [*(self.memory.arrays.get(name, []) if adds else []), *values]

    def pieces(self, values: list[str]) -> None:
        for index, value in enumerate(values):
            if index:
                self.end_word()
            self.add(value)

    def variable(self, quoted: bool) -> None:
        if array := ARRAY.match(self.text, self.at):
            self.at = array.end()
            self.pieces(self.memory.arrays.get(array[1], [UNKNOWN]))
            return
        match = VARIABLE.match(self.text, self.at)
        if match is None:
            braced = self.text.startswith("${", self.at)
            shapes = (EXPANSION,) if quoted else (QUOTED_EXPANSION, EXPANSION)
            other = self.near(*shapes) if braced else None
            self.at = other.end() if other else self.at + 1
            argument = other and re.match(r"\$\{[\d@*]", other[0])
            if other and self.escape != TICK and ("$(" in other[0] or TICK in other[0]):
                self.child(other[0][2:].removesuffix("}")).quoted("")
            default = other and DEFAULT.fullmatch(other[0])
            self.add(default[1] if default else "$@" if argument else UNKNOWN if other else "$")
            return
        self.at = match.end()
        name = match[1] or match[2]
        value = self.memory.known.get(name)
        if value is None:
            self.memory.budget.spend(len(self.memory.loops))
            looped = quoted and any(loop.name == name for loop in self.memory.loops)
            self.add(f"${{{name}}}" if looped else "$" + name)
        elif quoted:
            self.add(value)
        else:
            self.pieces(value.split())

    def expands(self, quoted: bool) -> bool:
        letter = self.text[self.at]
        opens = self.text.startswith(("$((",) if quoted else ("$((", "(("), self.at)
        if end := self.arithmetic() if opens else 0:
            self.at = end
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
            elif run := PLAIN_QUOTED.match(self.text, self.at):
                self.add(run[0])
                self.at = run.end()
            elif not self.expands(True):
                self.add(letter)
                self.at += 1
        self.memory.unclosed = self.memory.unclosed or bool(stop)

    def end_line(self) -> None:
        documents, self.documents = self.documents, []
        for document in documents:
            text = self.body(document.tag) if document.text is None else document.text
            if document.program:
                self.memory.record(["python", "-c", text])
            elif document.runs or not self.memory.started.isdisjoint(document.targets):
                with self.memory.apart():
                    self.child(text).read()
            elif not document.literal:
                self.child(text).quoted("")
            self.memory.files.update(dict.fromkeys(document.targets, text))
            self.memory.written.update(document.targets)
            self.printed = text if document.printed else self.printed

    def redirects(self) -> bool:
        document = HEREDOC.match(self.text, self.at)
        operator = REDIRECT.match(self.text, self.at)
        if operator is None:
            return False
        errors = self.bare and self.word == "2"
        if self.bare and self.word and self.word.isdigit():
            self.word = None
        self.end_word()
        if document:
            tag = document[1] or document[2] or document[4] or ""
            self.fresh.append(Document(tag, not document[4] or bool(document[3])))
            self.at = document.end()
            return True
        self.dropping = "<<<" if self.text.startswith("<<<", self.at) else operator[0]
        self.at += max(len(self.dropping), len(operator[0]))
        self.dropping = "2" * errors + self.dropping
        return True

    def separates(self, letter: str) -> bool:
        if letter in " \t":
            self.end_word()
        elif letter in ";|&)\n":
            self.end_command(letter == "|" and not self.text.startswith("||", self.at))
        elif letter != "(":
            return False
        self.at += 1
        if letter == "\n":
            self.end_line()
        elif letter == "(" and self.word and self.word.endswith("="):
            self.nested(")") if self.escape == TICK else self.array()
        elif letter == "(":
            self.end_command()
            with self.memory.apart(self.escape != TICK):
                self.read_until(")")
        return True

    def powershell(self, letter: str) -> bool:
        if self.escape != TICK:
            return False
        if comment := BLOCK_COMMENT.match(self.text, self.at):
            self.at = comment.end()
            return True
        if self.text.startswith(("@'", '@"'), self.at):
            self.memory.budget.spend(len(self.text) - self.at >> 4)
        if string := HERE_STRING.match(self.text, self.at):
            self.at = string.end()
            self.add(string[2])
            if string[1] == '"':
                self.child(string[2], TICK).quoted("")
            return True
        opens = self.bare and (self.word is None or self.word.lower() in BLOCK_WORDS)
        if letter == "{" and not opens:
            self.braces += 1
        elif letter == "}" and self.braces:
            self.braces -= 1
        elif letter in "{}":
            self.end_command()
            if letter == "{":
                self.memory.open_block()
            else:
                self.memory.close_block()
            self.at += 1
            return True
        return False

    def plain_quote(self, letter: str) -> bool:
        if letter == "'":
            end = self.text.find("'", self.at + 1)
            self.memory.unclosed = self.memory.unclosed or end < 0
            end = len(self.text) if end < 0 else end
            self.add(self.text[self.at + 1 : end])
            self.at = end + 1
        elif letter == '"':
            self.at += 1
            self.quoted('"')
        elif self.escape != TICK and self.text.startswith('$"', self.at):
            self.at += 1
        elif match := ESCAPED_QUOTE.match(self.text, self.at) if self.escape != TICK else None:
            self.at = match.end()
            self.add(decoded(match[1]))
        else:
            return False
        return True

    def read_until(self, stop: str) -> None:
        cases, self.cases = self.cases, 0
        while self.at < len(self.text):
            letter = self.text[self.at]
            if run := PLAIN.match(self.text, self.at):
                self.add(run[0], True)
                self.at = run.end()
                continue
            if letter == stop and self.closes(stop):
                self.at += 1
                break
            if letter == self.escape:
                after = self.text[self.at + 1 : self.at + 2]
                self.at += 2
                if after != "\n":
                    self.add(after)
            elif letter == "#" and self.word is None:
                self.comment(stop)
            elif self.text.startswith(("<(", ">("), self.at):
                self.at += 2
                self.nested(")")
            elif not (
                self.powershell(letter)
                or self.plain_quote(letter)
                or self.expands(False)
                or self.redirects()
                or self.separates(letter)
            ):
                self.add(letter, True)
                self.at += 1
        else:
            self.memory.unclosed = self.memory.unclosed or bool(stop)
        self.end_command()
        self.cases = cases

    def read(self) -> Memory:
        self.read_until("")
        self.end_line()
        return self.memory


def read_commands(command: str, powershell: bool = False) -> Memory:
    escape = TICK if powershell else "\\"
    memory = Memory(budget=Budget(STEPS))
    return memory.filled(lambda held: Reader(command, held, escape).read())


@lru_cache(maxsize=2)
def read_within(command: str, powershell: bool = False) -> tuple[Memory, bool]:
    escape = TICK if powershell else "\\"
    memory = Memory(budget=Budget(STEPS))
    try:
        memory.filled(lambda held: Reader(command, held, escape).read())
    except TooMuchTextError, RecursionError:
        return memory, True
    return memory, False


def simple_commands(command: str, powershell: bool = False) -> list[list[str]]:
    return [found.words for found in read_commands(command, powershell).every]
