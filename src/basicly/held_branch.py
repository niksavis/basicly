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


def _unheld(main: Path, head: str, landed: str) -> str:
    kind = proof(main, head, landed)
    if kind == "ancestor":
        return ""
    merges = git(
        ["rev-list", "--merges", "--max-count=1", head, f"^{landed}"], cwd=main, check=False
    )
    if merges.returncode != 0 or merges.stdout.strip():
        return f"not its merge commit {merges.stdout.strip()[:12]}"
    return "" if kind else "not each of its commits"


def _claimed(main: Path, branch: str, prefix: str, owned: set[str]) -> str:
    if branch in owned:
        return "a lane record names it"
    if not branch.startswith(prefix):
        return f"it does not start with {prefix}"
    if branch in registered_worktrees(main).values():
        return "another folder uses it"
    return ""


def reclaim(main: Path, held: Held, prefix: str, owned: set[str]) -> str:
    kept = f"kept branch {held.branch}"
    if claim := _claimed(main, held.branch, prefix, owned):
        return f"{kept}: {claim}"
    ref = f"refs/heads/{held.branch}"
    head = _commit(main, ref)
    lacks = {shown: _unheld(main, head, sha) for shown, sha in _bases(main, held.base).items()}
    holder = next((shown for shown, lack in lacks.items() if not lack), "")
    if not head or not holder:
        said = "; ".join(f"{shown} holds its content, but {lack}" for shown, lack in lacks.items())
        return f"{kept}: {said or f'{held.base} names no branch'}"
    gone = git(["update-ref", "--no-deref", "-d", ref, head], cwd=main, check=False)
    if gone.returncode != 0:
        return f"{kept}: git refused to delete it: {(gone.stderr or gone.stdout).strip()}"
    git(["config", "--remove-section", f"branch.{held.branch}"], cwd=main, check=False)
    return f"deleted branch {held.branch} (was {head[:12]}): {holder} holds its commits"
