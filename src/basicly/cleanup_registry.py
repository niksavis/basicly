from __future__ import annotations

import argparse
import json
import re
import shutil
import stat
import uuid
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

from . import lane_owner, removal_log
from .checkout import git_common_dir

FILE = "basicly-cleanup.jsonl"
PRESERVED = "basicly-preserved"
SCRATCH = "basicly-scratch"
ROOTS = (PRESERVED, SCRATCH)
PREFIX = "registry cleanup"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
PRESERVED_DAYS = 7
MANIFEST = "manifest.json"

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
    common: Path, entry: Entry, closed: Iterable[str], lane_reason: LaneReason, now: datetime
) -> str:
    found = _outside(common, entry)
    if found:
        return found
    if entry.lane:
        found = lane_reason(entry.lane)
        if found:
            return found
    if entry.record and entry.record not in set(closed):
        return f"its record {entry.record} is not closed in this ledger"
    age = _age_days(entry, now)
    if age is None:
        return "its creation time is not readable"
    if age < entry.keep_days:
        return f"younger than {entry.keep_days} days (age {age:.1f} days)"
    return ""


def prune(
    common: Path,
    closed: Iterable[str],
    lane_reason: LaneReason,
    now: datetime | None = None,
    cause: removal_log.Cause = removal_log.NO_CAUSE,
) -> list[str]:
    moment = now or datetime.now(UTC)
    ids = set(closed)
    try:
        found = entries(common)
    except OSError as exc:
        return [f"{PREFIX}: kept every entry: the registry is not readable: {exc}"]
    lines: list[str] = []
    for entry in found:
        try:
            made_by = _made_by(common, entry)
            line = _settle(common, entry, ids, lane_reason, moment)
            if line.startswith(f"{PREFIX}: removed "):
                line += _logged(common, entry, cause, made_by)
            lines.append(line)
        except (OSError, ValueError, RuntimeError) as exc:
            lines.append(f"{PREFIX}: kept {entry.path}: could not remove it: {exc}")
    return lines


def _made_by(common: Path, entry: Entry) -> str:
    if _outside(common, entry):
        return ""
    manifest = common / entry.path / MANIFEST
    try:
        if not stat.S_ISREG(manifest.with_suffix(lane_owner.SUFFIX).lstat().st_mode):
            return ""
        found = lane_owner.owner(manifest)
    except OSError, ValueError:
        return ""
    return found if lane_owner.SAFE.fullmatch(found) else ""


def _logged(common: Path, entry: Entry, cause: removal_log.Cause, made_by: str) -> str:
    removal = removal_log.Removal(
        entry.kind,
        entry.path,
        remover=cause.remover,
        trigger=cause.trigger,
        made_by=made_by,
    )
    try:
        removal_log.write(common, removal)
    except OSError as exc:
        return f"; could not log it: {exc}"
    return ""


def _settle(
    common: Path, entry: Entry, closed: set[str], lane_reason: LaneReason, moment: datetime
) -> str:
    reason = refusal(common, entry, closed, lane_reason, moment)
    if reason:
        return f"{PREFIX}: kept {entry.path}: {reason}"
    target = common / entry.path
    age = _age_days(entry, moment) or 0.0
    if target.is_dir():
        shutil.rmtree(target)
        line = f"{PREFIX}: removed {entry.path} ({entry.kind}, age {age:.1f} days)"
    elif target.exists():
        return f"{PREFIX}: kept {entry.path}: not a folder"
    else:
        line = f"{PREFIX}: forgot {entry.path}: already gone"
    _append(common, {"removed": entry.path, "at": moment.isoformat()})
    return line


def common_dir(start: Path) -> Path | None:
    for folder in (start, *start.parents):
        marker = folder / ".git"
        if marker.is_dir():
            return marker.resolve()
        if marker.is_file():
            text = marker.read_text(encoding="utf-8").strip()
            if not text.startswith("gitdir:"):
                return None
            own = (folder / text.removeprefix("gitdir:").strip()).resolve()
            pointer = own / "commondir"
            if not pointer.is_file():
                return own
            return (own / pointer.read_text(encoding="utf-8").strip()).resolve()
    return None


def add_parser(worktree_sub: argparse._SubParsersAction) -> None:
    parser = worktree_sub.add_parser(
        "scratch",
        help="Make a scratch folder for a record; the post-merge cleanup removes it once "
        "the record is closed",
    )
    parser.add_argument("record")


def cmd_scratch(args: argparse.Namespace, main: Path, held: Callable[[str], bool]) -> int:
    if not held(args.record):
        print(f"worktree scratch: no record {args.record} in this ledger; name a record you hold")
        return 2
    name = f"{args.record}-{uuid.uuid4().hex[:8]}"
    print(make(main, SCRATCH, name, Owner("scratch", record=args.record)))
    return 0
