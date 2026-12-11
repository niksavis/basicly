from __future__ import annotations

import os
import re
from dataclasses import dataclass, fields
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import lane_owner
from .checkout import git

PURPOSES = ("deliver", "experiment")
MAX_EXPIRY = timedelta(days=3)
RECORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
SPAN = re.compile(r"(?P<count>[1-9][0-9]*)(?P<unit>[hd])")
PREFIX = "basicly-"


@dataclass(frozen=True)
class LaneMeta:
    record: str
    session: str
    purpose: str
    created: str
    expires: str = ""


def key(branch: str, field: str) -> str:
    return f"branch.{branch}.{PREFIX}{field}"


def expiry(text: str, created: datetime) -> str:
    span = SPAN.fullmatch(text.strip())
    if span is not None:
        hours = int(span["count"]) * (24 if span["unit"] == "d" else 1)
        when = created + timedelta(hours=hours)
    else:
        try:
            when = datetime.fromisoformat(text.strip())
        except ValueError:
            raise SystemExit(
                f"--expires {text!r}: give hours or days such as 36h or 3d, or an ISO time"
            ) from None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
    if when <= created or when - created > MAX_EXPIRY:
        raise SystemExit(
            f"--expires {text!r}: an experiment lane expires after now and at most 3 days "
            "after it is made, such as --expires 3d"
        )
    return when.astimezone(UTC).isoformat(timespec="seconds")


def make(
    record: str,
    session: str,
    purpose: str = "deliver",
    expires: str = "",
    now: datetime | None = None,
) -> LaneMeta:
    if not RECORD.fullmatch(record):
        raise SystemExit(f"--record {record!r} is not a record id, such as basicly-abc123")
    if purpose not in PURPOSES:
        raise SystemExit(f"--purpose {purpose!r}: use one of {', '.join(PURPOSES)}")
    created = (now or datetime.now(UTC)).astimezone(UTC)
    if purpose == "experiment" and not expires:
        raise SystemExit("--purpose experiment needs --expires, at most 3d, such as --expires 3d")
    if purpose == "deliver" and expires:
        raise SystemExit("--expires applies only to --purpose experiment")
    until = expiry(expires, created) if expires else ""
    stamp = created.isoformat(timespec="seconds")
    return LaneMeta(record, session, purpose, stamp, until)


def for_record(record: str) -> LaneMeta:
    return make(record, lane_owner.session_id(os.environ))


def write(repo_root: Path | str | None, branch: str, meta: LaneMeta) -> None:
    for field in fields(LaneMeta):
        value = getattr(meta, field.name)
        if value:
            git(["config", key(branch, field.name), value], cwd=repo_root)


def snapshot(repo_root: Path | str | None, branch: str) -> dict[str, str]:
    pattern = "^" + re.escape(f"branch.{branch}.{PREFIX}")
    done = git(["config", "--get-regexp", pattern], cwd=repo_root, check=False)
    pairs = (line.partition(" ") for line in done.stdout.splitlines())
    return {name: value for name, _, value in pairs}


def restore(repo_root: Path | str | None, branch: str, saved: dict[str, str]) -> None:
    for name in snapshot(repo_root, branch):
        git(["config", "--unset-all", name], cwd=repo_root, check=False)
    for name, value in saved.items():
        git(["config", name, value], cwd=repo_root)


def read(repo_root: Path | str | None, branch: str) -> LaneMeta | None:
    found = {
        name.rsplit(".", 1)[-1].removeprefix(PREFIX): value
        for name, value in snapshot(repo_root, branch).items()
    }
    if not found.get("record"):
        return None
    return LaneMeta(
        record=found["record"],
        session=found.get("session", ""),
        purpose=found.get("purpose", ""),
        created=found.get("created", ""),
        expires=found.get("expires", ""),
    )
