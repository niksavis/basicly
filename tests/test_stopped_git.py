from __future__ import annotations

from pathlib import Path

import pytest

from basicly import lane_bundle, stopped_git
from tests.test_lane_unseen import BRANCH, commit, git


def test_an_operation_in_a_reftable_repository_keeps_the_lane(tmp_path: Path) -> None:
    repo = tmp_path / "tables"
    made = git(
        tmp_path, "init", "-q", "-b", "main", "--ref-format=reftable", str(repo), check=False
    )
    if made or not (repo / ".git" / "reftable").is_dir():
        pytest.skip("this Git has no reftable format")
    commit(repo, "base.txt")
    lane = tmp_path / "lane"
    git(repo, "worktree", "add", "-q", "-b", BRANCH, str(lane))
    head = commit(lane, "first.txt")
    git(lane, "cherry-pick", "HEAD", check=False)

    told = lane_bundle.drop(repo, BRANCH, head, lane)

    assert "CHERRY_PICK_HEAD" in told
    assert lane.is_dir()

    git(lane, "cherry-pick", "--abort")
    git(repo, "worktree", "add", "-q", "--orphan", str(tmp_path / "empty"))

    assert stopped_git.stopped(repo) == ""

    git(lane, "switch", "-q", "--detach")
    git(lane, "cherry-pick", "HEAD", check=False)
    tables = Path(git(lane, "rev-parse", "--absolute-git-dir")) / "reftable" / "tables.list"
    tables.write_text("", encoding="utf-8")
    assert "cannot be read" in stopped_git.stopped(repo)
    tables.unlink()
    assert "cannot be read" in stopped_git.stopped(repo)
