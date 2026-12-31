from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .lane_owner import session_id

FILE = "basicly-removals.jsonl"
UNKNOWN = "unknown"
MISSED = "the removal log was not written"
TRIGGER_ENV = "BASICLY_CLEANUP_TRIGGER"
TRIGGERS = ("post-merge hook",)


@dataclass(frozen=True)
class Removal:
    kind: str
    path: str
    branch: str = ""
    commit: str = ""
    remover: str = ""
    branch_deleted: bool = False
    trigger: str = ""
    made_by: str = ""


@dataclass(frozen=True)
class Cause:
    remover: str = ""
    trigger: str = ""


NO_CAUSE = Cause()


def remover(command: str, environ: Mapping[str, str] = os.environ) -> str:
    session = session_id(environ)
    return f"{command} session {session}" if session else command


def trigger(environ: Mapping[str, str]) -> str:
    found = environ.get(TRIGGER_ENV, "")
    return found if found in TRIGGERS else ""


def location(common: Path) -> Path:
    return common / FILE


def relative(path: Path, main: Path) -> str:
    try:
        return path.resolve().relative_to(main.resolve().parent).as_posix()
    except ValueError:
        return path.name


def missed(error: Exception, lane: Path | None, head: str, bundle: str) -> str:
    return (
        f"{MISSED}: {error}; add the entry by hand: "
        f"lane {lane or 'none'}, head {head}, bundle {bundle}"
    )


def missed_session(error: Exception, name: str, removal: Removal) -> str:
    return f"{MISSED}: {error}; add the entry by hand: session {name}, branch {removal.branch}"


def write(common: Path, removal: Removal) -> Path:
    entry = {
        "at": datetime.now(UTC).isoformat(),
        "kind": removal.kind,
        "path": removal.path,
        "branch": removal.branch,
        "branch_deleted": removal.branch_deleted,
        "commit": removal.commit,
        "remover": removal.remover or UNKNOWN,
        "trigger": removal.trigger,
        "made_by": removal.made_by,
    }
    target = location(common)
    with target.open("a", encoding="utf-8") as out:
        out.write(json.dumps(entry, sort_keys=True) + "\n")
    return target
