from __future__ import annotations

import os
import subprocess  # nosec B404
import tempfile
from pathlib import Path

from basicly import read_cost

_GLOB = frozenset("*?[")


def _git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return subprocess.run(  # nosec B603 B607
        ["git", "-C", str(repo_root), *args], capture_output=True, text=True, check=False, env=env
    )


def _last_content(repo_root: Path, path: str) -> str | None:
    found = _git(repo_root, "log", "-1", "--diff-filter=D", "--format=%H", "--", path)
    deleted = found.stdout.strip()
    if found.returncode != 0 or not deleted:
        return None
    shown = _git(repo_root, "show", f"{deleted}^:{path}")
    return shown.stdout if shown.returncode == 0 else None


def scope_tokens(repo_root: Path, scope: tuple[str, ...]) -> int:
    current = read_cost.scope_read_cost(repo_root, scope)
    with tempfile.TemporaryDirectory() as folder:
        gone = Path(folder)
        for path in scope:
            if _GLOB.intersection(path) or Path(path).is_absolute() or (repo_root / path).exists():
                continue
            text = _last_content(repo_root, path)
            if text is None:
                continue
            target = gone / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        return current + read_cost.scope_read_cost(gone, scope)
