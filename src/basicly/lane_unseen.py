from __future__ import annotations

import ast
import os
import tempfile
from dataclasses import replace
from pathlib import Path

from . import lane_lock
from .checkout import git, git_common_dir
from .worktree_contents import RemovalVerdict

PLAIN = ("-c", "core.quotePath=true", "-c", "core.fsmonitor=false")
SAID = (
    "this lane can hold work that git status does not show, for example in a submodule that was "
    "checked out here, or in a file marked assume-unchanged or skip-worktree"
)
UNFINISHED = "this lane holds an unfinished git operation or its saved edits"
MARKS = ("rebase-merge", "rebase-apply", "sequencer", "BISECT_LOG", "BISECT_START")
STOPPED = "a sweep deletes no branch while a git operation can be stopped; look in"
HEADS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "MERGE_AUTOSTASH")


def _read(folder: Path, *args: str) -> list[str]:
    done = git([*PLAIN, *args], cwd=folder, check=False)
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout).strip())
    return [line for line in done.stdout.split("\n") if line]


def _plain(shown: str) -> str:
    return os.fsdecode(ast.literal_eval(f"b{shown}")) if shown.startswith('"') else shown


def _own_folder(lane: Path) -> Path:
    return Path(_read(lane, "rev-parse", "--absolute-git-dir")[0])


def _marks(own: Path, shared: Path) -> list[str]:
    held = {path.name for path in own.iterdir()}
    found = [mark for mark in (*MARKS, *HEADS) if mark in held]
    if found or not (shared / "reftable").is_dir():
        return found
    ask = (f"--git-dir={own}", "rev-parse", "--quiet", "--verify", "--symbolic-full-name")
    own_head = ("symbolic-ref", "--quiet", "HEAD")
    if git([f"--git-dir={own}", *own_head], cwd=own, check=False).returncode > 1:
        raise RuntimeError(own)
    asked = {head: git([*ask, head], cwd=own, check=False) for head in HEADS}
    if any(said.returncode not in {0, 1} for said in asked.values()):
        raise RuntimeError(own)
    return [
        head
        for head, said in asked.items()
        if said.returncode == 0 and not said.stdout.startswith("refs/")
    ]


def stopped(main: Path) -> str:
    shared = git_common_dir(main)
    made = shared / "worktrees"
    where = "the main checkout"
    try:
        names = sorted(path.name for path in made.iterdir()) if os.path.lexists(made) else []
        if found := _marks(shared, shared):
            return f"{STOPPED} {where}: {', '.join(found)}"
        for where in names:
            if (made / where).is_file():
                continue
            if found := _marks(made / where, shared):
                return f"{STOPPED} {where}: {', '.join(found)}"
    except OSError, RuntimeError:
        return f"{STOPPED} {where}: its git folder cannot be read"
    return ""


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
    rows = [row.partition("\t") for row in _read(lane, "ls-files", "--stage")]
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
    rows = _read(tree, "ls-files", "-v")
    marked = {row[2:] for row in rows if row[0] == "S" or row[0].islower()}
    if not marked:
        return False
    shared = tree / _read(tree, "rev-parse", "--git-common-dir")[0]
    with tempfile.TemporaryDirectory() as made:
        scratch = Path(made)
        head = _read(tree, "rev-parse", "HEAD")[0]
        (scratch / "HEAD").write_text(f"{head}\n", encoding="utf-8")
        (scratch / "commondir").write_text(f"{shared.resolve()}\n", encoding="utf-8")
        place = (f"--git-dir={scratch}", f"--work-tree={tree}")
        _read(tree, *place, "read-tree", "--no-sparse-checkout", "HEAD")
        if marked.difference(_read(tree, *place, "ls-files")):
            return True
        git([*PLAIN, *place, "update-index", "-q", "--refresh"], cwd=tree, check=False)
        shape = ("--name-status", "--no-renames", "--ignore-submodules=none")
        edits = [row.split("\t", 1) for row in _read(tree, *place, "diff-files", *shape)]
        return any(
            name in marked and (kind != "D" or not _absent(tree, _plain(name)))
            for kind, name in edits
        )


def reason(lane: Path) -> str:
    try:
        found = _marks(_own_folder(lane), git_common_dir(lane))
        told = [f"{UNFINISHED}: {', '.join(found)}"] if found else []
        if _submodule_used(lane) or _marked_edit(lane):
            told.append(SAID)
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
