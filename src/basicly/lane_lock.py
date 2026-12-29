from __future__ import annotations

import re
import shlex
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import lane_meta, live_process
from .checkout import git

MARK = "basicly lane: "
SESSION = re.compile(r"claude (?:agent|session) .{1,255} \(pid ([0-9]{1,10})(?: start .{1,255})?\)")
MINIMUM_GIT = (2, 33)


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


def _reason(main: Path, path: Path) -> str | None:
    wanted, here = path.resolve(), False
    for line in git(["worktree", "list", "--porcelain"], cwd=main).stdout.splitlines():
        key, _, value = line.partition(" ")
        if key == "worktree":
            here = Path(value).resolve() == wanted
        elif here and key == "locked":
            return value
    return None


def _free(main: Path, reason: str, branch: str | None) -> bool:
    if ended := SESSION.fullmatch(reason):
        return not live_process.alive(int(ended[1]))
    if branch is None or not reason.startswith(MARK):
        return False
    meta = lane_meta.read(main, branch)
    return meta is None or reason == f"{MARK}{meta.record}"


def held_by_other(main: Path, path: Path, branch: str | None) -> bool:
    reason = _reason(main, path)
    return reason is not None and not _free(main, reason, branch)


def refusal(main: Path, path: Path, branch: str | None) -> str:
    reason = _reason(main, path)
    if reason is None or _free(main, reason, branch):
        return ""
    if moved := mismatch(main, path, branch):
        return moved
    if SESSION.fullmatch(reason):
        return f"locked by a live session: {reason}; end that session, then clean up again"
    return (
        f"locked by its owner ({reason or 'no reason given'}); when the owner needs it no more, "
        f"run: git worktree unlock {shlex.quote(str(path))}"
    )


def mismatch(main: Path, path: Path, branch: str | None) -> str:
    reason = _reason(main, path)
    if reason is None or not reason.startswith(MARK) or _free(main, reason, branch):
        return ""
    return (
        f"locked as {reason!r}, which does not match its record; "
        f"run: git worktree unlock {shlex.quote(str(path))}"
    )


@contextmanager
def lifted(main: Path, path: Path, branch: str | None) -> Iterator[None]:
    reason = _reason(main, path)
    if reason is None or not _free(main, reason, branch):
        yield
        return
    git(["worktree", "unlock", str(path)], cwd=main)
    try:
        yield
    finally:
        if path.exists():
            _lock_again(main, path, reason)


def _lock_again(main: Path, path: Path, reason: str) -> None:
    argv = ["worktree", "lock", "--reason", reason, str(path)]
    if git(argv, cwd=main, check=False).returncode != 0:
        print(
            f"warning: lane {path.name} is left without its basicly lock; "
            f"run: {shlex.join(['git', *argv])}",
            file=sys.stderr,
        )


def release_missing(main: Path, path: Path, branch: str | None) -> None:
    reason = _reason(main, path)
    if not path.exists() and reason is not None and _free(main, reason, branch):
        git(["worktree", "unlock", str(path)], cwd=main)
