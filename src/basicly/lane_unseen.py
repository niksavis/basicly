from __future__ import annotations

import ast
import os
import tempfile
from dataclasses import replace
from pathlib import Path

from .checkout import git
from .worktree_contents import RemovalVerdict

PLAIN = ("-c", "core.quotePath=true", "-c", "core.fsmonitor=false")
SAID = (
    "this lane can hold work that git cannot prove as saved, for example in a submodule that "
    "was checked out here, or in a file marked assume-unchanged or skip-worktree. Look into the "
    "lane and save what you need first. A removal with --force discards all of this, "
    "and it can delete the branch of the lane before it is merged"
)


def _read(folder: Path, *args: str) -> list[str]:
    done = git([*PLAIN, *args], cwd=folder, check=False)
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout).strip())
    return [line for line in done.stdout.split("\n") if line]


def _plain(shown: str) -> str:
    return os.fsdecode(ast.literal_eval(f"b{shown}")) if shown.startswith('"') else shown


def _submodule_used(lane: Path) -> bool:
    if os.path.lexists(Path(_read(lane, "rev-parse", "--absolute-git-dir")[0]) / "modules"):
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
        return SAID if _submodule_used(lane) or _marked_edit(lane) else ""
    except OSError, RuntimeError, ValueError:
        return SAID


def judged(verdict: RemovalVerdict, lane: Path) -> RemovalVerdict:
    unseen = reason(lane)
    if not unseen:
        return verdict
    if verdict.may_remove:
        return RemovalVerdict(False, unseen, True)
    return replace(verdict, holds=f"{verdict.holds}\n{unseen}")
