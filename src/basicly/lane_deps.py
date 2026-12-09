from __future__ import annotations

import shutil
from collections.abc import Sequence
from pathlib import Path

from .checkout import run

NODE_LOCKFILE = "package-lock.json"


def node_modules_donor(worktree: Path, donors: Sequence[Path]) -> Path | None:

    lock = worktree / NODE_LOCKFILE
    if not lock.exists():
        return None
    wanted = lock.read_bytes()
    for donor in donors:
        candidate = donor / NODE_LOCKFILE
        if (
            (donor / "node_modules").is_dir()
            and candidate.exists()
            and candidate.read_bytes() == wanted
        ):
            return donor
    return None


def provision_node_modules(worktree: Path, donors: Sequence[Path]) -> str:

    donor = node_modules_donor(worktree, donors)
    if donor is not None:
        try:
            shutil.copytree(donor / "node_modules", worktree / "node_modules", symlinks=True)
        except OSError as exc:
            shutil.rmtree(worktree / "node_modules", ignore_errors=True)
            run(["npm", "install"], cwd=worktree)
            return f"node_modules: npm install (copy from {donor.name} failed: {exc})"
        return f"node_modules: copied from {donor.name} (identical {NODE_LOCKFILE})"
    run(["npm", "install"], cwd=worktree)
    return "node_modules: npm install"


def provision_deps(worktree: Path, donors: Sequence[Path] = ()) -> list[str]:

    notes: list[str] = []
    lock = worktree / "uv.lock"
    if (worktree / "pyproject.toml").exists() or lock.exists():
        tracked = lock.exists()
        run(["uv", "sync"], cwd=worktree)
        if not tracked and lock.exists():
            lock.unlink()
            notes.append(".venv: uv sync (removed the uv.lock it wrote; the project tracks none)")
        else:
            notes.append(".venv: uv sync")
    if (worktree / "package.json").exists():
        notes.append(provision_node_modules(worktree, donors))
    return notes
