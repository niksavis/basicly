from __future__ import annotations

import os
from pathlib import Path

from .checkout import git, git_common_dir

PLAIN = ("-c", "core.quotePath=true", "-c", "core.fsmonitor=false")
MARKS = ("rebase-merge", "rebase-apply", "sequencer", "BISECT_LOG", "BISECT_START")
STOPPED = "a sweep deletes no branch while a git operation can be stopped; look in"
HEADS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "MERGE_AUTOSTASH")


def read(folder: Path, *args: str) -> list[str]:
    done = git([*PLAIN, *args], cwd=folder, check=False)
    if done.returncode != 0:
        raise RuntimeError((done.stderr or done.stdout).strip())
    return [line for line in done.stdout.split("\n") if line]


def marks(own: Path, shared: Path) -> list[str]:
    held = {path.name for path in own.iterdir()}
    found = [mark for mark in (*MARKS, *HEADS) if mark in held]
    if found or not (shared / "reftable").is_dir():
        return found
    ask = (f"--git-dir={own}", "rev-parse", "--quiet", "--verify", "--symbolic-full-name")
    if git([*ask, "HEAD"], cwd=own, check=False).returncode:
        read(own, f"--git-dir={own}", "symbolic-ref", "HEAD")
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
        if found := marks(shared, shared):
            return f"{STOPPED} {where}: {', '.join(found)}"
        for where in names:
            if (made / where).is_file():
                continue
            if found := marks(made / where, shared):
                return f"{STOPPED} {where}: {', '.join(found)}"
    except OSError, RuntimeError:
        return f"{STOPPED} {where}: its git folder cannot be read"
    return ""
