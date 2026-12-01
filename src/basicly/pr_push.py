from __future__ import annotations

from pathlib import Path

from . import checkout, redact

REFUSAL_LINES = 20


def refusal(*streams: str | None) -> str:
    said = [line for text in streams for line in (text or "").splitlines() if line.strip()]
    if not said:
        return ""
    return "; git said:\n" + redact.redact_committed("\n".join(said[-REFUSAL_LINES:]))


def pusher(root: Path, lane: str) -> Path:
    worktree = checkout.worktrees_root(root) / lane
    return worktree if (worktree / ".git").exists() else root


def push(root: Path, remote: str, head: str, branch: str) -> str | None:
    done = checkout.git(
        ["push", "-q", remote, f"{head}:refs/heads/{branch}"], cwd=root, check=False
    )
    return None if done.returncode == 0 else refusal(done.stdout, done.stderr)
