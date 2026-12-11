from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import lane_meta
from .checkout import git

MARK = "basicly lane: "


def add_options(meta: lane_meta.LaneMeta | None) -> list[str]:
    return ["--lock", "--reason", f"{MARK}{meta.record}"] if meta else []


def _reason(main: Path, path: Path) -> str | None:
    wanted, here = path.resolve(), False
    for line in git(["worktree", "list", "--porcelain"], cwd=main).stdout.splitlines():
        key, _, value = line.partition(" ")
        if key == "worktree":
            here = Path(value).resolve() == wanted
        elif here and key == "locked":
            return value
    return None


def _own(main: Path, reason: str, branch: str | None) -> bool:
    meta = lane_meta.read(main, branch) if branch else None
    return meta is not None and reason == f"{MARK}{meta.record}"


def held_by_other(main: Path, path: Path, branch: str | None) -> bool:
    reason = _reason(main, path)
    return reason is not None and not _own(main, reason, branch)


@contextmanager
def lifted(main: Path, path: Path, branch: str | None) -> Iterator[None]:
    reason = _reason(main, path)
    if reason is None or not _own(main, reason, branch):
        yield
        return
    git(["worktree", "unlock", str(path)], cwd=main)
    try:
        yield
    finally:
        if path.exists():
            git(["worktree", "lock", "--reason", reason, str(path)], cwd=main, check=False)


def release_missing(main: Path, path: Path, branch: str | None) -> None:
    reason = _reason(main, path)
    if not path.exists() and reason is not None and _own(main, reason, branch):
        git(["worktree", "unlock", str(path)], cwd=main)
