from __future__ import annotations

from pathlib import Path

from . import checkout, lefthook_binary, redact

REFUSAL_LINES = 20


def refusal(*streams: str | None) -> str:
    said = [line for text in streams for line in (text or "").splitlines() if line.strip()]
    if not said:
        return ""
    return "; git said:\n" + redact.redact_committed("\n".join(said[-REFUSAL_LINES:]))


def pusher(root: Path, lane: str, head: str) -> Path:
    needed = lefthook_binary.pin_at(root, head)
    if not needed or lefthook_binary.runs(root, needed):
        return root
    worktree = checkout.worktrees_root(root) / lane
    usable = (worktree / ".git").exists() and lefthook_binary.runs(worktree, needed)
    return worktree if usable else root


def push(root: Path, remote: str, head: str, branch: str) -> str | None:
    done = checkout.git(
        ["push", "-q", remote, f"{head}:refs/heads/{branch}"], cwd=root, check=False
    )
    return None if done.returncode == 0 else refusal(done.stdout, done.stderr)
