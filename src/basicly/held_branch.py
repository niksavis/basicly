from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from .checkout import git, git_common_dir, registered_worktrees
from .landed import REMOTE, base_of, commit_at, judge

if TYPE_CHECKING:
    from .worktree_contents import RemovalVerdict


class Held(NamedTuple):
    branch: str
    base: str


def _proof(main: Path, base: str) -> tuple[str, str, str]:
    name = base.removeprefix(f"{REMOTE}/")
    on_origin = f"{REMOTE}/{name}"
    if sha := commit_at(main, f"refs/remotes/{on_origin}"):
        return on_origin, sha, ""
    if git(["remote", "get-url", REMOTE], cwd=main, check=False).returncode == 0:
        fetch = f"git fetch {REMOTE} {name}:refs/remotes/{on_origin}"
        lack = f"{on_origin} is not known here, so push {name}, run {fetch} and clean up again"
        return on_origin, "", lack
    sha = commit_at(main, f"refs/heads/{base}")
    return base, sha, "" if sha else f"its base {base} names no branch"


def _unshared(main: Path, head: str, base: str, shown: str) -> str:
    if shown == base or not judge(main, head, f"refs/heads/{base}", base).held:
        return ""
    return f"; {base} holds it, so push {base} and clean up again"


def holding_base(main: Path, branch: str, base: str | None) -> tuple[str, str]:
    if not base:
        attached = git(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=main, check=False)
        base = attached.stdout.strip()
    if not base:
        return "", "no lane record names its base, and the main checkout is on no branch"
    shown, sha, lack = _proof(main, base)
    if lack:
        return "", lack
    head = f"refs/heads/{branch}"
    verdict = judge(main, head, sha, shown)
    if verdict.held:
        return shown, ""
    return "", f"{verdict.why}{_unshared(main, head, base, shown)}"


def by_hand(branch: str, lack: str) -> str:
    step = lack.replace("clean up again", f"run git branch -d {branch}")
    return f"{step}; when you need none of it, run git branch -D {branch}"


def _unlanded(main: Path, held: str, base: str | None) -> str:
    base = base or ""
    refs = {base: f"refs/heads/{base}", f"{REMOTE}/{base}": f"refs/remotes/{REMOTE}/{base}"}
    bases = {shown: sha for shown, ref in refs.items() if (sha := commit_at(main, ref))}
    if not bases:
        return f"the base {base!r} of its lane names no branch"
    found = [judge(main, f"refs/heads/{held}", sha, shown) for shown, sha in bases.items()]
    if any(verdict.missing == () for verdict in found):
        return ""
    return found[-1].why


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


def _in_use(main: Path, branch: str) -> bool:
    if branch in registered_worktrees(main).values():
        return True
    common = git_common_dir(main)
    marks = ("rebase-merge/head-name", "rebase-merge/update-refs", "rebase-apply/head-name")
    files = (
        folder / mark
        for folder in (common, *common.glob("worktrees/*"))
        for mark in (*marks, "BISECT_START")
    )
    return any(
        {branch, f"refs/heads/{branch}"}
        & set(path.read_text(encoding="utf-8", errors="replace").splitlines())
        for path in files
        if path.is_file()
    )


def delete_proved(main: Path, branch: str, proved: str) -> str:
    if needed := base_of(main, branch):
        return needed
    if _in_use(main, branch):
        return "another folder uses it"
    command = ["update-ref", "--no-deref", "-d", f"refs/heads/{branch}", proved]
    gone = git(command, cwd=main, check=False)
    if gone.returncode != 0:
        return (gone.stderr or gone.stdout).strip() or f"git ended with {gone.returncode}"
    git(["config", "--remove-section", f"branch.{branch}"], cwd=main, check=False)
    return ""


def _claimed(main: Path, branch: str, prefix: str, owned: set[str]) -> str:
    if branch in owned:
        return "a lane record names it"
    if not branch.startswith(prefix):
        return f"it does not start with {prefix}"
    if branch in registered_worktrees(main).values():
        return "another folder uses it"
    return base_of(main, branch)


def reclaim(main: Path, held: Held, prefix: str, owned: set[str]) -> str:
    kept = f"kept branch {held.branch}"
    if claim := _claimed(main, held.branch, prefix, owned):
        return f"{kept}: {claim}"
    head = commit_at(main, f"refs/heads/{held.branch}")
    holder, lack = holding_base(main, held.branch, held.base)
    if lack:
        return f"{kept}: {by_hand(held.branch, lack)}"
    if refused := delete_proved(main, held.branch, head):
        return f"{kept}: git refused to delete it: {refused}"
    return f"deleted branch {held.branch} (was {head[:12]}): {holder} holds its work"
