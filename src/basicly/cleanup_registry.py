from __future__ import annotations

import argparse
import json
import re
import shutil
import uuid
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

from .checkout import git_common_dir

FILE = "basicly-cleanup.jsonl"
PRESERVED = "basicly-preserved"
SCRATCH = "basicly-scratch"
ROOTS = (PRESERVED, SCRATCH)
PREFIX = "registry cleanup"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
PRESERVED_DAYS = 7

type LaneReason = Callable[[str], str]


@dataclass(frozen=True)
class Owner:
    kind: str
    record: str = ""
    lane: str = ""
    keep_days: int = 0


@dataclass(frozen=True)
class Entry:
    path: str
    kind: str
    record: str
    lane: str
    keep_days: int
    created: str


def make(main: Path, root: str, name: str, owner: Owner) -> Path:
    if root not in ROOTS or not NAME.fullmatch(name):
        raise ValueError(f"registry refuses {root}/{name}: not an allowed root or a plain name")
    common = git_common_dir(main)
    parent = common / root
    if parent.is_symlink():
        raise RuntimeError(f"registry refuses {parent}: the root is a symlink")
    parent.mkdir(exist_ok=True)
    target = parent / name
    target.mkdir(exist_ok=False)
    created = datetime.now(UTC).isoformat()
    entry = Entry(f"{root}/{name}", owner.kind, owner.record, owner.lane, owner.keep_days, created)
    _append(common, asdict(entry))
    return target


def _append(common: Path, line: dict[str, object]) -> None:
    with (common / FILE).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, sort_keys=True) + "\n")


def entries(common: Path) -> list[Entry]:
    try:
        text = (common / FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    live: dict[str, Entry] = {}
    for line in text.splitlines():
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        if "removed" in data:
            live.pop(str(data["removed"]), None)
            continue
        try:
            entry = Entry(**data)
        except TypeError:
            continue
        live[entry.path] = entry
    return list(live.values())


def _outside(common: Path, entry: Entry) -> str:
    relative = PurePosixPath(entry.path)
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or len(relative.parts) != 2
        or relative.parts[0] not in ROOTS
        or not NAME.fullmatch(relative.parts[1])
    ):
        return "outside the allowed roots"
    root = common / relative.parts[0]
    if root.is_symlink() or (root / relative.parts[1]).is_symlink():
        return "a symlink is never removed"
    return ""


def _age_days(entry: Entry, now: datetime) -> float | None:
    try:
        created = datetime.fromisoformat(entry.created)
    except ValueError:
        return None
    return (now - created) / timedelta(days=1)


def refusal(
    common: Path, entry: Entry, open_ids: Iterable[str], lane_reason: LaneReason, now: datetime
) -> str:
    found = _outside(common, entry)
    if found:
        return found
    if entry.lane:
        found = lane_reason(entry.lane)
        if found:
            return found
    if entry.record and entry.record in set(open_ids):
        return f"its record {entry.record} is open"
    age = _age_days(entry, now)
    if age is None:
        return "its creation time is not readable"
    if age < entry.keep_days:
        return f"younger than {entry.keep_days} days (age {age:.1f} days)"
    return ""


def prune(
    main: Path,
    open_ids: Iterable[str],
    lane_reason: LaneReason,
    now: datetime | None = None,
) -> list[str]:
    common = git_common_dir(main)
    moment = now or datetime.now(UTC)
    ids = set(open_ids)
    lines: list[str] = []
    for entry in entries(common):
        reason = refusal(common, entry, ids, lane_reason, moment)
        if reason:
            lines.append(f"{PREFIX}: kept {entry.path}: {reason}")
            continue
        target = common / entry.path
        age = _age_days(entry, moment) or 0.0
        if target.is_dir():
            shutil.rmtree(target)
            lines.append(f"{PREFIX}: removed {entry.path} ({entry.kind}, age {age:.1f} days)")
        elif target.exists():
            lines.append(f"{PREFIX}: kept {entry.path}: not a folder")
            continue
        else:
            lines.append(f"{PREFIX}: forgot {entry.path}: already gone")
        _append(common, {"removed": entry.path, "at": moment.isoformat()})
    return lines


def add_parser(worktree_sub: argparse._SubParsersAction) -> None:
    parser = worktree_sub.add_parser(
        "scratch",
        help="Make a scratch folder for a record; the post-merge cleanup removes it once "
        "the record is closed",
    )
    parser.add_argument("record")


def cmd_scratch(args: argparse.Namespace, main: Path) -> int:
    name = f"{args.record}-{uuid.uuid4().hex[:8]}"
    print(make(main, SCRATCH, name, Owner("scratch", record=args.record)))
    return 0
