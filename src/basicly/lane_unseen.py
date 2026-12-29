from __future__ import annotations

import ast
import os
import shlex
import tempfile
from dataclasses import replace
from pathlib import Path

from . import lane_lock
from .checkout import git, git_common_dir, registered_worktrees
from .stopped_git import PLAIN, marks, read, stopped
from .worktree_contents import RemovalVerdict

SAID = (
    "this lane can hold work that git status does not show, for example in a submodule that was "
    "checked out here, or in a file marked assume-unchanged or skip-worktree"
)
UNFINISHED = "this lane holds an unfinished git operation or its saved edits"


def _plain(shown: str) -> str:
    return os.fsdecode(ast.literal_eval(f"b{shown}")) if shown.startswith('"') else shown


def _own_folder(lane: Path) -> Path:
    return Path(read(lane, "rev-parse", "--absolute-git-dir")[0])


def forget_missing(main: Path, lanes: list[tuple[Path, str | None]], *, force: bool = False) -> str:
    told = stopped(main)
    if told and not force:
        return told
    for path, branch in lanes:
        lane_lock.release_missing(main, path, branch)
        if told:
            git(["worktree", "remove", "--force", str(path)], cwd=main, check=False)
    if not told:
        git(["worktree", "prune"], cwd=main, check=False)
    return ""


def _submodule_used(lane: Path) -> bool:
    if os.path.lexists(_own_folder(lane) / "modules"):
        return True
    rows = [row.partition("\t") for row in read(lane, "ls-files", "--stage")]
    folders = [lane / _plain(shown) for entry, _, shown in rows if entry.startswith("160000 ")]
    return any(os.path.lexists(folder) and any(folder.iterdir()) for folder in folders)


def _absent(tree: Path, name: str) -> bool:
    path = tree / name
    if os.path.lexists(path):
        return False
    while not os.path.lexists(path):
        path = path.parent
    return path.is_dir() and not path.is_symlink()


def _marked_edit(tree: Path) -> bool:
    rows = read(tree, "ls-files", "-v")
    marked = {row[2:] for row in rows if row[0] == "S" or row[0].islower()}
    if not marked:
        return False
    shared = tree / read(tree, "rev-parse", "--git-common-dir")[0]
    with tempfile.TemporaryDirectory() as made:
        scratch = Path(made)
        head = read(tree, "rev-parse", "HEAD")[0]
        (scratch / "HEAD").write_text(f"{head}\n", encoding="utf-8")
        (scratch / "commondir").write_text(f"{shared.resolve()}\n", encoding="utf-8")
        place = (f"--git-dir={scratch}", f"--work-tree={tree}")
        read(tree, *place, "read-tree", "--no-sparse-checkout", "HEAD")
        if marked.difference(read(tree, *place, "ls-files")):
            return True
        git([*PLAIN, *place, "update-index", "-q", "--refresh"], cwd=tree, check=False)
        shape = ("--name-status", "--no-renames", "--ignore-submodules=none")
        edits = [row.split("\t", 1) for row in read(tree, *place, "diff-files", *shape)]
        return any(
            name in marked and (kind != "D" or not _absent(tree, _plain(name)))
            for kind, name in edits
        )


def nested(lane: Path) -> str:
    here = lane.resolve()
    inner = [path for path in registered_worktrees(lane) if here in path.resolve().parents]
    found = next((path for path in inner if path.exists()), None)
    if found is None:
        return ""
    place, held = shlex.quote(str(found)), lane_lock.reason(lane, found)
    locked = "" if held is None else f" (locked: {held})"
    unlock = "" if held is None else f"git worktree unlock {place} && "
    return (
        f"another worktree lies in this lane: {found}{locked}; when you need nothing from it, "
        f"run: {unlock}git worktree remove {place}"
    )


def reason(lane: Path) -> str:
    try:
        found = marks(_own_folder(lane), git_common_dir(lane))
        told = [f"{UNFINISHED}: {', '.join(found)}"] if found else []
        if _submodule_used(lane) or _marked_edit(lane):
            told.append(SAID)
        if inner := nested(lane):
            told.append(inner)
        return "\n".join(told)
    except OSError, RuntimeError, ValueError:
        return SAID


def judged(verdict: RemovalVerdict, lane: Path) -> RemovalVerdict:
    unseen = reason(lane)
    if not unseen:
        return verdict
    if verdict.may_remove:
        return RemovalVerdict(False, unseen, True)
    return replace(verdict, holds=f"{verdict.holds}\n{unseen}")
