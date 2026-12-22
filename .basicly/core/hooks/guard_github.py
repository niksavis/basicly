from __future__ import annotations

import re
import shlex
from pathlib import Path

from guard_shell import Outcome, flat, refuse, split_pipeline_segments, strip_heredocs

VALUE_LONG = frozenset({
    "--method",
    "--header",
    "--raw-field",
    "--field",
    "--input",
    "--jq",
    "--template",
    "--preview",
    "--hostname",
    "--cache",
})
VALUE_SHORT = frozenset("XHfFqtp")
BEFORE_A_COMMAND = frozenset({
    *("do", "then", "else", "elif", "if", "while", "until", "!", "{", "(", "time", "sudo"),
})
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
ADDRESS = re.compile(r"^https?://[^/]+/(?:api/v3/)?", re.IGNORECASE)
DELETE_FLAG = re.compile(r"(?:-[A-Za-z]*X[=\s]*|--method[=\s]+)delete\b", re.IGNORECASE)
HIDDEN = "a delete of a target that the command does not show"
ADVICE = (
    "through gh api this cannot be undone and stays with the owner, as with gh repo delete and "
    "gh release delete. Read the target with gh api and no method, then ask the owner. The owner "
    "runs the command outside an agent session, in a terminal or with ! <command>."
)


def words_of(segment: str) -> tuple[list[str], bool]:
    try:
        return shlex.split(segment, posix=True), False
    except ValueError:
        return segment.replace('"', " ").replace("'", " ").split(), True


def api_calls(words: list[str]) -> list[list[str]]:
    found = []
    ready = True
    for index, word in enumerate(words):
        name = word.lstrip("(")
        if (
            ready
            and Path(name).name in {"gh", "gh.exe"}
            and words[index + 1 : index + 2] == ["api"]
        ):
            found.append(words[index + 2 :])
        ready = word.endswith("&") or (
            ready and (not name or name in BEFORE_A_COMMAND or bool(ASSIGNMENT.match(word)))
        )
    return found


def short_flag(word: str) -> tuple[str, str | None]:
    for index, letter in enumerate(word[1:], start=2):
        if letter in VALUE_SHORT:
            return letter, word[index:].removeprefix("=") or None
    return "", ""


def method_and_target(arguments: list[str]) -> tuple[str, str]:
    method = target = ""
    rest = list(arguments)
    while rest:
        word = rest.pop(0)
        if word.startswith("--"):
            flag, equals, text = word.partition("=")
            if flag not in VALUE_LONG:
                continue
            value = text if equals else None
        elif word.startswith("-") and len(word) > 1:
            flag, value = short_flag(word)
            if not flag:
                continue
        else:
            target = target or word
            continue
        if value is None:
            value = rest.pop(0) if rest else ""
        if flag in {"X", "--method"}:
            method = value
    return method.lower(), target


def deleted(target: str) -> str:
    path = ADDRESS.sub("", target).partition("?")[0].strip("/")
    parts = path.split("/")
    if parts[0].lower() == "repositories":
        parts[1:2] = ["", *parts[1:2]]
    elif parts[0].lower() != "repos":
        return HIDDEN if not path or parts[0][:1] in {"$", "{", "`"} else ""
    rest = parts[1:]
    after = rest[1:] if len(rest) > 1 and "$" in rest[0] and "$" not in rest[1] else rest[2:]
    lowered = [part.lower() for part in after]
    if lowered[:1] == ["releases"]:
        return "a delete of a release"
    if lowered[:1] == ["git"]:
        kind = lowered[2] if len(lowered) > 2 else ""
        return {"tags": "a delete of a tag", "heads": "a delete of a branch"}.get(
            kind, "a delete of a tag or a branch"
        )
    if len(rest) <= 2 and not (lowered and "$" not in lowered[0] and "$" in rest[0]):
        return "a delete of a repository"
    if lowered and lowered[0][:1] in {"$", "{"}:
        return HIDDEN
    return "" if lowered else "a delete of a repository"


def refused_delete(command: str) -> str:
    text = strip_heredocs(command)
    for segment in split_pipeline_segments(text):
        words, cut = words_of(segment)
        for arguments in api_calls(words):
            method, target = method_and_target(arguments)
            if cut and (method == "delete" or DELETE_FLAG.search(text)):
                return HIDDEN
            if method == "delete" and (what := deleted(target)):
                return what
    return ""


def command_of(payload: dict) -> str:
    if str(payload.get("tool_name", "")) not in {"Bash", "PowerShell"}:
        return ""
    arguments = payload.get("tool_input")
    command = arguments.get("command") if isinstance(arguments, dict) else None
    return command if isinstance(command, str) else ""


def could_delete(payload: dict) -> bool:
    text = flat(command_of(payload)).lower()
    return "gh" in text and "api" in text and "delete" in text


def delete_guard(payload: dict) -> Outcome | None:
    what = refused_delete(command_of(payload))
    return refuse(f"github-delete-guard: refusing {what}: {ADVICE}") if what else None


DELETE_CHECK = ("github-delete-guard", ("Bash", "PowerShell"), delete_guard, could_delete)
