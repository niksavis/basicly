from __future__ import annotations

from datetime import datetime
from pathlib import Path

from orch_lessons.log import RefusedError

from orch_state import relay_guard, store

BRIEFED = "briefed_at"
STARTED = "started_at"
STARTED_BY = "started_by"
RESTARTED = "restarted_at"
RETRO_REQUIRED = "retro_required"
RETRO_CHECKED = "retro_checked"
GATED = frozenset({"decide", "approve", "send", "report", "start", "void"})
OPEN = (
    "orch status",
    "orch state set",
    "orch record",
    "orch accept",
    "orch brief",
    "ListAgents",
    "the read-only tracker commands",
)
REFUSAL = (
    "orch {group} refuses: this Orchestrator session has not run its start steps. "
    "Run orch brief first; it reads the orchestration record, its newest handover and "
    "the owner items. Open before it: {open}"
)
VOIDED = (
    "orch {group} refuses: a {source} at {started} voided the brief of {briefed}; "
    "run: orch brief. Open before it: {open}"
)
PROMPT_LINE = (
    "Start steps not done in this Orchestrator session: run orch brief before you answer "
    "the owner or relay anything, then read the orchestration rules and set the hourly "
    "flow check. orch decide, approve, send, report and start refuse until orch brief ran."
)


def latest_start(record: dict[str, object]) -> object:
    restarted = record.get(RESTARTED)
    return restarted if isinstance(restarted, str) and restarted else record.get(STARTED)


def briefed(record: dict[str, object]) -> bool:
    done, began = record.get(BRIEFED), latest_start(record)
    if not isinstance(done, str):
        return False
    return not isinstance(began, str) or done >= began


def pending(record: dict[str, object]) -> bool:
    return relay_guard.reserved(record.get("name")) and not briefed(record)


def _caller(cwd: Path, environ: dict[str, str]) -> tuple[Path, str] | None:
    root = store.find(cwd, environ)
    session = relay_guard.caller(environ)
    if root is None or not session:
        return None
    return root, session


def gate(group: str, cwd: Path, environ: dict[str, str]) -> None:
    if group not in GATED:
        return
    found = _caller(cwd, environ)
    if found is None:
        return
    root, session = found
    record = store.read(store.session_path(root, session))
    if not pending(record):
        return
    opened = ", ".join(OPEN)
    if isinstance(record.get(BRIEFED), str):
        source = record.get(STARTED_BY)
        raise RefusedError(
            VOIDED.format(
                group=group,
                source=source if isinstance(source, str) and source else "session start",
                started=latest_start(record),
                briefed=record.get(BRIEFED),
                open=opened,
            )
        )
    raise RefusedError(REFUSAL.format(group=group, open=opened))


def mark(cwd: Path, environ: dict[str, str], clock: store.Clock = store.utc_now) -> None:
    found = _caller(cwd, environ)
    if found is None:
        return
    root, session = found
    if relay_guard.reserved(store.read(store.session_path(root, session)).get("name")):
        store.save(root, session, {BRIEFED: store.stamp(clock), RETRO_REQUIRED: True}, clock)


def when(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def first_start(record: dict[str, object]) -> datetime | None:
    began = when(record.get(STARTED))
    done = when(record.get(BRIEFED))
    if began is None or done is None:
        return began
    return min(began, done)


def last_start(record: dict[str, object]) -> datetime | None:
    return when(latest_start(record))


def checked_key(name: str, record: dict[str, object]) -> str:
    last = latest_start(record)
    return f"{name}@{last}" if isinstance(last, str) and last else name


def retro_start(root: Path, session: str) -> datetime | None:
    own = store.read(store.session_path(root, session))
    first, last = first_start(own), last_start(own)
    folder = root / store.SESSIONS
    if first is None or last is None or last <= first or not folder.is_dir():
        return first
    for path in folder.glob("*.json"):
        other = store.read(path)
        if path.stem == session or not relay_guard.reserved(other.get("name")):
            continue
        for moment in (first_start(other), last_start(other)):
            if moment is not None and first < moment < last:
                return last
    return first


def previous(root: Path, session: str) -> tuple[str, dict[str, object]] | None:
    own = last_start(store.read(store.session_path(root, session)))
    folder = root / store.SESSIONS
    if own is None or not folder.is_dir():
        return None
    found: list[tuple[datetime, str, dict[str, object]]] = []
    for path in folder.glob("*.json"):
        found_record = store.read(path)
        began = last_start(found_record)
        named = relay_guard.reserved(found_record.get("name"))
        if path.stem != session and named and began is not None and began < own:
            found.append((began, path.stem, found_record))
    if not found:
        return None
    _, name, latest = max(found, key=lambda item: (item[0], item[1]))
    return (name, latest) if latest.get(RETRO_REQUIRED) is True else None


def prompt_line(root: Path, session: str) -> str | None:
    return PROMPT_LINE if pending(store.read(store.session_path(root, session))) else None
