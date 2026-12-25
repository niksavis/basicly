from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from .checkout import git, registered_worktrees
from .remote_branches import REMOTE

if TYPE_CHECKING:
    from .worktree_contents import RemovalVerdict


class Held(NamedTuple):
    branch: str
    landed: str


def unlanded_paths(main: Path, base: str, branch: str) -> tuple[str, ...] | None:

    fork = git(["merge-base", base, branch], cwd=main, check=False)
    if fork.returncode != 0 or not fork.stdout.strip():
        return None
    touched = git(
        ["diff", "--no-renames", "--name-only", fork.stdout.strip(), branch], cwd=main, check=False
    )
    against = git(["diff", "--no-renames", "--name-only", branch, base], cwd=main, check=False)
    if touched.returncode != 0 or against.returncode != 0:
        return None
    changed = {line for line in touched.stdout.splitlines() if line.strip()}
    differs = {line for line in against.stdout.splitlines() if line.strip()}
    return tuple(sorted(changed & differs))


def _landing(main: Path, held: str, base: str) -> tuple[str, str]:
    found, missing = "", None
    for ref in (base, f"{REMOTE}/{base}"):
        known = git(
            ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd=main, check=False
        )
        if known.returncode != 0:
            continue
        found, missing = ref, unlanded_paths(main, ref, held)
        if missing == ():
            return ref, ""
    if missing is None:
        return "", f"it could not be compared with {found or base}"
    return "", (
        f"{found} does not hold {len(missing)} path(s) it changed, so it is not merged: "
        f"{', '.join(missing)}"
    )


def prove(
    main: Path,
    worktree: Path,
    branch: str | None,
    base: str | None,
    contents: Callable[[Path], RemovalVerdict],
) -> Held | None:
    registered = {path.resolve(): ref for path, ref in registered_worktrees(main).items()}
    held = registered.get(worktree.resolve(), branch)
    if held == branch:
        return None
    landed, reason = "", "a folder on no branch can hold commits that nothing else keeps"
    if held:
        landed, reason = _landing(main, held, base) if base else ("", "its lane names no base")
    verdict = contents(worktree)
    if not reason and not verdict.may_remove:
        reason = f"its tree is not clean:\n{verdict.holds}"
    if reason or not held:
        shown = f"its registered branch is {held!r}" if held else "it holds no branch"
        raise SystemExit(f"cleanup refuses {worktree}: {shown}, expected {branch!r}, and {reason}")
    return Held(held, landed)


def reclaim(main: Path, held: Held, prefix: str, owned: set[str], drop: Callable[..., str]) -> str:
    if held.branch in owned:
        return f"kept branch {held.branch}: a lane record names it"
    if not held.branch.startswith(prefix):
        return f"kept branch {held.branch}: it does not start with {prefix}"
    head = git(["rev-parse", "--short", f"refs/heads/{held.branch}"], cwd=main, check=False)
    if kept := drop(main, held.branch, held.landed, force=False):
        return f"kept branch {held.branch}: {kept}"
    return f"deleted branch {held.branch} (was {head.stdout.strip()}): {held.landed} holds it"
