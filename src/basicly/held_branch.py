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
    on_origin = f"{REMOTE}/{base.removeprefix(f'{REMOTE}/')}"
    if sha := commit_at(main, f"refs/remotes/{on_origin}"):
        return on_origin, sha, ""
    if git(["remote", "get-url", REMOTE], cwd=main, check=False).returncode == 0:
        return on_origin, "", f"{on_origin} is not known here"
    sha = commit_at(main, f"refs/heads/{base}")
    return base, sha, "" if sha else f"its base {base} names no branch"


def _unpushed(main: Path, head: str, base: str) -> str:
    name = base.removeprefix(f"{REMOTE}/")
    return name if judge(main, head, f"refs/heads/{name}", name).held else ""


def holding_base(main: Path, branch: str, base: str | None) -> tuple[str, str]:
    if not base:
        attached = git(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=main, check=False)
        base = attached.stdout.strip()
    head = commit_at(main, f"refs/heads/{branch}")
    read = f"read it with git log -p {head[:12]}"
    if not base:
        lack = "no lane record names its base, and the main checkout is on no branch"
        return "", f"{lack}; {read}"
    shown, sha, lack = _proof(main, base)
    verdict = judge(main, head, sha, shown)
    if not lack and verdict.held:
        return shown, ""
    why = f"{lack}; {read}" if lack else verdict.why
    name = _unpushed(main, head, base)
    return "", f"{why}; {name} holds it" if name else why


def next_step(main: Path, branch: str, base: str) -> str:
    if _in_use(main, branch):
        return ""
    forced = "when you need none of it, clean up again with --force"
    name = _unpushed(main, f"refs/heads/{branch}", base)
    if not name or git(["remote", "get-url", REMOTE], cwd=main, check=False).returncode != 0:
        return forced
    tracked = f"refs/remotes/{REMOTE}/{name}"
    fetch = "" if commit_at(main, tracked) else f", run git fetch {REMOTE} {name}:{tracked}"
    return f"push {name}{fetch} and clean up again; {forced}"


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


def _way_back(main: Path, held: str, branch: str, used: bool) -> str:
    said = f"\n--force removes nothing while the folder holds {held!r}"
    if used:
        return (
            f"{said}, and another folder uses {branch}; switch that folder to another branch first"
        )
    make = "" if commit_at(main, f"refs/heads/{branch}") else "-c "
    lost = f"--force then also deletes {branch}, with each commit that is not merged"
    return f"{said}; run git switch {make}{branch} in it first. {lost}"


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
        used = branch in registered.values()
        back = _way_back(main, held, branch, used) if held and branch else ""
        reason = f"its tree is not clean:\n{verdict.holds}{back}"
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
        return f"{kept}: {lack}"
    if refused := delete_proved(main, held.branch, head):
        return f"{kept}: git refused to delete it: {refused}"
    return f"deleted branch {held.branch} (was {head[:12]}): {holder} holds its work"
