from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pace_seen
from pace_windows import (
    CLOCK_S,
    CYCLE_APART_S,
    LOWER_AFTER_S,
    RESET_DROP,
    RESET_FLOOR,
    Window,
    is_number,
    percent,
    positive,
    reset_at,
)

FORMAT = "basicly.usage-snapshot"
VERSION = 1
DIR_ENV = "BASICLY_USAGE_SNAPSHOT_DIR"
FOLDER = "usage-snapshots"
WRITER_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
CLAUDE = "claude"
CLAUDE_WRITER = "pace-claude"
CLAUDE_WINDOWS = {"five_hour": 300, "seven_day": 10080}
OTHER_WINDOWS = "other_windows"
READINGS_MAX = 360
STEP_S = 60
PREVIOUS = "previous"
PREVIOUS_S = 3 * 3600
RESET_AT = "reset_at"
LEFT_S = 24 * 3600

Stored = dict[str, Any]


def folder(
    environ: Mapping[str, str], platform: str = sys.platform, home: Path | None = None
) -> Path:
    named = environ.get(DIR_ENV, "").strip()
    if named:
        return Path(named)
    root = home if home is not None else Path.home()
    if platform == "win32":
        local = environ.get("LOCALAPPDATA", "").strip()
        return (Path(local) if local else root / "AppData" / "Local") / "basicly" / FOLDER
    state = environ.get("XDG_STATE_HOME", "").strip()
    base = Path(state) if state and Path(state).is_absolute() else root / ".local" / "state"
    return base / "basicly" / FOLDER


def _readings(value: object) -> list[tuple[float, float]]:
    found = value if isinstance(value, list) else []
    return [
        (float(r[0]), min(100.0, float(r[1])))
        for r in found
        if isinstance(r, list) and len(r) == 2 and all(is_number(v) for v in r)
    ]


def _window(minutes: int | None, value: object) -> Window | None:
    if not isinstance(value, dict):
        return None
    used, read = percent(value.get("used_percentage")), positive(value.get("read_at"))
    if used is None or read is None:
        return None
    marks = _readings(value.get("readings"))
    resets = reset_at(value.get("resets_at"), read, minutes)
    fell_at = positive(value.get(RESET_AT)) or 0
    starts = resets - minutes * 60 - CYCLE_APART_S if resets and minutes else read + 1
    return Window(
        minutes,
        used,
        resets,
        read,
        tuple(marks),
        fell_at if starts <= fell_at <= read else 0,
    )


def _valid(document: object) -> bool:
    return (
        isinstance(document, dict)
        and document.get("format") == FORMAT
        and document.get("version") == VERSION
    )


def _windows(document: Stored) -> list[Window]:
    named = document.get("windows")
    found = []
    if document.get("host", CLAUDE) == CLAUDE and isinstance(named, dict):
        found = [_window(m, named.get(name)) for name, m in CLAUDE_WINDOWS.items()]
    others = document.get(OTHER_WINDOWS)
    for other in others if isinstance(others, list) else []:
        if isinstance(other, dict):
            found.append(_window(positive(other.get("minutes")), other))
    return [w for w in found if w is not None]


def load(target: Path) -> object:
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except OSError, ValueError, RecursionError:
        return None


def read(where: Path) -> dict[str, list[Window]]:
    try:
        paths = sorted(where.glob("*.json"))
    except OSError:
        return {}
    found: dict[str, list[Window]] = {}
    for path in paths:
        document = load(path)
        if isinstance(document, dict) and _valid(document) and document.get("writer") == path.stem:
            windows = _windows(document)
            if windows:
                found.setdefault(str(document.get("host", CLAUDE)), []).extend(windows)
    return found


def drop_left(found: list[Window]) -> list[Window]:
    newest = max((w.read_at for w in found), default=0)
    return [w for w in found if w.resets_at is None or newest - w.resets_at <= LEFT_S]


def incoming(status: object, now: int) -> dict[str, tuple[float, int]]:
    limits = status.get("rate_limits") if isinstance(status, dict) else None
    found: dict[str, tuple[float, int]] = {}
    for name, minutes in CLAUDE_WINDOWS.items():
        window = limits.get(name) if isinstance(limits, dict) else None
        if isinstance(window, dict):
            used = percent(window.get("used_percentage"))
            resets = reset_at(window.get("resets_at"), now, minutes)
            if used is not None and resets is not None:
                found[name] = (used, resets)
    return found


def _mergeable(window: object, minutes: int) -> bool:
    return (
        isinstance(window, dict)
        and all(is_number(window.get(k)) for k in ("used_percentage", "resets_at", "read_at"))
        and reset_at(window["resets_at"], window["read_at"], minutes) is not None
        and bool(_readings(window.get("readings")))
    )


