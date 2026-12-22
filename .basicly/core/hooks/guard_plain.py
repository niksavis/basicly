from __future__ import annotations

import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from guard_related import own_test
from guard_shell import strip_heredocs

PLAIN = re.compile(r"[A-Za-z0-9_ \t\n./:=,+'\"<>|;&-]*")
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
SEPARATOR = re.compile(r"[;&|<>\n]")
HEREDOC = re.compile(r"<<'[A-Za-z_]\w*'")
ERRORS = re.compile(r"(?<=[ \t])2>(?:&1|/dev/null)(?=[ \t\n;|]|$)")
ASKS = (["--help"], ["-h"], ["--version"], ["-V"])
HARMLESS = frozenset({"cat", "echo", "printf", "head", "tail", "grep", "rg", "ls", "wc", "mkdir"})
RUNS = (
    ("pytest",),
    ("uv", "run", "pytest"),
    ("python", "-m", "pytest"),
    ("python3", "-m", "pytest"),
    ("uv", "run", "python", "-m", "pytest"),
)

Asked = Callable[[list[str], frozenset[str]], str | None]


@dataclass
class Part:
    sure: bool
    words: list[str] = field(default_factory=list)
    written: list[str] = field(default_factory=list)


def plain_tokens(command: str) -> list[str] | None:
    text = ERRORS.sub("", HEREDOC.sub("", strip_heredocs(command)))
    bare = QUOTED.sub("", text)
    inside = any(SEPARATOR.search(quoted) for quoted in QUOTED.findall(text))
    if inside or "'" in bare or '"' in bare or not PLAIN.fullmatch(text):
        return None
    lexer = shlex.shlex(text.replace("\n", " ; "), posix=True, punctuation_chars=";&|<>")
    lexer.whitespace_split, lexer.commenters = True, ""
    return list(lexer)


def plain_parts(command: str) -> list[Part] | None:
    tokens = plain_tokens(command)
    parts, rest = [Part(True)], tokens or []
    while rest:
        token, *rest = rest
        if token in {";", "&&", "||", "|"}:
            parts.append(Part(token == ";"))
        elif token in {">", "<"} and rest and not SEPARATOR.search(rest[0]):
            target, *rest = rest
            parts[-1].written += [target] if token == ">" else []
        elif SEPARATOR.search(token):
            return None
        else:
            parts[-1].words.append(token)
    return None if tokens is None else [part for part in parts if part.words or part.written]


def arguments_of(words: list[str]) -> list[str] | None:
    for run in RUNS:
        if tuple(words[: len(run)]) == run:
            return words[len(run) :]
    return None


def grown(
    files: list[str], changed: frozenset[str], written: set[str], folder: Path
) -> frozenset[str]:
    known = changed | written
    own = {path for path in files if own_test(path, changed) and (folder / path).is_file()}
    return known | own if known | own >= {*files} else known


def lifted(
    command: str,
    folder: Path,
    changed: frozenset[str] | None,
    files_of: Callable[[list[str]], list[str]],
    asked: Asked,
) -> bool:
    parts = plain_parts(command) if folder.is_dir() else None
    written: set[str] = set()
    for part in parts or []:
        inside = [word.removeprefix(f"{folder.absolute()}/") for word in part.words]
        arguments = arguments_of(inside)
        if arguments is None and not (part.words and part.words[0] in HARMLESS):
            return False
        if arguments is not None and arguments not in ASKS:
            files = [path.removeprefix("./") for path in files_of(arguments)]
            if changed is None or asked(arguments, grown(files, changed, written, folder)):
                return False
        targets = [path.removeprefix(f"{folder.absolute()}/") for path in part.written]
        written.update(path.removeprefix("./") for path in targets if part.sure)
    return bool(parts)
