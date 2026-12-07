from __future__ import annotations

import os
import subprocess  # nosec B404
from pathlib import Path

from basicly import read_cost
from tests import historical_scope


def _git(repo: Path, *args: str) -> None:
    subprocess.run(  # nosec B603 B607
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )


def test_a_deleted_scope_file_is_measured_by_its_last_content(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _git(tmp_path, "init", "-q", "-b", "main", str(repo))
    (repo / "src").mkdir()
    (repo / "src" / "gone.py").write_text("value = 1\n" * 40, encoding="utf-8")
    (repo / "src" / "kept.py").write_text("other = 2\n" * 10, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "add")
    expected = read_cost.scope_read_cost(repo, ("src/gone.py", "src/kept.py"))
    _git(repo, "rm", "-q", "src/gone.py")
    _git(repo, "commit", "-q", "-m", "delete")

    assert read_cost.scope_read_cost(repo, ("src/gone.py",)) == 0
    assert historical_scope.scope_tokens(repo, ("src/gone.py", "src/kept.py")) == expected
    assert historical_scope.scope_tokens(repo, ("src/never.py",)) == 0
