from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shell_tokens import segment_tokens, split_pipeline_segments, strip_heredocs

BLOCK_EXIT_CODE = 2

STORES = (
    ".copilot/config.json",
    ".config/gh/hosts.yml",
    ".claude/.credentials.json",
    ".codex/auth.json",
)
SHELL_TOOLS = frozenset({"bash", "powershell"})
PATH_FIELDS = {"read": ("file_path", "path"), "view": ("path", "file_path"), "grep": ("path",)}
NAMING_HEADS = frozenset({"ls", "stat", "test", "[", "[["})
_ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
_REDIRECT = re.compile(r"^\d*<+")
_HOME_FORMS = ("~/", "$HOME/", "${HOME}/")


def _home() -> str:
    return os.path.normpath(os.environ.get("HOME") or str(Path.home()))


def _expanded(text: str, home: str) -> str:
    for form in _HOME_FORMS:
        if text.startswith(form) or text == form.rstrip("/"):
            return f"{home}/{text[len(form) :]}"
    return text


def store_of(word: str, home: str) -> str | None:
    text = _expanded(_REDIRECT.sub("", word), home)
    if not text:
        return None
    normal = os.path.normpath(text).replace(os.sep, "/")
    for store in STORES:
        if normal == store or normal.endswith(f"/{store}"):
            return store
    return None


def _named(tokens: list[str], home: str) -> str | None:
    for token in tokens:
        for word in (token, token.partition("=")[2]):
            found = store_of(word, home)
            if found:
                return found
    return None


def reading(command: str, home: str | None = None) -> list[tuple[str, str]]:
    root = home or _home()
    found = []
    for segment in split_pipeline_segments(strip_heredocs(command)):
        tokens = segment_tokens(segment)
        while tokens and _ASSIGNMENT.match(tokens[0]):
            tokens = tokens[1:]
        if not tokens or Path(tokens[0]).name in NAMING_HEADS:
            continue
        store = _named(tokens, root)
        if store:
            found.append((segment.strip(), store))
    return found


def store_within(folder: str, home: str) -> str | None:
    prefix = os.path.normpath(folder).replace(os.sep, "/").rstrip("/") + "/"
    for store in STORES:
        if f"{home}/{store}".startswith(prefix):
            return store
    return None


def read_target(tool: str, args: dict[str, object], home: str | None = None) -> str | None:
    root = home or _home()
    for field in PATH_FIELDS.get(tool, ()):
        value = args.get(field)
        if isinstance(value, str):
            path = str(Path(value).expanduser())
            found = store_of(path, root)
            if not found and tool == "grep":
                found = store_within(str(Path(_expanded(value, root)).absolute()), root)
            if found:
                return found
    return None


def _arguments(payload: dict[str, object]) -> object:
    held = payload.get("tool_input", payload.get("toolArgs"))
    if isinstance(held, str):
        try:
            return json.loads(held)
        except ValueError:
            return None
    return held


ADVICE = (
    "it holds a live token, and a token printed into a session stays in the transcript. "
    "Do not read the file, whole or in part. Check a login with gh auth status or "
    "copilot instruction list instead; the owner reads the file himself, outside an "
    "agent session."
)


def refusal(payload: dict[str, object]) -> str | None:
    tool = str(payload.get("tool_name") or payload.get("toolName") or "").lower()
    args = _arguments(payload)
    if not isinstance(args, dict):
        return None
    if tool in SHELL_TOOLS:
        command = args.get("command")
        found = reading(command) if isinstance(command, str) else []
        if found:
            segment, store = found[0]
            return f"credential-read-guard: refusing {segment!r}: it reads ~/{store}; {ADVICE}"
        return None
    store = read_target(tool, args)
    if store:
        return f"credential-read-guard: refusing a {tool} that reaches ~/{store}: {ADVICE}"
    return None


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except json.JSONDecodeError, ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    reason = refusal(payload)
    if reason is None:
        return 0
    if "toolName" in payload:
        print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}))
    print(reason, file=sys.stderr)
    return BLOCK_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main())
