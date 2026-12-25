from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from .checkout import git, git_common_dir, registered_worktrees
from .landed import ANCESTOR, COPIED, REMOTE, Verdict, base_of, commit_at, judge

if TYPE_CHECKING:
    from .worktree_contents import RemovalVerdict


class Held(NamedTuple):
    branch: str
    base: str


def _bases(main: Path, base: str) -> dict[str, str]:
    refs = {base: f"refs/heads/{base}", f"{REMOTE}/{base}": f"refs/remotes/{REMOTE}/{base}"}
    return {shown: sha for shown, ref in refs.items() if (sha := commit_at(main, ref))}


def _shared(bases: dict[str, str]) -> dict[str, str]:
    on_origin = {shown: sha for shown, sha in bases.items() if shown.startswith(f"{REMOTE}/")}
    return on_origin or bases


def _own_bases(main: Path, base: str | None) -> dict[str, str]:
    if not base:
        attached = git(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=main, check=False)
        base = attached.stdout.strip()
        return _shared(_bases(main, base)) if base else {}
    return _shared(_bases(main, base)) or {base: commit_at(main, f"refs/remotes/{base}")}


def _unshared(main: Path, head: str, base: str) -> str:
    bases = _bases(main, base)
    local = judge(main, head, bases.get(base, ""), base)
    if len(bases) == 1 or not local.kind or local.kind == COPIED:
        return ""
    return f"; {base} holds its work, so push {base} and clean up again"


def holding_base(main: Path, branch: str, base: str | None) -> str:
    refs = _own_bases(main, base)
    head = f"refs/heads/{branch}"
    held = (name for name, sha in refs.items() if judge(main, head, sha, name).kind == ANCESTOR)
    return next(held, "")


def _verdicts(main: Path, head: str, bases: dict[str, str]) -> dict[str, Verdict]:
    names: dict[str, list[str]] = {}
    for shown, sha in bases.items():
        names.setdefault(sha, []).append(shown)
    shown = {sha: " and ".join(named) for sha, named in names.items()}
    return {name: judge(main, head, sha, name) for sha, name in shown.items()}


def _holder(verdicts: dict[str, Verdict]) -> tuple[str, str]:
    held = (name for name, found in verdicts.items() if found.kind and found.kind != COPIED)
    if holder := next(held, ""):
        return holder, ""
    return "", "; ".join(found.why for found in verdicts.values())


def holding_content(main: Path, branch: str, base: str | None) -> tuple[str, str]:
    if not base:
        return (
            "",
            "no lane record names its base, and the main checkout is on no branch that holds "
            "its commits",
        )
    bases = {shown: sha for shown, sha in _own_bases(main, base).items() if sha}
    if not bases:
        return "", f"its base {base} names no branch"
    head = f"refs/heads/{branch}"
    holder, lack = _holder(_verdicts(main, head, bases))
    return holder, lack and f"{lack}{_unshared(main, head, base)}"


def _unlanded(main: Path, held: str, base: str | None) -> str:
    bases = _bases(main, base) if base else {}
    if not bases:
        return f"the base {base!r} of its lane names no branch"
    verdicts = _verdicts(main, f"refs/heads/{held}", bases)
    if any(found.missing == () for found in verdicts.values()):
        return ""
    return "; ".join(found.why for found in verdicts.values())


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
    bases = _bases(main, held.base)
    if not head or not bases:
        return f"{kept}: {held.base if head else held.branch} names no branch"
    holder, lack = _holder(_verdicts(main, head, _shared(bases)))
    if not holder:
        return f"{kept}: {lack}{_unshared(main, head, held.base)}"
    if refused := delete_proved(main, held.branch, head):
        return f"{kept}: git refused to delete it: {refused}"
    return f"deleted branch {held.branch} (was {head[:12]}): {holder} holds its work"
