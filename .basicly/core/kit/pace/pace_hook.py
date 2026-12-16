from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pace_plan as plan
import pace_state
from pace_text import MEANING, when
from pace_windows import CYCLE_APART_S, label

if TYPE_CHECKING:
    from collections.abc import Callable

    from pace_plan import Pace
    from pace_settings import Settings
    from pace_text import Host

EVENTS = ("UserPromptSubmit", "PostToolUse")
FOLDER = "sessions"
STEP_S = 60
KEEP_S = 8 * 24 * 3600

Memory = dict[str, Any]


def session(data: bytes) -> tuple[str, str] | None:
    try:
        given = json.loads(data.decode("utf-8"))
    except ValueError, RecursionError:
        return None
    if not isinstance(given, dict) or given.get("agent_id"):
        return None
    name, event = given.get("session_id"), given.get("hook_event_name")
    if not isinstance(name, str) or not name or event not in EVENTS:
        return None
    return name, event


def place(where: Path, host: str, name: str) -> Path:
    digest = hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()[:32]
    return where / FOLDER / f"{host}-{digest}.json"


def recall(target: Path) -> Memory:
    found = pace_state.load(target)
    return found if isinstance(found, dict) else {}


def waits(memory: Memory, event: str, now: int) -> bool:
    checked = memory.get("checked_at")
    recent = isinstance(checked, int) and 0 <= now - checked < STEP_S
    return event == "PostToolUse" and recent


def state(p: Pace, now: int) -> str:
    used = f"{label(p.window.minutes)}: {p.window.used:.1f}% used"
    if p.projected is not None:
        used += f", {p.projected:.1f}% at the reset"
    resets = p.window.resets_at
    return used if resets is None else f"{used}, resets {when(resets, now)}"


def guarded(host: Host, settings: Settings) -> list[Pace]:
    return [p for p in host.paces if p.long and (p.used or 0.0) >= settings.weekly_guard]


def is_new(p: Pace, seen: object) -> bool:
    before = seen.get(str(p.window.minutes)) if isinstance(seen, dict) else None
    if not isinstance(before, int):
        return True
    resets = p.window.resets_at
    return resets is not None and abs(resets - before) > CYCLE_APART_S


def compare(host: Host, memory: Memory, now: int, settings: Settings) -> tuple[str, Memory]:
    chosen = host.decision
    before = memory.get("advice")
    parts = []
    if chosen.advice is not None and chosen.by is not None:
        if chosen.advice != (before or plan.START):
            changed = f" (before: {before})" if before else ""
            parts.append(
                f"{chosen.advice}{changed}: {MEANING[chosen.advice]} ({state(chosen.by, now)})"
            )
        before = chosen.advice
    seen = memory.get("guard")
    kept = dict(seen) if isinstance(seen, dict) else {}
    for p in guarded(host, settings):
        if is_new(p, kept):
            parts.append(
                f"the {label(p.window.minutes)} window now counts for the advice ({state(p, now)})"
            )
            kept[str(p.window.minutes)] = p.window.resets_at or 0
    line = f"Usage pace of {host.name}: {'; '.join(parts)}" if parts else ""
    return line, {"advice": before, "guard": kept}


def prune(where: Path) -> None:
    now = time.time()
    for path in (where / FOLDER).glob("*.json"):
        try:
            if now - path.stat().st_mtime > KEEP_S:
                path.unlink()
        except OSError:
            continue


def answer(event: str, line: str) -> str:
    found = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": line}}
    return json.dumps(found) + "\n"


def run(
    data: bytes,
    host: str,
    where: Path,
    look: Callable[[int], tuple[Host, Settings]],
    now: int | None = None,
) -> str:
    asked = session(data)
    if asked is None:
        return ""
    now = int(time.time()) if now is None else now
    name, event = asked
    target = place(where, host, name)
    memory = recall(target)
    if waits(memory, event, now):
        return ""
    seen, settings = look(now)
    line, fresh = compare(seen, memory, now, settings)
    if not memory:
        prune(where)
    pace_state.write(target, {**fresh, "checked_at": now})
    return answer(event, line) if line else ""
