from __future__ import annotations

import os
import subprocess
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
    return path


@pytest.fixture
def lane(git_repo: Path, library: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(git_repo)
    _git(git_repo, "submodule", "--quiet", "add", str(library), MODULE)
    _git(git_repo, "commit", "-q", "-m", "add the library")
    path = worktree.create("lane").path
    _git(path, "submodule", "--quiet", "update", "--init")
    return path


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
    _git(repo, "merge", "-q", "--squash", BRANCH)
    _git(repo, "commit", "-q", "-m", "land the lane")


def test_a_landed_pointer_to_an_unpushed_submodule_commit_keeps_the_lane(
    git_repo: Path, lane: Path
) -> None:
    head = _commit(lane / MODULE, "local.txt")
    _land_pointer(git_repo, lane)

    told = _refused(lane)

    assert MODULE in told
    assert head[:12] in told
    assert _git(lane / MODULE, "rev-parse", "HEAD") == head


def test_an_unpushed_branch_of_a_removed_submodule_folder_keeps_the_lane(lane: Path) -> None:
    _git(lane / MODULE, "switch", "-q", "-c", "topic")
    head = _commit(lane / MODULE, "local.txt")
    _git(lane, "submodule", "--quiet", "deinit", "-f", MODULE)
    assert _git(lane, "status", "--porcelain") == ""

    told = _refused(lane)

    assert MODULE in told
    assert head[:12] in told


def test_a_stash_in_a_submodule_keeps_the_lane(lane: Path) -> None:
    (lane / MODULE / "base.txt").write_text("not saved\n", encoding="utf-8")
    _git(lane / MODULE, "stash", "-q")

    assert MODULE in _refused(lane)


def test_an_unpushed_commit_in_a_nested_submodule_keeps_the_lane(
    git_repo: Path, library: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outer = tmp_path / "outer"
    _git(tmp_path, "init", "-q", "-b", "main", str(outer))
    _git(outer, "submodule", "--quiet", "add", str(library), "inner")
    _git(outer, "commit", "-q", "-m", "add the inner library")
    monkeypatch.chdir(git_repo)
    _git(git_repo, "submodule", "--quiet", "add", str(outer), "outer")
    _git(git_repo, "commit", "-q", "-m", "add the outer library")
    lane = worktree.create("lane").path
    _git(lane, "submodule", "--quiet", "update", "--init", "--recursive")
    _git(lane / "outer" / "inner", "switch", "-q", "-c", "topic")
    head = _commit(lane / "outer" / "inner", "local.txt")
    _git(lane / "outer" / "inner", "switch", "-q", "--detach", "HEAD~1")

    told = _refused(lane)

    assert "outer/inner" in told
    assert head[:12] in told


def test_an_unpushed_commit_in_a_repository_inside_the_folder_keeps_the_lane(
    git_repo: Path, library: Path, lane: Path
) -> None:
    _git(lane, "clone", "-q", str(library), "own")
    head = _commit(lane / "own", "local.txt")
    _git(lane, "add", "own")
    _land_pointer(git_repo, lane)

    told = _refused(lane)

    assert "own" in told
    assert head[:12] in told


def test_a_pushed_submodule_commit_does_not_keep_the_lane(git_repo: Path, lane: Path) -> None:
    _commit(lane / MODULE, "local.txt")
    _git(lane / MODULE, "push", "-q", "origin", "HEAD:refs/heads/topic")
    _land_pointer(git_repo, lane)

    _removed(git_repo, lane)


def test_a_commit_that_the_submodule_of_the_main_checkout_holds_does_not_keep_the_lane(
    git_repo: Path, lane: Path
) -> None:
    _commit(lane / MODULE, "local.txt")
    _git(git_repo / MODULE, "fetch", "-q", str(lane / MODULE), "HEAD:refs/heads/topic")
    _land_pointer(git_repo, lane)

    _removed(git_repo, lane)


def test_a_commit_that_only_another_removed_checkout_holds_keeps_the_lane(
    git_repo: Path, lane: Path, tmp_path: Path
) -> None:
    other = worktree.create("other").path
    _git(other, "submodule", "--quiet", "update", "--init")
    head = _commit(lane / MODULE, "local.txt")
    _git(other / MODULE, "fetch", "-q", str(lane / MODULE), "HEAD:refs/heads/topic")
    other.rename(tmp_path / "moved-away")
    _land_pointer(git_repo, lane)

    assert head[:12] in _refused(lane)


def test_a_commit_that_only_a_tag_of_the_remote_holds_does_not_keep_the_lane(
    git_repo: Path, library: Path, lane: Path
) -> None:
    _git(library, "switch", "-q", "--detach")
    _commit(library, "released.txt")
    _git(library, "tag", "-a", "-m", "released", "v2")
    _git(lane / MODULE, "fetch", "-q", "--tags", "origin")
    _git(lane / MODULE, "switch", "-q", "--detach", "v2")
    _land_pointer(git_repo, lane)

    _removed(git_repo, lane)


def test_a_remote_that_does_not_answer_keeps_the_lane_and_is_named(
    library: Path, lane: Path, tmp_path: Path
) -> None:
    head = _commit(lane / MODULE, "local.txt")
    _git(lane / MODULE, "switch", "-q", "-c", "topic")
    _git(lane / MODULE, "switch", "-q", "--detach", "HEAD~1")
    library.rename(tmp_path / "gone")

    told = _refused(lane)

    assert head[:12] in told
    assert "no answer from origin" in told


def test_a_commit_that_only_a_local_tag_holds_keeps_the_lane(lane: Path) -> None:
    head = _commit(lane / MODULE, "local.txt")
    _git(lane / MODULE, "tag", "v3")
    _git(lane / MODULE, "switch", "-q", "--detach", "HEAD~1")

    assert head[:12] in _refused(lane)


def test_a_submodule_that_git_cannot_read_keeps_the_lane(git_repo: Path, lane: Path) -> None:
    _git(lane, "submodule", "--quiet", "deinit", "-f", MODULE)
    store = git_repo / ".git" / "worktrees" / "lane" / "modules" / MODULE
    (store / "HEAD").write_text("damaged\n", encoding="utf-8")

    told = _refused(lane)

    assert MODULE in told
    assert "could not" in told


def test_force_removes_a_lane_with_an_unpushed_submodule_commit(
    git_repo: Path, lane: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane / MODULE, "local.txt")
    _land_pointer(git_repo, lane)

    worktree.cleanup("lane", force=True)

    assert not lane.exists()
    assert head[:12] in capsys.readouterr().out


HIDING = pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])


@HIDING
@pytest.mark.parametrize("folder", [".", MODULE])
def test_an_edit_that_git_status_hides_keeps_the_lane(lane: Path, flag: str, folder: str) -> None:
    name = "README.md" if folder == "." else "base.txt"
    _git(lane / folder, "update-index", flag, name)
    (lane / folder / name).write_text("not saved\n", encoding="utf-8")
    assert _git(lane, "status", "--porcelain") == ""

    told = _refused(lane)

    assert name in told
    assert (lane / folder / name).read_text(encoding="utf-8") == "not saved\n"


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
