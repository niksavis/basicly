from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

from .checkout import git, git_common_dir

REMOTE = "origin"
RECORDS = "basicly-worktrees"
DEFAULT_NAMES = frozenset({"main", "master"})
ANCESTOR = "ancestor"
EQUAL = "equal patch"
COPIED = "equal patch of each commit"
CONFIG = ("--no-replace-objects", "-c", "core.quotePath=true", "-c", "log.showRoot=true")
EVERY_PATH = ("--no-renames", "--ignore-submodules=none", "--no-ext-diff", "--no-color")
WHOLE_PATCH = (
    *EVERY_PATH,
    "--no-textconv",
    "--submodule=short",
    "--diff-algorithm=myers",
    "--inter-hunk-context=0",
    "--binary",
    "--full-index",
    "-U3",
)
SECTION = re.compile(rb"(?m)^(?=diff --git )")
PLACE = re.compile(rb"(?m)^(?:@@ [^@\n]* @@[^\n]*|index [0-9a-f]+\.\.[0-9a-f]+)")


class Verdict(NamedTuple):
    kind: str
    missing: tuple[str, ...] | None
    why: str


class Change(NamedTuple):
    sha: str
    parents: tuple[str, ...]
    names: frozenset[str]


def _read(main: Path, args: list[str]) -> str | None:
    done = git([*CONFIG, *args], cwd=main, check=False)
    return done.stdout if done.returncode == 0 else None


def commit_at(main: Path, ref: str) -> str:
    return (_read(main, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"]) or "").strip()


def _names(main: Path, old: str, new: str) -> set[str] | None:
    listed = _read(main, ["diff", *EVERY_PATH, "--name-only", old, new])
    return None if listed is None else set(filter(None, listed.split("\n")))


def _changes(main: Path, span: str) -> list[Change] | None:
    shape = [*EVERY_PATH, "--no-show-signature", "--cc", "--name-only", "--format=%x00%H %P"]
    listed = _read(main, ["log", *shape, span])
    if listed is None:
        return None
    found = []
    for block in listed.split("\0")[1:]:
        first, *names = block.split("\n")
        sha, *parents = first.split()
        found.append(Change(sha, tuple(parents), frozenset(filter(None, names))))
    return found


def _patch(main: Path, folder: str, old: str, new: str) -> bytes | None:
    target = Path(folder) / f"{old}-{new}"
    if not target.exists():
        made = _read(main, ["diff", *WHOLE_PATCH, f"--output={target}", old, new])
        if made is None or not target.exists():
            return None
        parts = SECTION.split(target.read_bytes())
        target.write_bytes(
            b"".join(p if b"\nGIT binary patch\n" in p else PLACE.sub(b"@", p) for p in parts)
        )
    return target.read_bytes() or None


def _same(main: Path, folder: str, ends: tuple[str, str], rivals: Iterable[Change]) -> bool:
    wanted = _patch(main, folder, *ends)
    return wanted is not None and any(
        _patch(main, folder, rival.parents[0], rival.sha) == wanted for rival in rivals
    )


def _undone(own: list[Change], copied: set[str], changed: set[str]) -> list[str]:
    found = {}
    for change in own:
        if change.sha in copied:
            continue
        kind = "merge commit " if len(change.parents) > 1 else ""
        for name in change.names - changed:
            found[name] = f"{name} (changed in {kind}{change.sha[:12]})"
        if not change.names and not kind:
            found[change.sha] = f"commit {change.sha[:12]} (it changes no file)"
    return [found[name] for name in sorted(found)]


def _decide(
    shown: str, missing: tuple[str, ...], undone: list[str], *, copied: bool, equal: bool
) -> Verdict:
    if copied:
        listed = f"{len(missing)} path(s) are different there now: {', '.join(missing)}"
        why = f"{shown} holds an equal patch of each of its commits, but {listed}"
        return Verdict(COPIED, missing, why) if missing else Verdict(EQUAL, (), "")
    if missing:
        why = (
            f"{shown} does not hold {len(missing)} path(s) it changed in the version of the "
            f"branch: {', '.join(missing)}; it did not land, or {shown} has other changes there"
        )
        return Verdict("", missing, why)
    if undone:
        why = (
            f"{shown} has no equal patch of {len(undone)} change(s) that the last commit of the "
            f"branch does not show against {shown}: {', '.join(undone)}; the branch took them "
            f"back, or they landed before the branch merged {shown}"
        )
        return Verdict("", (), why)
    if equal:
        return Verdict(EQUAL, (), "")
    why = f"its content is in no equal patch of {shown}: it landed in parts or with other changes"
    return Verdict("", (), why)


def _compare(main: Path, head: str, base: str, shown: str) -> Verdict | None:
    forks = (_read(main, ["merge-base", "--all", base, head]) or "").split()
    own, theirs = _changes(main, f"{base}..{head}"), _changes(main, f"{head}..{base}")
    against = _names(main, head, base)
    touched = [names for fork in forks if (names := _names(main, fork, head)) is not None]
    if own is None or theirs is None or against is None:
        return None
    if not forks or len(touched) != len(forks):
        return None
    changed = set.intersection(*touched)
    single = [change for change in theirs if len(change.parents) == 1 and change.names]
    plain = [change for change in own if len(change.parents) == 1]
    with tempfile.TemporaryDirectory() as folder:
        copied = {
            change.sha
            for change in plain
            if _same(
                main,
                folder,
                (change.parents[0], change.sha),
                [rival for rival in single if rival.names == change.names],
            )
        }
        rivals = [rival for rival in single if rival.names == changed]
        whole = len(forks) == 1 and _same(main, folder, (forks[0], head), rivals)
    every = len(copied) == len(plain)
    missing, undone = tuple(sorted(changed & against)), _undone(own, copied, changed)
    alone = every and len(plain) == len(own)
    return _decide(shown, missing, undone, copied=alone, equal=every or whole)


def judge(main: Path, head: str, base: str, shown: str) -> Verdict:
    head, base = commit_at(main, head), commit_at(main, base)
    if not head or not base:
        return Verdict("", None, f"Git cannot read its last commit or {shown}")
    if _read(main, ["merge-base", "--is-ancestor", head, base]) is not None:
        return Verdict(ANCESTOR, (), "")
    if (_read(main, ["rev-parse", "--is-shallow-repository"]) or "").strip() != "false":
        why = f"this clone has no full history to compare it with {shown}"
        return Verdict("", None, f"{why}; run git fetch --unshallow and clean up again")
    verdict = _compare(main, head, base, shown)
    if verdict is None:
        return Verdict("", None, f"it could not be compared with {shown}")
    if not verdict.why:
        return verdict
    return verdict._replace(why=f"{verdict.why}; read it with git log -p {base[:12]}..{head[:12]}")


def base_of(main: Path, branch: str) -> str:
    if branch in DEFAULT_NAMES:
        return "it has the name of a default branch"
    for path in sorted((git_common_dir(main) / RECORDS).glob("*.json")):
        try:
            base = json.loads(path.read_text(encoding="utf-8"))["base"]
        except OSError, ValueError, KeyError, TypeError:
            return f"the lane record {path.name} cannot be read, so its base is not known"
        if base in {branch, f"{REMOTE}/{branch}", f"refs/heads/{branch}"}:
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