def _carried(readings: object, now: int) -> list[list[float]]:
    return [list(r) for r in _readings(readings) if now - r[0] <= PREVIOUS_S]


def _fell(old: Stored, used: float, now: int, seen: pace_seen.Seen | None) -> bool:
    if seen is None or used > RESET_FLOOR:
        return False
    high = [at for at, before in _readings(old["readings"]) if before - used >= RESET_DROP]
    return bool(high) and seen.fell_at > high[0] and now - seen.fell_at <= LOWER_AFTER_S


def _from_before(old: Stored, used: float, now: int, seen: pace_seen.Seen | None) -> bool:
    fell_at = positive(old.get(RESET_AT))
    if fell_at is None or used <= old["used_percentage"]:
        return False
    if seen is not None and seen.since <= fell_at:
        return True
    if used - old["used_percentage"] < RESET_FLOOR:
        return False
    if seen is None:
        return now - old["read_at"] <= LOWER_AFTER_S
    return not seen.sure and now - fell_at <= LOWER_AFTER_S


def merge_window(
    old: Stored | None, used: float, resets: int, now: int, seen: pace_seen.Seen | None = None
) -> Stored | None:
    if resets <= now:
        return None
    fresh = {
        "used_percentage": used,
        "resets_at": resets,
        "read_at": now,
        "readings": [[now, used]],
        PREVIOUS: [],
    }
    if old is None:
        return fresh
    moved = resets - old["resets_at"]
    ended = old["resets_at"] <= now or moved > CYCLE_APART_S
    fell = abs(moved) <= CYCLE_APART_S and _fell(old, used, now, seen)
    if ended or fell:
        marked = {} if ended else {RESET_AT: now}
        return {**fresh, **marked, PREVIOUS: _carried(old["readings"], now)}
    readings = [list(r) for r in _readings(old["readings"])]
    lower = moved < -CYCLE_APART_S or used < old["used_percentage"]
    waited = now - old["read_at"] > LOWER_AFTER_S
    if old["read_at"] > now + CLOCK_S or (moved < -CYCLE_APART_S and waited):
        return fresh
    if lower or now < readings[-1][0] or _from_before(old, used, now, seen):
        return None
    if len(readings) >= 2 and now - readings[-2][0] < STEP_S:
        readings = readings[:-1]
    readings = [*readings, [now, used]][-READINGS_MAX:]
    marked = {RESET_AT: old[RESET_AT]} if positive(old.get(RESET_AT)) else {}
    return {**fresh, **marked, "readings": readings, PREVIOUS: _carried(old.get(PREVIOUS), now)}


def merge(
    old: object, found: pace_seen.Found, now: int, seen: Mapping[str, pace_seen.Seen]
) -> Stored | None:
    named = old.get("windows") if isinstance(old, dict) and _valid(old) else None
    kept = {
        name: named[name]
        for name, minutes in CLAUDE_WINDOWS.items()
        if isinstance(named, dict) and _mergeable(named.get(name), minutes)
    }
    changed = {
        name: merged
        for name, (used, resets) in found.items()
        if (merged := merge_window(kept.get(name), used, resets, now, seen.get(name))) is not None
    }
    if not changed:
        return None
    return {
        "format": FORMAT,
        "version": VERSION,
        "writer": CLAUDE_WRITER,
        "host": CLAUDE,
        "written_at": now,
        "windows": {**kept, **changed},
    }


def write(target: Path, document: Stored) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=".usage-snapshot.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(document, out, sort_keys=True)
        Path(name).replace(target)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def observe(
    where: Path, status: object, found: pace_seen.Found, now: int
) -> dict[str, pace_seen.Seen]:
    name = pace_seen.session(status)
    if name is None or not found:
        return {}
    target = pace_seen.place(where, "limits", name)
    memory = load(target)
    kept, seen = pace_seen.follow(memory, found, now)
    if kept == memory:
        return seen
    try:
        write(target, kept)
    except OSError:
        return {}
    if memory is None:
        pace_seen.prune(where)
    return seen


def record(data: bytes, where: Path, now: int) -> bool:
    try:
        status = json.loads(data.decode("utf-8"))
    except RecursionError:
        raise ValueError("nested too deeply") from None
    found = incoming(status, now)
    target = where / f"{CLAUDE_WRITER}.json"
    seen = observe(where, status, found, now)
    merged = merge(load(target), found, now, seen) if found else None
    if merged is None:
        return False
    write(target, merged)
    return True
