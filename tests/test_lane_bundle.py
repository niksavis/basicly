from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basicly import lane_bundle, lane_meta
from tests.lane_prune_fixture import git, make_repo

NOW = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
BASE = "refs/remotes/origin/main"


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

    where, since = lane_bundle.write(repo.main, "harness/kept", head, BASE)

    assert where == f"proj.worktrees/.bundles/harness__kept-{head[:12]}-on-{since[:12]}.bundle"
    assert f"{head} refs/heads/harness/kept" in lane_bundle.bundle_heads(
        repo.main, tmp_path / where
    )
    assert since == git(repo.main, "rev-parse", "origin/main")


def test_a_bundle_holds_only_what_main_lacks(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo.main / "big.bin").write_bytes(os.urandom(1024 * 1024))
    git(repo.main, "add", ".")
    git(repo.main, "commit", "-q", "-m", "big")
    git(repo.main, "push", "-q", "origin", "main")
    repo.lane("small")
    head = git(repo.main, "rev-parse", "harness/small")

    where, _ = lane_bundle.write(repo.main, "harness/small", head, BASE)

    assert (tmp_path / where).stat().st_size < 64 * 1024


def test_a_bundle_of_the_same_name_is_replaced_only_by_a_verified_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    repo.lane("again")
    head = git(repo.main, "rev-parse", "harness/again")
    since = git(repo.main, "rev-parse", "origin/main")
    folder = tmp_path / "proj.worktrees" / ".bundles"
    folder.mkdir(parents=True)
    old = folder / f"harness__again-{head[:12]}-on-{since[:12]}.bundle"
    old.write_bytes(b"old")
    full = folder / f"harness__again-{head[:12]}.bundle"
    full.write_bytes(b"full")

    monkeypatch.setattr(lane_bundle, "bundle_heads", lambda *_a: "")
    with pytest.raises(RuntimeError, match="does not hold"):
        lane_bundle.write(repo.main, "harness/again", head, BASE)
    assert old.read_bytes() == b"old"
    assert sorted(path.name for path in folder.iterdir()) == sorted([old.name, full.name])

    monkeypatch.undo()
    lane_bundle.write(repo.main, "harness/again", head, BASE)
    assert f"{head} refs/heads/harness/again" in lane_bundle.bundle_heads(repo.main, old)
    assert full.read_bytes() == b"full"
