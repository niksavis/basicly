from __future__ import annotations

import importlib
import os
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".basicly" / "core" / "kit" / "orch"))

runner = importlib.import_module("runner")
git_state = importlib.import_module("orch_relay.git_state")
cli = importlib.import_module("orch_lessons.cli")


def _git(folder: Path, *args: str) -> None:
    subprocess.run(  # nosec B603 B607
        ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
    )


@pytest.mark.parametrize(
    "args",
    [["push", "origin", "main"], ["gc"], ["commit", "-m", "x"], ["status"], ["-c", "x=y"], []],
)
def test_the_runner_refuses_every_git_command_but_the_two_reads(args: list[str]) -> None:
    with pytest.raises(PermissionError, match=r"runner refuses git .*: the owner approved only"):
        runner.git_read(args, ".")


def test_a_clean_repository_with_no_borrower_has_no_git_state(tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    _git(tmp_path, "init", "-q", str(clone))
    found = git_state.facts(clone, [tmp_path])
    assert not found.found and found.repository
    assert git_state.lines(found) == [f"{clone.resolve()}: no git state found"]


def test_a_dirty_clone_with_a_local_commit_and_a_borrower_is_kept(tmp_path: Path) -> None:
    clone, borrower = tmp_path / "clone", tmp_path / "borrower"
    _git(tmp_path, "init", "-q", str(clone))
    (clone / "a.txt").write_text("a", encoding="utf-8")
    _git(clone, "add", "a.txt")
    _git(clone, "commit", "-q", "-m", "first")
    (clone / "b.txt").write_text("b", encoding="utf-8")
    _git(tmp_path, "init", "-q", str(borrower))
    info = borrower / ".git" / "objects" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "alternates").write_text(f"{clone / '.git' / 'objects'}\n", encoding="utf-8")

    found = git_state.facts(clone, [tmp_path])

    assert found.dirty == ["?? b.txt"] and found.unpushed == 1
    assert found.borrowers == [str(borrower)]
    assert cli.run(["cleanup-check", str(clone), "--scan", str(tmp_path)], tmp_path, {}) == 1


def test_a_folder_that_is_no_repository_is_named_so(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    found = git_state.facts(cache, [tmp_path])
    assert not found.repository and not found.found
