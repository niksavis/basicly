from __future__ import annotations

import ast
import os
import tempfile
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from .checkout import git, git_common_dir
from .worktree_contents import RemovalVerdict

PLAIN = ("-c", "core.quotePath=true", "-c", "core.fsmonitor=false")
SAID = (
    "this lane can hold work that git status does not show, for example in a submodule that was "
    "checked out here, or in a file marked assume-unchanged or skip-worktree"
)
UNFINISHED = "this lane holds an unfinished git operation or its saved edits"
MARKS = ("rebase-merge", "rebase-apply", "sequencer", "BISECT_LOG", "BISECT_START")
USED = "a stopped rebase or bisect can still need this branch; end it first, in"
USERS = (
    "rebase-merge/head-name",
    "rebase-merge/update-refs",
    "rebase-apply/head-name",
    "BISECT_START",
)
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


def _unfinished(lane: Path) -> list[str]:
    own = _own_folder(lane)
    found = [mark for mark in (*MARKS, *HEADS) if os.path.lexists(own / mark)]
    if found:
        return found
    ask = ("rev-parse", "--quiet", "--verify", "--symbolic-full-name")
    asked = {head: git([*ask, head], cwd=lane, check=False) for head in HEADS}
    return [
        head
        for head, said in asked.items()
        if said.returncode == 0 and not said.stdout.startswith("refs/")
    ]


def _held(folders: Iterable[Path]) -> str:
    for folder in folders:
        if not os.path.lexists(folder / ".git"):
            continue
        try:
            found = _unfinished(folder)
        except OSError, RuntimeError:
            return f"the state of the lane folder {folder.name} cannot be read"
        if found:
            return f"{UNFINISHED}: {', '.join(found)}"
    return ""


def needed(main: Path, branch: str, folders: Iterable[Path]) -> str:
    if held := _held(folders):
        return held
    shared = git_common_dir(main)
    names = {branch.encode(), f"refs/heads/{branch}".encode()}
    for folder in (shared, *sorted((shared / "worktrees").glob("*"))):
        for user in USERS:
            try:
                held = (folder / user).read_bytes().splitlines()
            except FileNotFoundError, NotADirectoryError:
                continue
            except OSError:
                held = list(names)
            if names.intersection(held):
                return f"{USED} {'the main checkout' if folder == shared else folder.name}"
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
        found = _unfinished(lane)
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
