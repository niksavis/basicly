from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from basicly import (
    lane_bundle,
    lane_lock,
    lane_meta,
    lane_prune,
    own_cleanup,
    own_cleanup_run,
    worktree,
)
from tests.lane_prune_fixture import Repo, git, make_repo, no_records

FOREIGN = "facts lane: keep until the owner removes it"


def _created(repo: Repo, name: str) -> Path:
    meta = lane_meta.make("app-1", "me")
    return worktree.create(name, base="main", repo_root=repo.main, meta=meta).path


def _locks(main: Path) -> list[str]:
    listed = git(main, "worktree", "list", "--porcelain").splitlines()
    return [line.removeprefix("locked ") for line in listed if line.startswith("locked")]


def _merged_lane(repo: Repo, name: str, reason: str) -> Path:
    path = repo.lane(name)
    repo.land(name)
    repo.pull()
    lane_meta.write(repo.main, f"harness/{name}", lane_meta.make("app-1", "me"))
    git(repo.main, "worktree", "lock", "--reason", reason, str(path))
    return path


def test_prune_removes_a_merged_lane_that_basicly_locked(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _merged_lane(repo, "k7-merged", "basicly lane: app-1")

    lines = lane_prune.prune(repo.main, {}, records=no_records)

    assert lines == ["lane cleanup: removed k7-merged (merged, clean, no record found)"]
    assert not path.exists()


def test_a_new_lane_is_locked_for_its_record_and_plain_git_cannot_remove_it(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    path = _created(repo, "k1-new")

    plain = subprocess.run(
        ["git", "worktree", "remove", str(path)],
        cwd=repo.main,
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        capture_output=True,
        text=True,
        check=False,
    )

    assert _locks(repo.main) == ["basicly lane: app-1"]
    assert plain.returncode != 0
    assert path.exists()


def test_cleanup_unlocks_and_removes_the_lane_that_basicly_locked(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _created(repo, "k2-done")

    worktree.cleanup("k2-done", repo_root=repo.main, local_only=True)

    assert not path.exists()
    assert repo.branches() == ""


def test_a_lock_with_another_reason_is_never_lifted(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _merged_lane(repo, "k3-facts", FOREIGN)

    with pytest.raises(SystemExit, match="is locked"):
        worktree.cleanup("k3-facts", force=True, repo_root=repo.main, local_only=True)
    held = lane_bundle.drop(repo.main, "harness/k3-facts", "0" * 40, path)

    assert "worktree remove refused" in held
    assert lane_prune.prune(repo.main, {}, records=no_records) == [
        "lane cleanup: kept k3-facts: a live session works in it: the worktree is locked"
    ]
    assert _locks(repo.main) == [FOREIGN]
    assert path.exists()


def test_a_lane_made_without_a_lock_is_cleaned_up_as_before(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("k4-old")
    repo.land("k4-old")
    repo.pull()

    lines = lane_prune.prune(repo.main, {}, records=no_records)

    assert lines == ["lane cleanup: removed k4-old (merged, clean, no record found)"]
    assert not path.exists()


def test_a_removal_that_git_refuses_leaves_the_lane_locked(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _created(repo, "k5-dirty")
    (path / "notes.txt").write_text("keep me\n", encoding="utf-8")
    head = git(repo.main, "rev-parse", "harness/k5-dirty")

    held = lane_bundle.drop(repo.main, "harness/k5-dirty", head, path)

    assert "worktree remove refused" in held
    assert _locks(repo.main) == ["basicly lane: app-1"]


def test_cleanup_releases_a_locked_lane_whose_folder_is_gone(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    shutil.rmtree(_created(repo, "k6-gone"))

    worktree.cleanup("k6-gone", repo_root=repo.main, local_only=True)

    assert _locks(repo.main) == []
    assert repo.branches() == ""


def test_the_sweep_removal_takes_one_locked_lane_and_keeps_the_other_locked(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    gone, kept = _created(repo, "k8-gone"), _created(repo, "k9-kept")
    head = git(repo.main, "rev-parse", "harness/k8-gone")

    assert lane_bundle.drop(repo.main, "harness/k8-gone", head, gone) == ""

    assert not gone.exists()
    assert kept.exists()
    assert _locks(repo.main) == ["basicly lane: app-1"]


def test_the_session_cleanup_removal_takes_a_lane_that_basicly_locked(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _created(repo, "k10-own")
    head = git(repo.main, "rev-parse", "harness/k10-own")
    item = own_cleanup.Item("worktree", "k10-own", head, path=str(path), branch="harness/k10-own")

    assert own_cleanup_run._remove(own_cleanup.Context(repo.main, "", ""), item) == ""

    assert not path.exists()


def test_a_lane_that_cannot_be_locked_again_is_named_with_the_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    path = _created(repo, "k11-relock")

    with lane_lock.lifted(repo.main, path, "harness/k11-relock"):
        git(repo.main, "worktree", "lock", str(path))

    warned = capsys.readouterr().err
    assert "k11-relock is left without its basicly lock" in warned
    assert f"git worktree lock --reason 'basicly lane: app-1' {path}" in warned


def test_a_lock_for_another_record_is_refused_with_the_unlock_command(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _merged_lane(repo, "k12-moved", "basicly lane: app-9")
    wanted = (
        "locked as 'basicly lane: app-9', which does not match its record; "
        f"run: git worktree unlock {path}"
    )

    with pytest.raises(SystemExit) as refused:
        worktree.cleanup("k12-moved", repo_root=repo.main, local_only=True)

    assert wanted in str(refused.value)
    assert lane_prune.prune(repo.main, {}, records=no_records) == [
        f"lane cleanup: kept k12-moved: {wanted}"
    ]


def test_create_names_the_git_version_it_needs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    real = lane_lock.git

    def old(args: list[str], **kwargs: object) -> object:
        if args == ["--version"]:
            return subprocess.CompletedProcess(args, 0, "git version 2.32.7\n", "")
        return real(args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(lane_lock, "git", old)

    with pytest.raises(SystemExit, match=r"needs git 2\.33 or later.*this is git 2\.32"):
        _created(repo, "k13-old")

    assert repo.branches() == ""
