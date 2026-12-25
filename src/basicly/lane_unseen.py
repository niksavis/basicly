from __future__ import annotations

import ast
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

from .checkout import git

FAULTS = (OSError, RuntimeError, ValueError)
PLAIN = ("-c", "core.quotePath=true", "-c", "core.fsmonitor=false")
THEN = (
    "commit and push the work that is only there. After that the removal needs --force, which "
    "discards all work that is still in the lane"
)


def _read(folder: Path, *args: str) -> list[str]:
    done = git([*PLAIN, *args], cwd=folder, check=False)
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout).strip().split("\n")[0])
    return [line for line in done.stdout.split("\n") if line]


def _plain(shown: str) -> str:
    return os.fsdecode(ast.literal_eval(f"b{shown}")) if shown.startswith('"') else shown


def _entries(folder: Path) -> list[str] | None:
    try:
        return sorted(path.name for path in folder.iterdir())
    except FileNotFoundError:
        return None


def _stores(folder: Path) -> Iterator[Path]:
    for child in (folder / name for name in _entries(folder) or ()):
        if (child / "HEAD").exists() or (child / "objects").exists():
            yield child
        elif child.is_dir():
            yield from _stores(child)


def _submodules(lane: Path) -> Iterator[str]:
    named = set()
    for line in _read(lane, "ls-files", "--stage"):
        entry, _, shown = line.partition("\t")
        held = _entries(lane / _plain(shown)) if entry.startswith("160000 ") else None
        if held and ".git" in held:
            named.add(_plain(shown))
            yield (
                f"submodule {shown} was checked out in this lane, and basicly does not look for "
                f"unsaved work in it. Run git in the folder {shown}, then {THEN}"
            )
        elif held:
            yield (
                f"the folder of submodule {shown} holds files that git status does not show; "
                "move the files that you need out of it and empty the folder"
            )
    kept = Path(_read(lane, "rev-parse", "--absolute-git-dir")[0]) / "modules"
    if _entries(kept) is None:
        return
    stores = {store.relative_to(kept).as_posix(): store for store in _stores(kept)}
    for name, store in stores.items():
        if name not in named:
            yield (
                f"submodule {name} was checked out in this lane, and basicly does not look for "
                f"unsaved work in it. Run git as `git --git-dir={store} --work-tree={store}`, "
                f"then {THEN}"
            )
    if not stores and not named:
        yield f"a submodule was checked out in this lane, and {kept} does not say which one"


def _absent(tree: Path, name: str) -> bool:
    path = tree / name
    if os.path.lexists(path):
        return False
    while not os.path.lexists(path):
        path = path.parent
    return path.is_dir() and not path.is_symlink()


def _hidden(tree: Path) -> list[str]:
    if not any(row[0] == "S" or row[0].islower() for row in _read(tree, "ls-files", "-v")):
        return []
    shared = tree / _read(tree, "rev-parse", "--git-common-dir")[0]
    with tempfile.TemporaryDirectory() as made:
        scratch = Path(made)
        head = _read(tree, "rev-parse", "HEAD")[0]
        (scratch / "HEAD").write_text(f"{head}\n", encoding="utf-8")
        (scratch / "commondir").write_text(f"{shared.resolve()}\n", encoding="utf-8")
        place = (f"--git-dir={scratch}", f"--work-tree={tree}")
        _read(tree, *place, "read-tree", "--no-sparse-checkout", "HEAD")
        git([*PLAIN, *place, "update-index", "-q", "--refresh"], cwd=tree, check=False)
        shape = ("--name-status", "--no-renames", "--ignore-submodules=none")
        rows = [row.split("\t", 1) for row in _read(tree, *place, "diff-files", *shape)]
        return [name for kind, name in rows if kind != "D" or not _absent(tree, _plain(name))]


def reason(lane: Path) -> str:
    try:
        edits = (
            f"{name} has an edit that git status does not show, because it is marked "
            "assume-unchanged or skip-worktree"
            for name in _hidden(lane)
        )
        return "\n".join([*_submodules(lane), *edits])
    except FAULTS as exc:
        return f"git could not list what git status does not show: {exc}"
