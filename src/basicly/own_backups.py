from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import lane_owner, tracker
from .checkout import git, git_common_dir

BUNDLES = Path(".local/share/basicly/bundles")
PRESERVED = "basicly-preserved"
MANIFEST = "manifest.json"
OTHER_WORK = "its commits are not known here or belong to another record"
BUNDLE_NAME = re.compile(r"harness-(.+)-[0-9a-f]{12}\.bundle")
PRESERVED_NAME = re.compile(r"(.+)-[0-9a-f]{32}")


@dataclass(frozen=True)
class Change:
    record: str
    family: str
    version: int
    upstream: str


@dataclass(frozen=True)
class Backup:
    name: str
    path: Path
    owner: str
    head: str = ""
    refusal: str = ""


def family(lane: str) -> str:
    return re.sub(r"-\d+$", "", lane.removesuffix("--replay"))


def version(lane: str) -> int:
    match = re.search(r"-(\d+)$", lane.removesuffix("--replay"))
    return int(match[1]) if match else 1


def merged_change(main: Path, record: str, upstream: str) -> Change | str:
    held = tracker.landing_of(main, record)
    if isinstance(held, str):
        return held
    status, landing = held
    if status != "closed":
        return f"{record} is {status}, not closed"
    if not isinstance(landing, dict) or landing.get("status") != "ci-verified":
        return f"{record} has no ci-verified landing"
    lane, head = str(landing.get("lane") or ""), str(landing.get("head") or "")
    if not lane or not head:
        return f"the landing evidence of {record} names no lane or no commit"
    ancestor = ["merge-base", "--is-ancestor", head, upstream]
    if git(ancestor, cwd=main, check=False).returncode != 0:
        return f"{upstream} does not hold the landing commit {head[:12]} of {record}"
    return Change(record, family(lane), version(lane), upstream)


def is_older_version(main: Path, change: Change, lane: str, branch: str) -> bool:
    older = family(lane) == change.family and version(lane) < change.version
    return older and _only_of_record(main, change, branch)


def _only_of_record(main: Path, change: Change, ref: str) -> bool:
    span = ["--cherry-pick", "--right-only", f"{change.upstream}...{ref}"]
    listed = git(["log", "--format=%s", *span], cwd=main, check=False)
    subjects = listed.stdout.splitlines()
    return (
        listed.returncode == 0
        and bool(subjects)
        and all(subject.endswith(f"({change.record})") for subject in subjects)
    )


def _bundle_head(main: Path, path: Path) -> str:
    heads = git(["bundle", "list-heads", str(path)], cwd=main, check=False)
    return heads.stdout.split(" ", 1)[0] if heads.returncode == 0 else ""


def _covered(change: Change, lane: str) -> bool:
    return family(lane) == change.family and version(lane) <= change.version


def backups(main: Path, home: Path, change: Change) -> list[Backup]:
    found = []
    for path in sorted((home / BUNDLES / main.name).glob("*.bundle")):
        match = BUNDLE_NAME.fullmatch(path.name)
        if match and _covered(change, match[1]):
            head = _bundle_head(main, path)
            refusal = "" if head and _only_of_record(main, change, head) else OTHER_WORK
            found.append(Backup(path.name, path, lane_owner.owner(path), head, refusal))
    for path in sorted((git_common_dir(main) / PRESERVED).glob("*")):
        match = PRESERVED_NAME.fullmatch(path.name)
        if match and path.is_dir() and not path.is_symlink() and _covered(change, match[1]):
            found.append(Backup(path.name, path, lane_owner.owner(path / MANIFEST)))
    return found
