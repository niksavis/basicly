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


def _git(cwd: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    named = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    argv = ["git", *named, "-c", "protocol.file.allow=always", *args]
    done = subprocess.run(argv, cwd=cwd, check=True, capture_output=True, text=True, env=env)
    return done.stdout.strip()


def _commit(cwd: Path, name: str) -> str:
    (cwd / name).write_text("work\n", encoding="utf-8")
    _git(cwd, "add", name)
    _git(cwd, "commit", "-q", "-m", f"change {name}")
    return _git(cwd, "rev-parse", "HEAD")


@pytest.fixture
def library(tmp_path: Path) -> Path:
    path = tmp_path / "library"
    _git(tmp_path, "init", "-q", "-b", "main", str(path))
    _commit(path, "base.txt")
    _commit(path, "more.txt")
    return path


@pytest.fixture
def lane(git_repo: Path, library: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(git_repo)
    _git(git_repo, "submodule", "--quiet", "add", str(library), MODULE)
    _git(git_repo, "commit", "-q", "-m", "add the library")
    return worktree.create("lane").path


@pytest.fixture
def used(lane: Path) -> Path:
    _git(lane, "submodule", "--quiet", "update", "--init")
    return lane


def _leave_a_topic(module: Path) -> str:
    _git(module, "switch", "-q", "-c", "topic")
    head = _commit(module, "local.txt")
    _git(module, "switch", "-q", "--detach", "HEAD~1")
    return head


def _refused(lane: Path) -> str:
    with pytest.raises(SystemExit) as refusal:
        worktree.cleanup("lane")
    assert lane.is_dir()
    return str(refusal.value)


def _removed(repo: Path, lane: Path) -> None:
    worktree.cleanup("lane")
    assert not lane.exists()
    assert _git(repo, "branch", "--list", BRANCH) == ""


def _land_pointer(repo: Path, lane: Path) -> None:
    _git(lane, "commit", "-q", "-am", "move the library")
    _git(repo, "merge", "-q", "--no-ff", "-m", "land the lane", BRANCH)


def test_a_lane_whose_submodule_was_never_checked_out_is_removed(
    git_repo: Path, lane: Path
) -> None:
    _commit(lane, "work.txt")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land the lane", BRANCH)

    _removed(git_repo, lane)


def test_a_submodule_that_was_checked_out_keeps_the_lane(used: Path) -> None:
    told = _refused(used)

    assert f"submodule {MODULE} " in told
    assert "commit and push" in told
    assert told.index("commit and push") < told.index("--force")


def _sweep(repo: Path, lane: Path) -> str:
    return lane_bundle.drop(repo, BRANCH, _git(lane, "rev-parse", "HEAD"), lane)


@pytest.mark.parametrize("swept", [False, True])
def test_a_lane_with_several_reasons_names_each_and_then_force(
    git_repo: Path, used: Path, swept: bool
) -> None:
    head = _leave_a_topic(used / MODULE)
    _git(used, "update-index", "--skip-worktree", "README.md")
    (used / "README.md").write_text("not saved\n", encoding="utf-8")
    (used / "scratch.txt").write_text("not saved\n", encoding="utf-8")

    told = _sweep(git_repo, used) if swept else _refused(used)

    reasons = (f"submodule {MODULE} ", "README.md has an edit", "scratch.txt", "--force")
    places = [told.index(reason) for reason in reasons]
    assert places == sorted(places)
    assert told.count("--force") == 1
    assert "discards all of this" in told
    assert _git(used / MODULE, "rev-parse", "topic") == head


def test_a_check_that_fails_does_not_hide_the_submodule(
    used: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(used, "update-index", "--skip-worktree", "README.md")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "missing"))

    told = _refused(used)

    assert f"submodule {MODULE} " in told
    assert "could not list" in told


def test_a_landed_pointer_to_an_unpushed_submodule_commit_keeps_the_lane(
    git_repo: Path, used: Path
) -> None:
    head = _commit(used / MODULE, "local.txt")
    _land_pointer(git_repo, used)

    assert f"submodule {MODULE} " in _refused(used)
    assert _git(used / MODULE, "rev-parse", "HEAD") == head


def test_an_edit_that_a_stopped_rebase_in_a_submodule_holds_keeps_the_lane(used: Path) -> None:
    (used / MODULE / "base.txt").write_text("not saved\n", encoding="utf-8")
    with pytest.raises(subprocess.CalledProcessError):
        _git(used / MODULE, "rebase", "-q", "--autostash", "-x", "false", "HEAD~1")
    assert _git(used, "status", "--porcelain") == ""

    assert f"submodule {MODULE} " in _refused(used)


def test_an_unpushed_commit_below_a_repository_inside_the_folder_keeps_the_lane(
    git_repo: Path, library: Path, lane: Path, tmp_path: Path
) -> None:
    outer = tmp_path / "outer"
    _git(tmp_path, "init", "-q", "-b", "main", str(outer))
    _git(outer, "submodule", "--quiet", "add", str(library), "inner")
    _git(outer, "commit", "-q", "-m", "add the inner library")
    _git(lane, "clone", "-q", str(outer), "own")
    _git(lane / "own", "submodule", "--quiet", "update", "--init")
    _leave_a_topic(lane / "own" / "inner")
    _git(lane, "add", "own")
    _land_pointer(git_repo, lane)

    assert "submodule own " in _refused(lane)


@pytest.mark.parametrize("leave", [("rm", "-q"), ("submodule", "--quiet", "deinit", "-f")])
def test_a_submodule_without_a_folder_keeps_the_lane_and_its_commit_can_be_pushed(
    git_repo: Path, library: Path, used: Path, leave: tuple[str, ...]
) -> None:
    head = _leave_a_topic(used / MODULE)
    _git(used, *leave, MODULE)
    _git(used, "commit", "-q", "--allow-empty", "-m", "leave the library")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land the lane", BRANCH)
    store = git_repo / ".git" / "worktrees" / "lane" / "modules" / MODULE
    way = (f"--git-dir={store}", f"--work-tree={store}")

    told = _refused(used)

    assert f"submodule {MODULE} " in told
    assert f"`git {' '.join(way)}`" in told
    _git(git_repo, *way, "push", "-q", "origin", "topic")
    assert _git(library, "rev-parse", "topic") == head


def test_a_damaged_submodule_keeps_the_lane_and_is_named(git_repo: Path, used: Path) -> None:
    store = git_repo / ".git" / "worktrees" / "lane" / "modules" / MODULE
    (store / "HEAD").write_text("damaged\n", encoding="utf-8")

    told = _refused(used)

    assert f"submodule {MODULE} cannot be read" in told
    assert str(used) in told
    assert "Run git" not in told


@pytest.mark.parametrize("lost", [("HEAD",), ("objects",), ("HEAD", "objects")])
def test_submodule_data_that_cannot_be_read_gets_no_invented_name(
    git_repo: Path, used: Path, lost: tuple[str, ...]
) -> None:
    _git(used, "submodule", "--quiet", "deinit", "-f", MODULE)
    store = git_repo / ".git" / "worktrees" / "lane" / "modules" / MODULE
    for name in lost:
        part = store / name
        shutil.rmtree(part) if part.is_dir() else part.unlink()

    told = _refused(used)

    assert "submodule data of this lane cannot be read" in told
    assert str(used) in told
    assert f"submodule {MODULE}" not in told
    assert "--git-dir" not in told


def test_a_file_in_the_folder_of_a_submodule_without_a_checkout_keeps_the_lane(
    git_repo: Path, lane: Path
) -> None:
    (lane / MODULE / "new.txt").write_text("not saved\n", encoding="utf-8")
    assert _git(lane, "status", "--porcelain") == ""

    told = _refused(lane)

    assert f"submodule {MODULE} holds files" in told
    (lane / MODULE / "new.txt").unlink()
    _removed(git_repo, lane)


def test_submodule_data_that_cannot_be_listed_keeps_the_lane(git_repo: Path, lane: Path) -> None:
    (git_repo / ".git" / "worktrees" / "lane" / "modules").write_text("", encoding="utf-8")

    assert "could not list" in _refused(lane)


def test_force_removes_a_lane_whose_submodule_was_checked_out(
    used: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    worktree.cleanup("lane", force=True)

    assert not used.exists()
    assert f"submodule {MODULE} " in capsys.readouterr().out


HIDING = pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])


