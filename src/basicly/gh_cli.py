from __future__ import annotations

import shutil
import subprocess  # nosec B404
from pathlib import Path


def completed(argv: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str] | None:
    gh = shutil.which("gh")
    if gh is None:
        return None
    try:
        return subprocess.run(  # noqa: S603 — resolved gh receives this module's literal argv; no shell  # nosec B603
            [gh, *argv], capture_output=True, text=True, encoding="utf-8", check=False, cwd=cwd
        )
    except OSError:
        return None


def run(argv: list[str]) -> str | None:
    done = completed(argv)
    return done.stdout if done is not None and done.returncode == 0 else None
