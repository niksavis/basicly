from __future__ import annotations

import re
import shlex
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from . import lane_meta, live_process
from .checkout import git

MARK = "basicly lane: "
SESSION = re.compile(r"claude (?:agent|session) .{1,255} \(pid ([0-9]{1,10})(?: start .{1,255})?\)")
MINIMUM_GIT = (2, 33)
MOVED = (
    "\nThis folder is gone. If you moved it, do not unlock it: run git worktree repair <new path>"
)


def add_options(main: Path | str | None, meta: lane_meta.LaneMeta | None) -> list[str]:
    if meta is None:
        return []
    found = re.search(r"(\d+)\.(\d+)", git(["--version"], cwd=main).stdout)
    if found and (int(found[1]), int(found[2])) < MINIMUM_GIT:
        needed = ".".join(map(str, MINIMUM_GIT))
        raise SystemExit(
            f"basicly worktree create needs git {needed} or later to lock the lane; "
            f"this is git {found[0]}. Upgrade git, then run it again."
        )
    return ["--lock", "--reason", f"{MARK}{meta.record}"]


class _Lock(NamedTuple):
    reason: str
    on_branch: bool


def _lock(main: Path, path: Path) -> _Lock | None:
    wanted, here, on_branch = path.resolve(), False, False
    for line in git(["worktree", "list", "--porcelain"], cwd=main).stdout.splitlines():
        key, _, value = line.partition(" ")
        if key == "worktree":
            here, on_branch = Path(value).resolve() == wanted, False
        elif here and key == "branch":
            on_branch = True
        elif here and key == "locked":
            return _Lock(value, on_branch)
    return None


def _recorded(main: Path, lock: _Lock, branch: str | None) -> bool:
    meta = lane_meta.read(main, branch) if branch and lock.on_branch else None
    return meta is not None and lock.reason == f"{MARK}{meta.record}"


def _free(main: Path, lock: _Lock, branch: str | None) -> bool:
    if branch is None or not lock.on_branch:
        return False
    if session := SESSION.fullmatch(lock.reason):
        return live_process.ended(int(session[1]))
    if not lock.reason.startswith(MARK):
        return False
    return lane_meta.read(main, branch) is None or _recorded(main, lock, branch)


def reason(main: Path, path: Path) -> str | None:
    lock = _lock(main, path)
    return None if lock is None else lock.reason or "no reason given"


def left_over(main: Path, path: Path, branch: str | None) -> bool:
    lock = _lock(main, path)
    return lock is not None and _free(main, lock, branch) and not _recorded(main, lock, branch)


def held_by_other(main: Path, path: Path, branch: str | None) -> bool:
    lock = _lock(main, path)
    return lock is not None and not _free(main, lock, branch)


def refusal(main: Path, path: Path, branch: str | None) -> str:
    lock = _lock(main, path)
    released = _free if path.exists() else _recorded
    if lock is None or released(main, lock, branch):
        return ""
    gone = "" if path.exists() else MOVED
    if moved := mismatch(main, path, branch):
        return f"{moved}{gone}"
    who = "a session" if SESSION.fullmatch(lock.reason) else "its owner"
    return (
        f"locked by {who} ({lock.reason or 'no reason given'}); when that work has ended, "
        f"run: git worktree unlock {shlex.quote(str(path))}{gone}"
    )


def mismatch(main: Path, path: Path, branch: str | None) -> str:
    lock = _lock(main, path)
    if lock is None or not lock.reason.startswith(MARK) or _free(main, lock, branch):
        return ""
    why = "which does not match its record" if lock.on_branch else "and its folder holds no branch"
    return f"locked as {lock.reason!r}, {why}; run: git worktree unlock {shlex.quote(str(path))}"


@contextmanager
def lifted(main: Path, path: Path, branch: str | None) -> Iterator[None]:
    lock = _lock(main, path)
    if lock is None or not _free(main, lock, branch):
        yield
        return
    git(["worktree", "unlock", str(path)], cwd=main)
    try:
        yield
    finally:
        if path.exists():
            _lock_again(main, path, lock.reason)


def _lock_again(main: Path, path: Path, reason: str) -> None:
    argv = ["worktree", "lock", "--reason", reason, str(path)]
    if git(argv, cwd=main, check=False).returncode != 0:
        print(
            f"warning: lane {path.name} is left without its basicly lock; "
            f"run: {shlex.join(['git', *argv])}",
            file=sys.stderr,
        )


def release_missing(main: Path, path: Path, branch: str | None) -> None:
    lock = _lock(main, path)
    if not path.exists() and lock is not None and _recorded(main, lock, branch):
        git(["worktree", "unlock", str(path)], cwd=main)
