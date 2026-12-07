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


def _merge_base(main: Path, upstream: str, ref: str) -> str:
    if git(["merge-base", "--is-ancestor", ref, upstream], cwd=main, check=False).returncode:
        return ""
    span = ["rev-list", "--ancestry-path", "--merges", "--reverse", f"{ref}..{upstream}"]
    merges = git(span, cwd=main, check=False).stdout.split()
    return f"{merges[0]}^1" if merges else ""


def _cherry_merged(main: Path, upstream: str, ref: str) -> bool:
    cherry = git(["cherry", upstream, ref], cwd=main, check=False)
    marks = [line.split(" ", 1)[0] for line in cherry.stdout.splitlines()]
    return cherry.returncode == 0 and bool(marks) and "+" not in marks


def is_merged_copy(main: Path, change: Change, ref: str) -> bool:
    base = _merge_base(main, change.upstream, ref)
    if not base and not _cherry_merged(main, change.upstream, ref):
        return False
    span = f"{base or change.upstream}..{ref}"
    listed = git(["log", "--no-merges", "--format=%s", span], cwd=main, check=False)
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
