from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from basicly import worktree
from tests.test_worktree import _stub_provisioning, git_repo

__all__ = ["_stub_provisioning", "git_repo"]

BRANCH = "harness/lane"


def _git(cwd: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    done = subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env
    )
    return done.stdout.strip()


def _commit(cwd: Path, name: str, text: str = "work\n") -> str:
    (cwd / name).write_text(text, encoding="utf-8")
    _git(cwd, "add", name)
    _git(cwd, "commit", "-q", "-m", f"change {name}")
    return _git(cwd, "rev-parse", "HEAD")


def _drop(cwd: Path, name: str) -> None:
    _git(cwd, "rm", "-q", name)
    _git(cwd, "commit", "-q", "-m", f"drop {name}")


def _squash(repo: Path) -> None:
    _git(repo, "merge", "-q", "--squash", BRANCH)
    _git(repo, "commit", "-q", "-m", "land the lane")


def _on_origin(repo: Path, tmp_path: Path) -> None:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "push", "-q", "-u", "origin", "main")


@pytest.fixture
def lane(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> worktree.Session:
    monkeypatch.chdir(git_repo)
    return worktree.create("lane")


def _kept(repo: Path, head: str, capsys: pytest.CaptureFixture[str]) -> str:
    capsys.readouterr()
    worktree.cleanup("lane")
    assert _git(repo, "for-each-ref", "--format=%(objectname)", f"refs/heads/{BRANCH}") == head
    assert worktree.load_session("lane", repo) is not None
    printed = capsys.readouterr().out
    assert f"kept branch {BRANCH}" in printed
    return printed


def _gone(repo: Path) -> None:
    worktree.cleanup("lane")
    assert _git(repo, "branch", "--list", BRANCH) == ""
    assert worktree.load_session("lane", repo) is None


def test_a_commit_whose_content_a_later_commit_removed_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(lane.path, "idea.txt")
    _drop(lane.path, "idea.txt")

    assert "idea.txt" in _kept(git_repo, _git(lane.path, "rev-parse", "HEAD"), capsys)


def test_a_removed_change_beside_landed_work_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(lane.path, "README.md", "an idea\n")
    _commit(lane.path, "README.md", "hi\n")
    head = _commit(lane.path, "work.txt")
    _squash(git_repo)

    assert "README.md" in _kept(git_repo, head, capsys)


def test_a_commit_that_changes_no_file_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(lane.path, "commit", "-q", "--allow-empty", "-m", "a note that nothing else holds")
    head = _git(lane.path, "rev-parse", "HEAD")

    assert head[:12] in _kept(git_repo, head, capsys)


def test_a_resolution_that_a_later_commit_removed_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(git_repo, "README.md", "from main\n")
    _git(lane.path, "merge", "-q", "--no-ff", "--no-commit", "main")
    (lane.path / "merged.txt").write_text("only in the merge\n", encoding="utf-8")
    _git(lane.path, "add", "merged.txt")
    _git(lane.path, "commit", "-q", "-m", "merge main")
    _drop(lane.path, "merged.txt")

    assert "merged.txt" in _kept(git_repo, _git(lane.path, "rev-parse", "HEAD"), capsys)


def test_a_pushed_lane_that_did_not_land_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _on_origin(git_repo, tmp_path)
    head = _commit(lane.path, "work.txt")
    _git(lane.path, "push", "-q", "-u", "origin", BRANCH)

    assert "work.txt" in _kept(git_repo, head, capsys)


def test_a_lane_that_only_another_branch_holds_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane.path, "work.txt")
    _git(git_repo, "switch", "-q", "-c", "trial")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "try the lane", BRANCH)

    assert "work.txt" in _kept(git_repo, head, capsys)


def test_a_squash_that_the_base_reverted_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane.path, "work.txt")
    _squash(git_repo)
    _git(git_repo, "revert", "--no-edit", "HEAD")

    assert "work.txt" in _kept(git_repo, head, capsys)


def test_a_squash_that_the_base_changed_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane.path, "work.txt")
    _squash(git_repo)
    _commit(git_repo, "work.txt", "changed on main\n")

    assert "work.txt" in _kept(git_repo, head, capsys)


def test_a_squash_that_the_base_holds_deletes_the_branch(
    git_repo: Path, lane: worktree.Session
) -> None:
    _commit(lane.path, "work.txt", "first\n")
    _commit(lane.path, "work.txt", "second\n")
    _commit(lane.path, "more.txt")
    _commit(git_repo, "sibling.txt")
    _squash(git_repo)

    _gone(git_repo)


def test_a_merged_lane_that_the_base_reverted_is_deleted_and_names_its_commit(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane.path, "work.txt")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", BRANCH)
    _git(git_repo, "revert", "--no-edit", "-m", "1", "HEAD")

    _gone(git_repo)

    assert head in capsys.readouterr().out


def test_a_lane_that_landed_on_origin_is_deleted_with_an_old_local_base(
    git_repo: Path, lane: worktree.Session, tmp_path: Path
) -> None:
    _on_origin(git_repo, tmp_path)
    _commit(lane.path, "work.txt")
    _git(lane.path, "push", "-q", "origin", f"{BRANCH}:main")

    _gone(git_repo)
