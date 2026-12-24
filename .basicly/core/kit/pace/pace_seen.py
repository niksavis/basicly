from __future__ import annotations

import hashlib
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from pace_windows import CLOCK_S, CYCLE_APART_S, is_number, positive

FOLDER = "sessions"
KEEP_S = 8 * 24 * 3600
SURE_AFTER_S = 600

Found = Mapping[str, tuple[float, int]]


@dataclass(frozen=True)
class Seen:
    changed_at: int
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


def _entry(value: object, now: int) -> list[float] | None:
    if not isinstance(value, list) or len(value) != 4 or not all(is_number(v) for v in value):
        return None
    return value if max(value[2], value[3]) <= now + CLOCK_S else None


def _next(old: list[float] | None, used: float, resets: int, now: int) -> list[float]:
    if old is None:
        return [used, resets, now, 0]
    if used == old[0] and abs(resets - old[1]) <= CYCLE_APART_S:
        return old
    return [used, resets, now, now]


def follow(
    memory: object, found: Found, now: int
) -> tuple[dict[str, list[float]], dict[str, Seen]]:
    known = memory if isinstance(memory, dict) else {}
    kept = {name: e for name, value in known.items() if (e := _entry(value, now)) is not None}
    kept |= {name: _next(kept.get(name), *numbers, now) for name, numbers in found.items()}
    since = int(max(entry[2] for entry in kept.values()))
    sure = now - since > SURE_AFTER_S or any(entry[3] for entry in kept.values())
    return kept, {name: Seen(positive(kept[name][3]) or 0, since, sure) for name in found}


def session(status: object) -> str | None:
    name = status.get("session_id") if isinstance(status, dict) else None
    return name if isinstance(name, str) and name else None