@HIDING
def test_an_edit_that_git_status_hides_keeps_the_lane(lane: Path, flag: str) -> None:
    _git(lane, "update-index", flag, "README.md")
    (lane / "README.md").write_text("not saved\n", encoding="utf-8")
    assert _git(lane, "status", "--porcelain") == ""

    told = _refused(lane)

    assert "README.md" in told
    assert (lane / "README.md").read_text(encoding="utf-8") == "not saved\n"


@HIDING
def test_a_folder_in_place_of_a_marked_file_keeps_the_lane(lane: Path, flag: str) -> None:
    _git(lane, "update-index", flag, "README.md")
    (lane / "README.md").unlink()
    (lane / "README.md").mkdir()
    (lane / "README.md" / "new.txt").write_text("not saved\n", encoding="utf-8")
    assert _git(lane, "status", "--porcelain") == ""

    assert "README.md" in _refused(lane)


@HIDING
def test_a_hidden_file_without_an_edit_does_not_keep_the_lane(
    git_repo: Path, lane: Path, flag: str
) -> None:
    _git(lane, "update-index", flag, "README.md")
    text = (lane / "README.md").read_bytes()
    (lane / "README.md").write_bytes(text)

    _removed(git_repo, lane)


def test_a_file_that_a_sparse_checkout_leaves_out_does_not_keep_the_lane(
    git_repo: Path, lane: Path
) -> None:
    _git(lane, "update-index", "--skip-worktree", "README.md")
    (lane / "README.md").unlink()

    _removed(git_repo, lane)


def test_the_sweep_keeps_a_lane_with_an_edit_that_git_status_hides(
    git_repo: Path, lane: Path
) -> None:
    _git(lane, "update-index", "--assume-unchanged", "README.md")
    (lane / "README.md").write_text("not saved\n", encoding="utf-8")

    told = lane_bundle.drop(git_repo, BRANCH, _git(lane, "rev-parse", "HEAD"), lane)

    assert "README.md" in told
    assert lane.is_dir()


def test_the_sweep_names_a_submodule_that_was_checked_out(git_repo: Path, used: Path) -> None:
    told = lane_bundle.drop(git_repo, BRANCH, _git(used, "rev-parse", "HEAD"), used)

    assert f"submodule {MODULE} " in told
    assert used.is_dir()
