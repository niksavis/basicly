from __future__ import annotations

import ast
import os
import shlex
import tempfile
from collections.abc import Iterator
from pathlib import Path

from .checkout import git
from .worktree_contents import RemovalVerdict

FAULTS = (OSError, RuntimeError, ValueError)
PLAIN = ("-c", "core.quotePath=true", "-c", "core.fsmonitor=false")
THEN = "commit and push the work that is only there. This submodule keeps the lane also after that"
UNCHECKED = "the other files of this lane could not be checked"
LAST = "Save all of this first, because --force removes the lane and discards all of this"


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


def _data(place: Path) -> Path | None:
    where = (f"--git-dir={place}", f"--work-tree={place.parent}")
    done = git([*PLAIN, *where, "rev-parse", "--absolute-git-dir"], cwd=place.parent, check=False)
    return Path(done.stdout.rstrip("\n")).resolve() if done.returncode == 0 else None


def _stores(kept: Path) -> tuple[list[Path], list[Path]]:
    stores, lost, todo = [], [], [kept]
    while todo:
        folder = todo.pop()
        held = [folder / name for name in _entries(folder) or ()]
        if folder / "HEAD" in held and _data(folder):
            stores.append(folder)
        elif all(path.is_dir() for path in held):
            todo += held
        else:
            lost.append(folder)
    return sorted(stores), lost


def _checked_out(lane: Path, shown: str, data: Path | None) -> str:
    if data is None:
        return (
            f"the data of submodule {shown} cannot be read. Copy the files that you need out of "
            f"the folder of the lane, {lane}"
        )
    return (
        f"submodule {shown} was checked out in this lane, and basicly does not look for "
        f"unsaved work in it. Run git in the folder {shown}, then {THEN}"
    )


def _submodules(lane: Path) -> Iterator[str]:
    named: set[str] = set()
    known: set[Path | None] = set()
    for line in _read(lane, "ls-files", "--stage"):
        entry, _, shown = line.partition("\t")
        held = _entries(lane / _plain(shown)) if entry.startswith("160000 ") else None
        if held and ".git" in held:
            data = _data(lane / _plain(shown) / ".git")
            named.add(_plain(shown))
            known.add(data)
            yield _checked_out(lane, shown, data)
        elif held:
            yield (
                f"the folder of submodule {shown} holds files that git status does not show; "
                "move the files that you need out of it and empty the folder"
            )
    kept = Path(_read(lane, "rev-parse", "--absolute-git-dir")[0]) / "modules"
    if _entries(kept) is None:
        return
    stores, lost = _stores(kept)
    for store in stores:
        if store.resolve() not in known:
            way = shlex.join(["git", f"--git-dir={store}", f"--work-tree={store}"])
            yield (
                f"submodule {store.relative_to(kept).as_posix()} was checked out in this lane, "
                f"and basicly does not look for unsaved work in it. Run git as `{way}`, "
                f"then {THEN}"
            )
    if any(folder.relative_to(kept).as_posix() not in named for folder in lost):
        yield (
            "submodule data of this lane cannot be read, so basicly cannot name the submodule. "
            f"Copy what you need out of the folder of the lane, {lane}, and out of {kept}"
        )
    if not (stores or lost or named):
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


def _edits(lane: Path) -> Iterator[str]:
    for name in _hidden(lane):
        yield (
            f"{name} has an edit that git status does not show, because it is marked "
            "assume-unchanged or skip-worktree"
        )


def _told(found: Iterator[str]) -> list[str]:
    lines = []
    try:
        while line := next(found, ""):
            lines.append(line)
    except FAULTS as exc:
        lines.append(f"git could not list what git status does not show: {exc}")
    return lines


def _status(lane: Path) -> str:
    try:
        return "\n".join(_read(lane, "status", "--porcelain"))
    except FAULTS:
        return UNCHECKED


def reason(lane: Path, seen: str | None = None) -> str:
    found = [*_told(_submodules(lane)), *_told(_edits(lane))]
    if not found:
        return ""
    if seen := _status(lane) if seen is None else seen:
        found.append(f"also in this lane:\n{seen}")
    return "\n".join([*found, LAST])


def judged(verdict: RemovalVerdict, lane: Path) -> RemovalVerdict:
    seen = UNCHECKED if verdict.indeterminate else verdict.holds
    unseen = reason(lane, "" if verdict.may_remove else seen)
    return RemovalVerdict(False, unseen, True) if unseen else verdict
