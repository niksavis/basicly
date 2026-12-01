from __future__ import annotations

import re
from pathlib import Path

from . import checkout, lefthook_binary, redact

REFUSAL_LINES = 20
CONFIG = ".basicly/lefthook.yml"
MIN_VERSION = re.compile(r"^min_version:\s*['\"]?([0-9][0-9.]*)", re.MULTILINE)


def refusal(*streams: str | None) -> str:
    said = [line for text in streams for line in (text or "").splitlines() if line.strip()]
    if not said:
        return ""
    return "; git said:\n" + redact.redact_committed("\n".join(said[-REFUSAL_LINES:]))


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


def _required(root: Path, head: str) -> tuple[int, ...]:
    done = checkout.git(["show", f"{head}:{CONFIG}"], cwd=root, check=False)
    found = MIN_VERSION.search(done.stdout or "") if done.returncode == 0 else None
    return _version(found.group(1)) if found else ()


def _runs(place: Path, needed: tuple[int, ...]) -> bool:
    binary = lefthook_binary.binary_path(place)
    if not binary.is_file():
        return False
    done = checkout.run([str(binary), "version"], cwd=place, check=False, timeout=30)
    return done.returncode == 0 and _version(done.stdout or "") >= needed


def pusher(root: Path, lane: str, head: str) -> Path:
    needed = _required(root, head)
    if not needed or _runs(root, needed):
        return root
    worktree = checkout.worktrees_root(root) / lane
    return worktree if (worktree / ".git").exists() and _runs(worktree, needed) else root


def push(root: Path, remote: str, head: str, branch: str) -> str | None:
    done = checkout.git(
        ["push", "-q", remote, f"{head}:refs/heads/{branch}"], cwd=root, check=False
    )
    return None if done.returncode == 0 else refusal(done.stdout, done.stderr)
