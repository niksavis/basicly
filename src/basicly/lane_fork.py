from __future__ import annotations

from pathlib import Path

from . import lefthook_binary
from .checkout import git, main_checkout


def fork_point(name: str, base: str, repo_root: Path | str | None) -> tuple[str, str, list[str]]:

    lefthook_binary.refuse_older(main_checkout(repo_root), f"worktree {name!r} was not created")
    start, left_out = upstream(name, base, repo_root)
    head = git(["rev-parse", "--short", start], cwd=repo_root).stdout.strip()
    return start, head, left_out


def upstream(name: str, base: str, repo_root: Path | str | None) -> tuple[str, list[str]]:

    tracked = git(
        ["rev-parse", "--abbrev-ref", "--symbolic-full-name", f"{base}@{{upstream}}"],
        cwd=repo_root,
        check=False,
    )
    upstream = tracked.stdout.strip()
    if tracked.returncode != 0 or not upstream:
        return base, []
    remote = git(["config", f"branch.{base}.remote"], cwd=repo_root, check=False).stdout.strip()
    merge = git(["config", f"branch.{base}.merge"], cwd=repo_root, check=False).stdout.strip()
    fetched = git(["fetch", "--quiet", remote, merge], cwd=repo_root, check=False)
    if fetched.returncode != 0:
        detail = (fetched.stderr or fetched.stdout).strip()
        raise SystemExit(
            f"worktree {name!r} was not created: git fetch {remote} {merge} failed, so "
            f"{upstream} may be older than the remote and local {base} may hold commits "
            f"that are not on it: {detail}. Fix the fetch, then run "
            f"`basicly worktree create {name} --base {base} --record RECORD` again"
        )
    ahead = git(["log", "--format=%h %s", f"{upstream}..{base}"], cwd=repo_root)
    return upstream, [line for line in ahead.stdout.splitlines() if line]


def announce(base: str, start: str, base_head: str, left_out: list[str]) -> None:

    if start != base:
        print(f"  forked from {start} @ {base_head}, fetched now, not from local {base}")
    if left_out:
        print(f"  left out {len(left_out)} local commit(s) of {base} that {start} lacks:")
    for line in left_out:
        print(f"    {line}")
