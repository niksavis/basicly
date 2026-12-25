from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from .checkout import git, git_common_dir, registered_worktrees
from .remote_branches import REMOTE, proof

if TYPE_CHECKING:
    from .worktree_contents import RemovalVerdict


EVERY_PATH = ("--no-renames", "--ignore-submodules=none", "--name-only")


class Held(NamedTuple):
    branch: str
    base: str


def commit_at(main: Path, ref: str) -> str:
    found = git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd=main, check=False)
    return found.stdout.strip() if found.returncode == 0 else ""


def _bases(main: Path, base: str) -> dict[str, str]:
    refs = {base: f"refs/heads/{base}", f"{REMOTE}/{base}": f"refs/remotes/{REMOTE}/{base}"}
    return {shown: sha for shown, ref in refs.items() if (sha := commit_at(main, ref))}


def _ends(main: Path, *refs: str) -> list[str]:
    return [commit_at(main, f"refs/heads/{ref}") or commit_at(main, ref) for ref in refs]


def _own_bases(main: Path, base: str | None) -> dict[str, str]:
    if not base:
        attached = git(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=main, check=False)
        base = attached.stdout.strip()
        return {base: commit_at(main, f"refs/heads/{base}")} if base else {}
    return _bases(main, base) or {base: commit_at(main, f"refs/remotes/{base}")}


def holding_base(main: Path, branch: str, base: str | None) -> str:
    head = commit_at(main, f"refs/heads/{branch}")
    refs = _own_bases(main, base)
    held = (shown for shown, sha in refs.items() if sha and proof(main, head, sha) == "ancestor")
    return next(held, "") if head else ""


def _net(main: Path, base: str, branch: str) -> tuple[set[str], set[str]] | None:
    if not base or not branch:
        return None
    fork = git(["merge-base", base, branch], cwd=main, check=False)
    if fork.returncode != 0 or not fork.stdout.strip():
        return None
    names = ["diff", *EVERY_PATH]
    touched = git([*names, fork.stdout.strip(), branch], cwd=main, check=False)
    against = git([*names, branch, base], cwd=main, check=False)
    if touched.returncode != 0 or against.returncode != 0:
        return None
    changed = {line for line in touched.stdout.splitlines() if line.strip()}
    differs = {line for line in against.stdout.splitlines() if line.strip()}
    return changed, differs


def unlanded_paths(main: Path, base: str, branch: str) -> tuple[str, ...] | None:
    net = _net(main, *_ends(main, base, branch))
    return None if net is None else tuple(sorted(net[0] & net[1]))


def _own_changes(main: Path, base: str, branch: str) -> dict[str, list[str]] | None:
    cherry = git(["cherry", base, branch], cwd=main, check=False)
    shape = ["--no-show-signature", "--cc", "--format=%x00%H"]
    log = git(["log", *EVERY_PATH, *shape, f"{base}..{branch}"], cwd=main, check=False)
    if cherry.returncode != 0 or log.returncode != 0:
        return None
    marks = {row[2:]: row[0] for row in cherry.stdout.splitlines() if row.strip()}
    found = {}
    for block in log.stdout.split("\0")[1:]:
        sha, *names = [line for line in block.splitlines() if line.strip()]
        if marks.get(sha) != "-" if names else sha in marks:
            found[sha] = names
    return found


def unheld_changes(main: Path, base: str, branch: str) -> tuple[str, ...] | None:
    base, branch = _ends(main, base, branch)
    net = _net(main, base, branch)
    own = None if net is None else _own_changes(main, base, branch)
    if net is None or own is None:
        return None
    changed, differs = net
    undone = {name: sha for sha, names in own.items() for name in names if name not in changed}
    if not changed and not undone:
        return tuple(f"commit {sha[:12]} (it changes no file)" for sha in own)
    same = "now the same as where the branch left the base"
    lost = (f"{name} (changed in {sha[:12]}, {same})" for name, sha in undone.items())
    return tuple(sorted([*(changed & differs), *lost]))


def _one_patch(main: Path, head: str, base: str) -> bool:
    fork = git(["merge-base", base, head], cwd=main, check=False).stdout.strip()
    author = ["-c", "user.name=basicly", "-c", "user.email=basicly@localhost"]
    whole = ["commit-tree", f"{head}^{{tree}}", "-p", fork, "-m", "the lane as one patch"]
    made = git([*author, *whole], cwd=main, check=False)
    return made.returncode == 0 and bool(proof(main, made.stdout.strip(), base))


def holding_content(main: Path, branch: str, base: str | None) -> tuple[str, str]:
    if not base:
        return (
            "",
            "no session record names its base, and the main checkout does not hold its commits",
        )
    head = commit_at(main, f"refs/heads/{branch}")
    reasons = []
    for shown, sha in _own_bases(main, base).items():
        if not sha:
            return "", f"its base {base} names no branch"
        missing = unheld_changes(main, sha, branch)
        if missing == () and (proof(main, head, sha) or _one_patch(main, head, sha)):
            return shown, ""
        if not missing:
            told = "could not be compared with" if missing is None else "is in no equal patch of"
            reasons.append(f"its content {told} {shown}")
            continue
        reasons.append(
            f"{shown} does not hold {len(missing)} path(s) it changed, so this work is not "
            f"landed and force would discard it: {', '.join(missing)}"
        )
    return "", reasons[0]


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
    return ""


def reclaim(main: Path, held: Held, prefix: str, owned: set[str]) -> str:
    kept = f"kept branch {held.branch}"
    if claim := _claimed(main, held.branch, prefix, owned):
        return f"{kept}: {claim}"
    ref = f"refs/heads/{held.branch}"
    head = commit_at(main, ref)
    lacks = {shown: _unheld(main, head, sha) for shown, sha in _bases(main, held.base).items()}
    holder = next((shown for shown, lack in lacks.items() if not lack), "")
    if not head or not holder:
        said = "; ".join(f"{shown} holds its content, but {lack}" for shown, lack in lacks.items())
        return f"{kept}: {said or f'{held.base} names no branch'}"
    if refused := delete_proved(main, held.branch, head):
        return f"{kept}: git refused to delete it: {refused}"
    return f"deleted branch {held.branch} (was {head[:12]}): {holder} holds its commits"
