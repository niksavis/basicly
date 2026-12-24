from __future__ import annotations

import hashlib
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pace_windows import CLOCK_S, CYCLE_APART_S, RESET_FLOOR, is_number, positive

FOLDER = "sessions"
KEEP_S = 8 * 24 * 3600
LOWS_MAX = 64

Found = Mapping[str, tuple[float, int]]
Entry = list[Any]


@dataclass(frozen=True)
class Seen:
    fell_at: int
    since: int
    sure: bool


def digest(name: str) -> str:
    return hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()[:32]


def place(where: Path, kind: str, name: str) -> Path:
    return where / FOLDER / f"{kind}-{digest(name)}.json"


def age(path: Path) -> float:
    try:
        return time.time() - path.stat().st_mtime
    except OSError:
        return 0.0


def prune(where: Path) -> None:
    try:
        old = [p for p in (where / FOLDER).iterdir() if age(p) > KEEP_S]
        for path in old:
            path.unlink(missing_ok=True)
    except OSError:
        return


def _entry(value: object, now: int) -> Entry | None:
    if not isinstance(value, list) or len(value) != 5 or not isinstance(value[4], list):
        return None
    if not all(is_number(v) for v in (*value[:4], *value[4])):
        return None
    return value if max(value[2], value[3]) <= now + CLOCK_S else None


def _next(old: Entry | None, used: float, resets: int, now: int) -> Entry:
    if old is not None and used == old[0] and abs(resets - old[1]) <= CYCLE_APART_S:
        return old
    same = old is not None and abs(resets - old[1]) <= CYCLE_APART_S
    lows = old[4] if old is not None and same else []
    if used > RESET_FLOOR:
        return [used, resets, now, 0, lows]
    rose = old is not None and same and old[0] < used
    new = used not in lows and len(lows) < LOWS_MAX
    fell_at = now if old is not None and (new or rose) else 0
    return [used, resets, now, fell_at, [*lows, used] if new else lows]


def follow(memory: object, found: Found, now: int) -> tuple[dict[str, Entry], dict[str, Seen]]:
    known = memory if isinstance(memory, dict) else {}
    old = {name: e for name, value in known.items() if (e := _entry(value, now)) is not None}
    kept = old | {name: _next(old.get(name), *numbers, now) for name, numbers in found.items()}
    since = int(max(entry[2] for entry in kept.values()))
    sure = any(kept[name] != entry for name, entry in old.items())
    return kept, {name: Seen(positive(kept[name][3]) or 0, since, sure) for name in found}


def session(status: object) -> str | None:
    name = status.get("session_id") if isinstance(status, dict) else None
    return name if isinstance(name, str) and name else None
