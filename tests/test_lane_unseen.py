from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from basicly import lane_bundle, worktree
from tests.test_worktree import _stub_provisioning, git_repo

__all__ = ["_stub_provisioning", "git_repo"]

BRANCH = "harness/lane"
MODULE = "vendor/lib"
WARNED = "can hold work that git status does not show"


def git(cwd: Path, *args: str, check: bool = True, typed: str = "") -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    named = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    argv = ["git", *named, "-c", "protocol.file.allow=always", *args]
    done = subprocess.run(
        argv, cwd=cwd, check=check, capture_output=True, text=True, env=env, input=typed
    )
    return done.stdout.strip()


def commit(cwd: Path, name: str) -> str:
    (cwd / name).write_text("work\n", encoding="utf-8")
    git(cwd, "add", name)
    git(cwd, "commit", "-q", "-m", f"change {name}")
    return git(cwd, "rev-parse", "HEAD")


@pytest.fixture
def library(tmp_path: Path) -> Path:
    path = tmp_path / "library"
    git(tmp_path, "init", "-q", "-b", "main", str(path))
    commit(path, "base.txt")
    commit(path, "more.txt")
    return path


@pytest.fixture
def lane(git_repo: Path, library: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(git_repo)
    git(git_repo, "submodule", "--quiet", "add", str(library), MODULE)
    git(git_repo, "commit", "-q", "-m", "add the library")
    return worktree.create("lane").path


@pytest.fixture
def used(lane: Path) -> Path:
    git(lane, "submodule", "--quiet", "update", "--init")
    return lane


def _leave_a_topic(module: Path) -> str:
    git(module, "switch", "-q", "-c", "topic")
    head = commit(module, "local.txt")
    git(module, "switch", "-q", "--detach", "HEAD~1")
    return head


def _refused(lane: Path) -> str:
    with pytest.raises(SystemExit) as refusal:
        worktree.cleanup("lane")
    assert lane.is_dir()
    told = str(refusal.value)
    assert told.count(WARNED) == 1
    return told


def removed(repo: Path, lane: Path) -> None:
    worktree.cleanup("lane")
    assert not lane.exists()
    assert git(repo, "branch", "--list", BRANCH) == ""


def _land_pointer(repo: Path, lane: Path) -> None:
    git(lane, "commit", "-q", "-am", "move the library")
    git(repo, "merge", "-q", "--no-ff", "-m", "land the lane", BRANCH)


def test_a_lane_whose_submodule_was_never_checked_out_is_removed(
    git_repo: Path, lane: Path
) -> None:
    commit(lane, "work.txt")
    git(git_repo, "merge", "-q", "--no-ff", "-m", "land the lane", BRANCH)

    removed(git_repo, lane)


def test_a_submodule_that_was_checked_out_keeps_the_lane(used: Path) -> None:
    told = _refused(used)

    assert "uncommitted changes" not in told
    assert MODULE not in told


def test_uncommitted_changes_answer_first_and_the_warning_follows(used: Path) -> None:
    head = _leave_a_topic(used / MODULE)
    git(used, "update-index", "--skip-worktree", "README.md")
    (used / "README.md").write_text("not saved\n", encoding="utf-8")
    (used / "scratch.txt").write_text("not saved\n", encoding="utf-8")

    told = _refused(used)

    places = [told.index(part) for part in ("uncommitted changes", "scratch.txt", WARNED)]
    assert places == sorted(places)
    assert git(used / MODULE, "rev-parse", "topic") == head


def test_a_plain_edit_beside_a_marked_file_gets_no_warning(lane: Path) -> None:
    git(lane, "update-index", "--skip-worktree", "README.md")
    (lane / "base.txt").write_text("base\n", encoding="utf-8")
    git(lane, "add", "base.txt")
    git(lane, "commit", "-q", "-m", "add base.txt")
    (lane / "base.txt").write_text("not saved\n", encoding="utf-8")

    with pytest.raises(SystemExit, match=r"uncommitted changes[^\0]*base\.txt") as refusal:
        worktree.cleanup("lane")

    assert WARNED not in str(refusal.value)


def test_a_check_that_fails_keeps_the_lane(
    lane: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(lane, "update-index", "--skip-worktree", "README.md")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "missing"))

    _refused(lane)


