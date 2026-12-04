from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path

SESSION_ENVS = ("BASICLY_TRACKER_SESSION", "ORCH_SESSION_ID", "CLAUDE_CODE_SESSION_ID")
SUFFIX = ".owner"
SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def session_id(environ: Mapping[str, str], names: tuple[str, ...] = SESSION_ENVS) -> str:
    found = next((environ[name] for name in names if environ.get(name)), "")
    return found if SAFE.fullmatch(found) else ""


def record(lane: Path, environ: Mapping[str, str] = os.environ) -> None:
    session = session_id(environ)
    if session:
        lane.with_suffix(SUFFIX).write_text(f"{session}\n", encoding="utf-8")
    else:
        lane.with_suffix(SUFFIX).unlink(missing_ok=True)


def owner(lane: Path) -> str:
    try:
        return lane.with_suffix(SUFFIX).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def forget(lane: Path) -> None:
    lane.unlink(missing_ok=True)
    lane.with_suffix(SUFFIX).unlink(missing_ok=True)
