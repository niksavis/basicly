from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from typing import NamedTuple

BLOCK_EXIT_CODE = 2
RULES = json.loads(Path(__file__).with_name("guard_rules.json").read_text(encoding="utf-8"))


class Outcome(NamedTuple):
    code: int
    out: str
    err: str


def refuse(message: str, out: str = "") -> Outcome:
    return Outcome(BLOCK_EXIT_CODE, out, message + "\n")


def flat(command: str) -> str:
    return command.replace("'", "").replace('"', "").replace("\\", "")


_HEREDOC = re.compile(r"<<-?\s*\\?(['\"]?)(?P<tag>[A-Za-z_][A-Za-z0-9_]*)\1")


SHELL_RUNNERS = frozenset({"bash", "sh", "zsh", "dash"})
SHELL_VALUE_FLAGS = frozenset({"-o", "+o", "-O", "+O"})
RUNNER_VALUE_FLAGS = {
    "trun": frozenset({"-d", "-a"}),
    "env": frozenset({"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}),
    "timeout": frozenset({"-s", "--signal", "-k", "--kill-after"}),
    "nice": frozenset({"-n", "--adjustment"}),
    "taskset": frozenset(),
}
RUNNER_POSITIONALS = {
    "timeout": re.compile(r"^\d+(?:\.\d+)?[smhd]?$"),
    "taskset": re.compile(r"^(?:0x)?[0-9a-fA-F,:-]+$"),
}
UNWRAP_DEPTH = 8


def shell_runner_inner(arguments: list[str]) -> str | None:
    index = 0
    while index < len(arguments) and arguments[index][:1] in ("-", "+"):
        option = arguments[index]
        if option in SHELL_VALUE_FLAGS:
            index += 2
            continue
        if not option.startswith("--") and "c" in option[1:]:
            return arguments[index + 1] if index + 1 < len(arguments) else None
        index += 1
    return None


def runner_inner(tokens: list[str]) -> str | None:
    while tokens and "=" in tokens[0] and not tokens[0].startswith("-"):
        tokens = tokens[1:]
    name = Path(tokens[0]).name if tokens else ""
    if name in SHELL_RUNNERS:
        return shell_runner_inner(tokens[1:])
    if name not in RUNNER_VALUE_FLAGS:
        return None
    rest = tokens[1:]
    while rest:
        head = rest[0]
        if head == "--":
            rest = rest[1:]
            break
        if head in RUNNER_VALUE_FLAGS[name]:
            rest = rest[2:]
        elif (head.startswith("-") and len(head) > 1) or (name == "env" and "=" in head):
            rest = rest[1:]
        else:
            break
    positional = RUNNER_POSITIONALS.get(name)
    if positional and rest and positional.match(rest[0]):
        rest = rest[1:]
    if not rest:
        return None
    return rest[0] if len(rest) == 1 else shlex.join(rest)


def split_pipeline_segments(command: str, depth: int = UNWRAP_DEPTH) -> list[str]:
    segments: list[str] = []
    for segment in raw_pipeline_segments(command):
        inner = runner_inner(segment_tokens(segment)) if depth > 0 else None
        segments.extend(split_pipeline_segments(inner, depth - 1) if inner else [segment])
    return segments


def raw_pipeline_segments(command: str) -> list[str]:
    segments: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    i, n = 0, len(command)
    while i < n:
        ch = command[i]
        if ch == "\\" and quote != "'" and i + 1 < n:
            buf.append(ch)
            buf.append(command[i + 1])
            i += 2
            continue
        if quote != "'" and (command[i : i + 2] == "$(" or ch == "`"):
            segments.append("".join(buf))
            buf = []
            i += 2 if ch == "$" else 1
            continue
        if quote is not None:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if command[i : i + 2] in ("||", "&&"):
            segments.append("".join(buf))
            buf = []
            i += 2
            continue
        if ch in (";", "|", "\n"):
            segments.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    segments.append("".join(buf))
    return segments


def strip_heredocs(command: str) -> str:
    out: list[str] = []
    terminator: str | None = None
    for line in command.split("\n"):
        if terminator is not None:
            if line.strip() == terminator:
                terminator = None
            continue
        match = _HEREDOC.search(line)
        if match:
            terminator = match.group("tag")
        out.append(line)
    return "\n".join(out)


def segment_tokens(segment: str) -> list[str]:
    try:
        return shlex.split(segment, posix=True)
    except ValueError:
        return segment.split()


def shell_words(command: str) -> list[str]:
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=";&|()")
    lexer.whitespace_split = True
    return list(lexer)


def shell_command(payload: dict) -> str:
    tool = payload.get("tool_name") or payload.get("toolName") or ""
    if str(tool).lower() not in {"bash", "shell"}:
        return ""
    args = payload.get("tool_input") or payload.get("toolArgs") or {}
    command = args.get("command") if isinstance(args, dict) else None
    return command if isinstance(command, str) else ""


SHELL_SEPARATORS = frozenset({";", "&&", "||", "|", "&", "\n", "(", ")"})


def loose_command(payload: dict) -> str:
    tool = payload.get("tool_name") or payload.get("toolName") or ""
    if str(tool).lower() not in {"bash", "shell"}:
        return ""
    args = payload.get("tool_input") or payload.get("toolArgs") or {}
    return (args.get("command") or "") if isinstance(args, dict) else ""


def tool_arguments(payload: dict) -> object:
    held = payload.get("tool_input", payload.get("toolArgs"))
    if isinstance(held, str):
        try:
            return json.loads(held)
        except ValueError:
            return None
    return held


def deny_json(payload: dict, reason: str) -> str:
    if "toolName" not in payload:
        return ""
    return json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}) + "\n"
