from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from .checkout import git, registered_worktrees
from .remote_branches import REMOTE, proof

if TYPE_CHECKING:
    from .worktree_contents import RemovalVerdict


class Held(NamedTuple):
    branch: str
    base: str


def _commit(main: Path, ref: str) -> str:
    found = git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd=main, check=False)
    return found.stdout.strip() if found.returncode == 0 else ""


def _bases(main: Path, base: str) -> dict[str, str]:
    refs = {base: f"refs/heads/{base}", f"{REMOTE}/{base}": f"refs/remotes/{REMOTE}/{base}"}
    return {shown: sha for shown, ref in refs.items() if (sha := _commit(main, ref))}


def unlanded_paths(main: Path, base: str, branch: str) -> tuple[str, ...] | None:

    base, branch = (
        _commit(main, f"refs/heads/{ref}") or _commit(main, ref) for ref in (base, branch)
    )
    if not base or not branch:
        return None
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


def _unlanded(main: Path, held: str, base: str | None) -> str:
    bases = _bases(main, base) if base else {}
    if not bases:
        return f"the base {base!r} of its lane names no branch"
    reason = ""
    for shown, landed in bases.items():
        missing = unlanded_paths(main, landed, f"refs/heads/{held}")
        if missing == ():
            return ""
        reason = (
            f"it could not be compared with {shown}"
            if missing is None
            else f"{shown} does not hold {len(missing)} path(s) it changed, so it is not merged: "
            f"{', '.join(missing)}"
        )
    return reason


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
    reason = "a folder on no branch can hold commits that nothing else keeps"
    if held:
        reason = _unlanded(main, held, base)
    verdict = contents(worktree)
    if not reason and not verdict.may_remove:
        reason = f"its tree is not clean:\n{verdict.holds}"
    if reason or not held or not base:
        shown = f"its registered branch is {held!r}" if held else "it holds no branch"
        raise SystemExit(f"cleanup refuses {worktree}: {shown}, expected {branch!r}, and {reason}")
    return Held(held, base)


def reclaim(main: Path, held: Held, prefix: str, owned: set[str]) -> str:
    kept = f"kept branch {held.branch}"
    if held.branch in owned:
        return f"{kept}: a lane record names it"
    if not held.branch.startswith(prefix):
        return f"{kept}: it does not start with {prefix}"
    head = _commit(main, f"refs/heads/{held.branch}")
    holders = [shown for shown, sha in _bases(main, held.base).items() if proof(main, head, sha)]
    if not head or not holders:
        return f"{kept}: {held.base} holds its content, but not each of its commits"
    gone = git(["branch", "-D", held.branch], cwd=main, check=False)
    if gone.returncode != 0:
        return f"{kept}: git refused to delete it: {(gone.stderr or gone.stdout).strip()}"
    return f"deleted branch {held.branch} (was {head[:12]}): {holders[0]} holds its commits"