def test_a_landed_pointer_to_an_unpushed_submodule_commit_keeps_the_lane(
    git_repo: Path, used: Path
) -> None:
    head = commit(used / MODULE, "local.txt")
    _land_pointer(git_repo, used)

    _refused(used)
    assert git(used / MODULE, "rev-parse", "HEAD") == head


def test_an_edit_that_a_stopped_rebase_in_a_submodule_holds_keeps_the_lane(used: Path) -> None:
    (used / MODULE / "base.txt").write_text("not saved\n", encoding="utf-8")
    with pytest.raises(subprocess.CalledProcessError):
        git(used / MODULE, "rebase", "-q", "--autostash", "-x", "false", "HEAD~1")
    assert git(used, "status", "--porcelain") == ""

    _refused(used)


def test_an_unpushed_commit_below_a_repository_inside_the_folder_keeps_the_lane(
    git_repo: Path, library: Path, lane: Path, tmp_path: Path
) -> None:
    outer = tmp_path / "outer"
    git(tmp_path, "init", "-q", "-b", "main", str(outer))
    git(outer, "submodule", "--quiet", "add", str(library), "inner")
    git(outer, "commit", "-q", "-m", "add the inner library")
    git(lane, "clone", "-q", str(outer), "own")
    git(lane / "own", "submodule", "--quiet", "update", "--init")
    _leave_a_topic(lane / "own" / "inner")
    git(lane, "add", "own")
    _land_pointer(git_repo, lane)

    _refused(lane)


@pytest.mark.parametrize("leave", [("rm", "-q"), ("submodule", "--quiet", "deinit", "-f")])
def test_a_submodule_without_a_folder_keeps_the_lane_and_its_commit_can_be_pushed(
    git_repo: Path, library: Path, used: Path, leave: tuple[str, ...]
) -> None:
    head = _leave_a_topic(used / MODULE)
    git(used, *leave, MODULE)
    git(used, "commit", "-q", "--allow-empty", "-m", "leave the library")
    git(git_repo, "merge", "-q", "--no-ff", "-m", "land the lane", BRANCH)
    store = git_repo / ".git" / "worktrees" / "lane" / "modules" / MODULE
    way = (f"--git-dir={store}", f"--work-tree={store}")

    _refused(used)

    git(git_repo, *way, "push", "-q", "origin", "topic")
    assert git(library, "rev-parse", "topic") == head


def test_a_damaged_submodule_keeps_the_lane(git_repo: Path, used: Path) -> None:
    store = git_repo / ".git" / "worktrees" / "lane" / "modules" / MODULE
    (store / "HEAD").write_text("damaged\n", encoding="utf-8")

    _refused(used)


@pytest.mark.parametrize("lost", [("HEAD",), ("objects",), ("HEAD", "objects")])
def test_submodule_data_that_cannot_be_read_keeps_the_lane(
    git_repo: Path, used: Path, lost: tuple[str, ...]
) -> None:
    git(used, "submodule", "--quiet", "deinit", "-f", MODULE)
    store = git_repo / ".git" / "worktrees" / "lane" / "modules" / MODULE
    for name in lost:
        part = store / name
        shutil.rmtree(part) if part.is_dir() else part.unlink()

    _refused(used)


def test_a_file_in_the_folder_of_a_submodule_without_a_checkout_keeps_the_lane(
    git_repo: Path, lane: Path
) -> None:
    (lane / MODULE / "new.txt").write_text("not saved\n", encoding="utf-8")
    assert git(lane, "status", "--porcelain") == ""

    _refused(lane)
    (lane / MODULE / "new.txt").unlink()
    removed(git_repo, lane)


def test_submodule_data_that_cannot_be_listed_keeps_the_lane(git_repo: Path, lane: Path) -> None:
    (git_repo / ".git" / "worktrees" / "lane" / "modules").write_text("", encoding="utf-8")

    _refused(lane)


