from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from basicly import lane_bundle, lane_meta
from tests.lane_prune_fixture import git, make_repo

NOW = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


def _has_branch(main: Path, branch: str) -> bool:
    return bool(git(main, "branch", "--list", branch))


def test_a_branch_that_moved_after_the_check_is_not_deleted(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("moved")
    lane_meta.write(repo.main, "harness/moved", lane_meta.make("app-14", "me", now=NOW))
    checked = git(repo.main, "rev-parse", "harness/moved")
    (path / "late.txt").write_text("late\n", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", "late")
    git(repo.main, "worktree", "remove", str(path))

    held = lane_bundle.drop(repo.main, "harness/moved", checked, None)

    assert "did not delete" in held
    assert _has_branch(repo.main, "harness/moved")


def test_a_bundle_names_its_folder_relative_to_the_parent_and_holds_the_head(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    repo.lane("kept")
    head = git(repo.main, "rev-parse", "harness/kept")

    where = lane_bundle.write(repo.main, "harness/kept", head)

    assert where == f"proj.worktrees/.bundles/harness__kept-{head[:12]}.bundle"
    assert f"{head} refs/heads/harness/kept" in lane_bundle.bundle_heads(
        repo.main, tmp_path / where
    )
