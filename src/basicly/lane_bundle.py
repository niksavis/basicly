from __future__ import annotations

from pathlib import Path

from . import held_branch, lane_lock, removal_log, worktree
from .checkout import git, git_common_dir

FOLDER = ".bundles"


def branches(main: Path) -> list[tuple[str, str, Path | None]]:
    form = "%(refname:short)%00%(objectname)%00%(worktreepath)"
    done = git(["for-each-ref", f"--format={form}", "refs/heads/harness/"], cwd=main, check=False)
    found = []
    for line in (done.stdout or "").splitlines():
        branch, head, path = [*line.split("\0"), "", ""][:3]
        found.append((branch, head, Path(path) if path else None))
    return found


def bundle_heads(main: Path, target: Path) -> str:
    done = git(["bundle", "list-heads", str(target)], cwd=main, check=False)
    return done.stdout if done.returncode == 0 else ""


def _make(main: Path, draft: Path, branch: str, head: str, since: str) -> None:
    argv = ["bundle", "create", str(draft), f"refs/heads/{branch}", f"^{since}"]
    made = git(argv, cwd=main, check=False)
    checked = git(["bundle", "verify", str(draft)], cwd=main, check=False)
    if made.returncode != 0 or checked.returncode != 0:
        raise RuntimeError(f"the bundle of {branch} was not made or did not verify")
    if f"{head} refs/heads/{branch}" not in bundle_heads(main, draft):
        raise RuntimeError(f"the bundle of {branch} does not hold {branch} at {head}")


def write(main: Path, branch: str, head: str, base: str) -> tuple[str, str]:
    read = git(["rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"], cwd=main, check=False)
    since = (read.stdout or "").strip()
    if read.returncode != 0 or not since:
        raise RuntimeError(f"cannot read {base} to bundle {branch} against it")
    root = worktree.worktrees_root(main)
    name = f"{branch.replace('/', '__')}-{head[:12]}-on-{since[:12]}.bundle"
    target = root / FOLDER / name
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_name(f"{target.name}.tmp")
    try:
        _make(main, draft, branch, head, since)
        draft.replace(target)
    finally:
        draft.unlink(missing_ok=True)
    return f"{root.name}/{FOLDER}/{target.name}", since


def _away(main: Path, lane: Path) -> str:
    if lane.exists():
        return ""
    for link in (git_common_dir(main) / "worktrees").glob("*/gitdir"):
        known = link.parent / link.read_text(encoding="utf-8").strip()
        if known.parent.resolve() == lane.resolve() and (link.parent / "modules").exists():
            return (
                "its folder is missing, and its submodules can hold commits that nothing else keeps"
            )
    return ""


def drop(main: Path, branch: str, head: str, lane: Path | None) -> str:
    if lane is not None:
        if held := _away(main, lane):
            return held
        with lane_lock.lifted(main, lane, branch):
            gone = git(["worktree", "remove", str(lane)], cwd=main, check=False)
        if gone.returncode != 0:
            return f"git worktree remove refused: {(gone.stderr or gone.stdout).strip()[:200]}"
    refused = held_branch.delete_proved(main, branch, head)
    return f"git did not delete {branch} at {head}: {refused}" if refused else ""


def forget(main: Path, branch: str) -> None:
    git(["config", "--remove-section", f"branch.{branch}"], cwd=main, check=False)
    for session in worktree.list_sessions(main):
        if session.branch == branch:
            worktree.session_file(session.name, main).unlink(missing_ok=True)


def stale(main: Path, remover: str) -> list[tuple[str, str]]:
    for session in worktree.list_sessions(main):
        lane_lock.release_missing(main, session.path, session.branch)
    git(["worktree", "prune"], cwd=main, check=False)
    unlogged = []
    for session in worktree.list_sessions(main):
        if Path(session.worktree_path).exists():
            continue
        ref = f"refs/heads/{session.branch}"
        if git(["rev-parse", "--verify", "--quiet", ref], cwd=main, check=False).returncode == 0:
            continue
        worktree.session_file(session.name, main).unlink(missing_ok=True)
        entry = removal_log.Removal("session", session.name, branch=session.branch, remover=remover)
        try:
            removal_log.write(git_common_dir(main), entry)
        except (OSError, RuntimeError) as exc:
            unlogged.append((session.branch, removal_log.missed_session(exc, session.name, entry)))
    return unlogged