def _stays_with_force(used: Path, held: str) -> None:
    for force in (False, True):
        with pytest.raises(SystemExit) as refusal:
            worktree.cleanup("lane", force=force)
        assert used.is_dir()
        told = str(refusal.value)
        assert f"its registered branch is {held!r}" in told
        assert WARNED in told


def test_a_folder_that_holds_another_branch_stays_with_force(used: Path) -> None:
    git(used, "switch", "-q", "-c", "harness/other")
    _stays_with_force(used, "harness/other")
    git(used, "switch", "-q", BRANCH)
    worktree.cleanup("lane", force=True)
    assert not used.exists()


def test_force_removes_a_lane_whose_submodule_was_checked_out(
    used: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    worktree.cleanup("lane", force=True)

    assert not used.exists()
    assert WARNED in capsys.readouterr().out


HIDING = pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])


@HIDING
def test_a_hidden_edit_on_another_merged_branch_stays_with_force(
    git_repo: Path, used: Path, flag: str
) -> None:
    git(used, "switch", "-q", "-c", "harness/other")
    (used / "README.md").write_text("other\n", encoding="utf-8")
    git(used, "commit", "-qam", "other")
    git(git_repo, "merge", "-q", "--ff-only", "harness/other")
    git(used, "update-index", flag, "README.md")
    (used / "README.md").write_text("not saved\n", encoding="utf-8")

    _stays_with_force(used, "harness/other")

    assert (used / "README.md").read_text(encoding="utf-8") == "not saved\n"


@HIDING
def test_an_edit_that_git_status_hides_keeps_the_lane(lane: Path, flag: str) -> None:
    git(lane, "update-index", flag, "README.md")
    (lane / "README.md").write_text("not saved\n", encoding="utf-8")
    assert git(lane, "status", "--porcelain") == ""

    _refused(lane)

    assert (lane / "README.md").read_text(encoding="utf-8") == "not saved\n"


@HIDING
@pytest.mark.parametrize("add", [("add", "--intent-to-add"), ("add",)])
def test_a_new_file_that_git_status_hides_keeps_the_lane(
    lane: Path, flag: str, add: tuple[str, ...]
) -> None:
    (lane / "new é.txt").write_text("not saved\n", encoding="utf-8")
    git(lane, *add, "new é.txt")
    git(lane, "update-index", flag, "new é.txt")

    _refused(lane)

    assert (lane / "new é.txt").read_text(encoding="utf-8") == "not saved\n"


@HIDING
def test_a_folder_in_place_of_a_marked_file_keeps_the_lane(lane: Path, flag: str) -> None:
    git(lane, "update-index", flag, "README.md")
    (lane / "README.md").unlink()
    (lane / "README.md").mkdir()
    (lane / "README.md" / "new.txt").write_text("not saved\n", encoding="utf-8")
    assert git(lane, "status", "--porcelain") == ""

    _refused(lane)


@HIDING
def test_a_hidden_file_without_an_edit_does_not_keep_the_lane(
    git_repo: Path, lane: Path, flag: str
) -> None:
    git(lane, "update-index", flag, "README.md")
    text = (lane / "README.md").read_bytes()
    (lane / "README.md").write_bytes(text)

    removed(git_repo, lane)


def test_a_file_that_a_sparse_checkout_leaves_out_does_not_keep_the_lane(
    git_repo: Path, lane: Path
) -> None:
    git(lane, "update-index", "--skip-worktree", "README.md")
    (lane / "README.md").unlink()

    removed(git_repo, lane)


def test_the_sweep_keeps_a_lane_with_an_edit_that_git_status_hides(
    git_repo: Path, lane: Path
) -> None:
    git(lane, "update-index", "--assume-unchanged", "README.md")
    (lane / "README.md").write_text("not saved\n", encoding="utf-8")

    told = lane_bundle.drop(git_repo, BRANCH, git(lane, "rev-parse", "HEAD"), lane)

    assert WARNED in told
    assert lane.is_dir()


def test_the_sweep_keeps_a_lane_whose_submodule_was_checked_out(git_repo: Path, used: Path) -> None:
    told = lane_bundle.drop(git_repo, BRANCH, git(used, "rev-parse", "HEAD"), used)

    assert WARNED in told
    assert used.is_dir()
