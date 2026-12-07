from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import lane_owner, tracker
from .checkout import git

BUNDLES = Path(".local/share/basicly/bundles")
BUNDLE_NAME = re.compile(r"harness-(.+)-[0-9a-f]{12}\.bundle")


@dataclass(frozen=True)
class Change:
    record: str
    upstream: str


@dataclass(frozen=True)
class Backup:
    name: str
    path: Path
    owner: str
    head: str = ""
    refusal: str = ""


def merged_change(main: Path, record: str, upstream: str) -> Change | str:
    refusal = tracker.open_refusal(main, record)
    if refusal:
        return refusal
    listed = git(["log", "--format=%s", upstream], cwd=main, check=False)
    if listed.returncode != 0 or not _of_record(listed.stdout.splitlines(), record):
        return f"{upstream} holds no commit whose subject ends with ({record})"
    return Change(record, upstream)


def _of_record(subjects: list[str], record: str) -> bool:
    return any(subject.endswith(f"({record})") for subject in subjects)


def is_merged_copy(main: Path, change: Change, ref: str) -> bool:
    cherry = git(["cherry", change.upstream, ref], cwd=main, check=False)
    marks = [line.split(" ", 1)[0] for line in cherry.stdout.splitlines()]
    if cherry.returncode != 0 or not marks or "+" in marks:
        return False
    listed = git(["log", "--format=%s", f"{change.upstream}..{ref}"], cwd=main, check=False)
    subjects = listed.stdout.splitlines()
    return (
        listed.returncode == 0
        and bool(subjects)
        and all(subject.endswith(f"({change.record})") for subject in subjects)
    )


def _bundle_head(main: Path, path: Path) -> str:
    heads = git(["bundle", "list-heads", str(path)], cwd=main, check=False)
    return heads.stdout.split(" ", 1)[0] if heads.returncode == 0 else ""


def backups(main: Path, home: Path, change: Change) -> list[Backup]:
    found = []
    for path in sorted((home / BUNDLES / main.name).glob("*.bundle")):
        head = _bundle_head(main, path) if BUNDLE_NAME.fullmatch(path.name) else ""
        if head and is_merged_copy(main, change, head):
            found.append(Backup(path.name, path, lane_owner.owner(path), head))
    return found
