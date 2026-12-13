from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

from guard_shell import Outcome

HOOKS_DIR = Path(__file__).resolve().parent
STATE_DIR = Path(".basicly/usage/steps")
WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SESSION = re.compile(r"[A-Za-z0-9_-]{1,128}")
BUG_PROMPT = re.compile(
    r"^[ \t]*(?:type|issue[ _]type)[ \t]*[:=][ \t]*bug\b|^#+[ \t]*steps to reproduce",
    re.IGNORECASE | re.MULTILINE,
)
TEST_PATH = re.compile(
    r"(?:^|/)(?:tests?|__tests__)/|(?:^|/)test_[^/]*\.py$|_test\.(?:py|go)$|\.(?:test|spec)\.[jt]sx?$"
)
NUDGES = {
    "test-discipline": (
        "basicly: you are editing a test; load the test-discipline skill first "
        "(Skill tool) if you have not."
    ),
    "root-cause": (
        "basicly: this is a bug task; load the root-cause skill (Skill tool) "
        "before you name a cause or change code."
    ),
}


def state_file(payload: dict, root: Path | None = None) -> Path | None:
    session = payload.get("session_id")
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        return None
    return (root or HOOKS_DIR.parents[2]) / STATE_DIR / f"{session}.json"


def load(path: Path) -> dict:
    try:
        held = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return held if isinstance(held, dict) else {}


def save(path: Path, held: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ignore = path.parent.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=path.stem, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(json.dumps(held, sort_keys=True))
    Path(name).replace(path)


def named(held: dict, key: str) -> set[str]:
    found = held.get(key)
    return {str(item).rsplit(":", 1)[-1] for item in found} if isinstance(found, list) else set()


def add(held: dict, key: str, value: str) -> None:
    raw = held.get(key)
    found = raw if isinstance(raw, list) else []
    if value not in found:
        held[key] = [*found, value]


def context(event: str, lines: list[str]) -> Outcome | None:
    if not lines:
        return None
    output = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": "\n".join(lines)}}
    return Outcome(0, json.dumps(output) + "\n", "")


def on_prompt(payload: dict, root: Path | None = None) -> Outcome | None:
    path = state_file(payload, root)
    text = payload.get("prompt")
    if path is None or not isinstance(text, str) or not BUG_PROMPT.search(text):
        return None
    held = load(path)
    held["bug"] = True
    lines = (
        []
        if "root-cause" in named(held, "nudged") | named(held, "skills")
        else [NUDGES["root-cause"]]
    )
    if lines:
        add(held, "nudged", "root-cause")
    save(path, held)
    return context("UserPromptSubmit", lines)


def due(held: dict, edited: str) -> list[str]:
    loaded = named(held, "skills")
    if TEST_PATH.search(edited.replace("\\", "/")):
        wanted = "test-discipline"
    elif held.get("bug"):
        wanted = "root-cause"
    else:
        return []
    if wanted in loaded or wanted in named(held, "nudged"):
        return []
    add(held, "nudged", wanted)
    return [NUDGES[wanted]]


def before_write(payload: dict, root: Path | None = None) -> Outcome | None:
    path = state_file(payload, root)
    tool_input = payload.get("tool_input")
    if path is None or not isinstance(tool_input, dict):
        return None
    edited = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    held = load(path)
    held["edited"] = True
    lines = due(held, str(edited))
    save(path, held)
    return context("PreToolUse", lines)


def after_tool(payload: dict, root: Path | None = None) -> Outcome | None:
    path = state_file(payload, root)
    tool_input = payload.get("tool_input")
    if path is None or not isinstance(tool_input, dict):
        return None
    tool = payload.get("tool_name")
    if tool == "Skill" and isinstance(tool_input.get("skill"), str):
        held = load(path)
        add(held, "skills", tool_input["skill"])
        save(path, held)
    elif tool == "Agent":
        held = load(path)
        add(held, "agents", str(tool_input.get("subagent_type") or "general-purpose"))
        save(path, held)
    return None


def note_refusal(payload: dict, root: Path | None = None) -> None:
    path = state_file(payload, root)
    if path is None:
        return
    held = load(path)
    held["refusals"] = int(held.get("refusals", 0)) + 1
    save(path, held)
