from __future__ import annotations

import json
import re
from pathlib import Path
from typing import NamedTuple

from .checkout import git, git_common_dir

REMOTE = "origin"
RECORDS = "basicly-worktrees"
DEFAULT_NAMES = frozenset({"main", "master"})
CONFIG = ("--no-replace-objects", "-c", "core.quotePath=true")
EVERY_PATH = ("--no-renames", "--ignore-submodules=none", "--no-ext-diff", "--no-color")
FORM = re.compile(rf"^(?:refs/)?(?:heads/|remotes/(?={REMOTE}/))?(?:{REMOTE}/)?")


class Verdict(NamedTuple):
    held: bool
    missing: tuple[str, ...] | None
    why: str


def _read(main: Path, args: list[str]) -> str | None:
    done = git([*CONFIG, *args], cwd=main, check=False)
    return done.stdout if done.returncode == 0 else None


def commit_at(main: Path, ref: str) -> str:
    return (_read(main, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"]) or "").strip()


def _names(main: Path, old: str, new: str) -> set[str] | None:
    listed = _read(main, ["diff", *EVERY_PATH, "--name-only", old, new])
    return None if listed is None else set(filter(None, listed.split("\n")))


def _missing(main: Path, head: str, base: str) -> tuple[str, ...] | None:
    forks = (_read(main, ["merge-base", "--all", base, head]) or "").split()
    against = _names(main, head, base)
    touched = [names for fork in forks if (names := _names(main, fork, head)) is not None]
    if not forks or against is None or len(touched) != len(forks):
        return None
    return tuple(sorted(set.intersection(*touched) & against))


def judge(main: Path, head: str, base: str, shown: str) -> Verdict:
    head, base = commit_at(main, head), commit_at(main, base)
    if not head or not base:
        return Verdict(False, None, f"Git cannot read its last commit or {shown}")
    if _read(main, ["merge-base", "--is-ancestor", head, base]) is not None:
        return Verdict(True, (), "")
    if (_read(main, ["rev-parse", "--is-shallow-repository"]) or "").strip() != "false":
        why = f"this clone has no full history to compare it with {shown}"
        return Verdict(False, None, f"{why}; run git fetch --unshallow and clean up again")
    missing = _missing(main, head, base)
    if missing is None:
        return Verdict(False, None, f"it could not be compared with {shown}")
    why = f"{shown} does not hold its last commit {head[:12]}"
    if merge := (_read(main, ["rev-list", "--merges", "--max-count=1", f"{base}..{head}"]) or ""):
        why = f"{why} and its merge commit {merge[:12]}"
    listed = (
        "a squash or a rebase landed its files, the branch took a change back, "
        "or its commits change no file"
    )
    if missing:
        listed = f"{shown} does not hold {len(missing)} path(s) it changed: {', '.join(missing)}"
    return Verdict(
        False, missing, f"{why}; {listed}; read it with git log -p {base[:12]}..{head[:12]}"
    )


def short(ref: str) -> str:
    return FORM.sub("", ref)


def default_unknown(main: Path) -> str:
    known = git(["remote", "get-url", REMOTE], cwd=main, check=False).returncode != 0
    if known or commit_at(main, f"refs/remotes/{REMOTE}/HEAD"):
        return ""
    return (
        f"it can be the default branch of {REMOTE}, which is not known here; "
        f"run git remote set-head {REMOTE} --auto "
        "and delete the branch by hand only when it is another one"
    )


def base_of(main: Path, branch: str) -> str:
    if branch in DEFAULT_NAMES:
        return "it has the name of a default branch"
    for path in sorted((git_common_dir(main) / RECORDS).glob("*.json")):
        try:
            base = json.loads(path.read_text(encoding="utf-8"))["base"]
            names = {base, short(base)}
        except OSError, ValueError, KeyError, TypeError:
            return f"the lane record {path.name} cannot be read, so its base is not known"
        if branch in names:
            return f"lane {path.stem} names it as its base"
    form = "--format=%(symref)%00%(refname)"
    listed = _read(main, ["for-each-ref", form, "refs/heads", "refs/remotes"])
    if listed is None:
        return "Git could not list the branches that name it"
    for line in listed.splitlines():
        target, _, name = line.partition("\0")
        if target in {f"refs/heads/{branch}", f"refs/remotes/{REMOTE}/{branch}"}:
            return f"{name} is another name of it"
    return ""
