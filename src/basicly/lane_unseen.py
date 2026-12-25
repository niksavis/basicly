from __future__ import annotations

import ast
import os
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

from .checkout import git, registered_worktrees, run

ASK_TIMEOUT_S = 30
SHOWN = 3
FAULTS = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)
PLAIN = ("-c", "core.quotePath=true", "-c", "core.fsmonitor=false")


def _read(folder: Path, *args: str) -> list[str]:
    done = git([*PLAIN, *args], cwd=folder, check=False)
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout).strip().split("\n")[0])
    return [line for line in done.stdout.split("\n") if line]


def _bare(store: Path, *args: str) -> list[str]:
    return _read(store, f"--git-dir={store}", f"--work-tree={store}", *args)


def _plain(shown: str) -> str:
    return os.fsdecode(ast.literal_eval(f"b{shown}")) if shown.startswith('"') else shown


def _git_folder(checkout: Path) -> Path:
    return Path(_read(checkout, "rev-parse", "--absolute-git-dir")[0])


def _stores(folder: Path) -> Iterator[Path]:
    if not folder.is_dir():
        return
    for child in sorted(path for path in folder.iterdir() if path.is_dir()):
        if (child / "HEAD").exists() or (child / "objects").exists():
            yield child
            yield from _stores(child / "modules")
        else:
            yield from _stores(child)


def _trees(top: Path) -> Iterator[Path]:
    yield top
    for line in _read(top, "ls-files", "--stage"):
        entry, _, shown = line.partition("\t")
        inner = top / _plain(shown)
        if entry.startswith("160000 ") and (inner / ".git").exists():
            yield from _trees(inner)


def _twins(lane: Path, name: Path) -> Iterator[Path]:
    for checkout in registered_worktrees(lane):
        if checkout.is_dir() and checkout.resolve() != lane.resolve():
            store = _git_folder(checkout) / "modules" / name
            if store.is_dir():
                yield store


def _listed(store: Path) -> tuple[set[str], list[str]]:
    listed, silent = set(), []
    for remote in _bare(store, "remote"):
        ask = ["git", f"--git-dir={store}", "ls-remote", remote]
        try:
            done = run(ask, cwd=store, check=False, timeout=ASK_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            silent.append(remote)
            continue
        if done.returncode != 0:
            silent.append(remote)
        listed.update(line.split("\t")[0] for line in done.stdout.split("\n"))
    return listed, silent


def _unheld(lane: Path, store: Path, name: Path) -> tuple[list[str], list[str]]:
    left = _bare(store, "rev-list", "--all", "--not", "--remotes")
    for twin in _twins(lane, name) if left else ():
        held = set(_bare(twin, "rev-list", "--all"))
        left = [sha for sha in left if sha not in held]
    listed, silent = _listed(store) if left else (set(), [])
    if known := [sha for sha in left if sha in listed]:
        still = set(_bare(store, "rev-list", "--all", "--not", "--remotes", *known))
        left = [sha for sha in left if sha in still]
    return left, silent


def _commits(lane: Path) -> Iterator[str]:
    root = _git_folder(lane) / "modules"
    stores = {store: store.relative_to(root) for store in _stores(root)}
    for tree in _trees(lane):
        if tree != lane and (tree / ".git").is_dir():
            stores[tree / ".git"] = tree.relative_to(lane)
    for store, name in stores.items():
        shown = "/".join(name.as_posix().split("/modules/"))
        try:
            left, silent = _unheld(lane, store, name)
        except FAULTS as exc:
            yield f"git could not read the commits of submodule {shown}: {exc}"
            continue
        if left:
            first = ", ".join(sha[:12] for sha in left[:SHOWN])
            asked = f" (no answer from {', '.join(silent)})" if silent else ""
            yield (
                f"submodule {shown} holds {len(left)} commit(s) that basicly found neither on a "
                f"remote of it{asked} nor in another checkout, newest first: {first}; push them "
                "from the submodule"
            )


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
        shape = ("--name-only", "--diff-filter=d", "--ignore-submodules=none")
        return _read(tree, *place, "diff-files", *shape)


def _edits(lane: Path) -> Iterator[str]:
    for tree in _trees(lane):
        for name in _hidden(tree):
            inside = "" if tree == lane else f" in submodule {tree.relative_to(lane).as_posix()}"
            yield (
                f"{name}{inside} has an edit that git status does not show, because the file is "
                "marked assume-unchanged or skip-worktree"
            )


def reason(lane: Path) -> str:
    try:
        return "\n".join([*_commits(lane), *_edits(lane)])
    except FAULTS as exc:
        return f"git could not list what git status does not show: {exc}"
