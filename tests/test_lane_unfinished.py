from __future__ import annotations

import contextlib
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from basicly import lane_bundle, lane_prune, lane_sweep, lane_unseen, worktree
from tests.test_lane_unseen import BRANCH, commit, git, lane, library, removed
from tests.test_worktree import _stub_provisioning, git_repo

__all__ = ["_stub_provisioning", "git_repo", "lane", "library"]

UNFINISHED = "an unfinished git operation or its saved edits"


@pytest.fixture
def landed(git_repo: Path, lane: Path) -> Path:
    commit(lane, "first.txt")
    commit(lane, "second.txt")
    git(git_repo, "merge", "-q", "--no-ff", "-m", "land the lane", BRANCH)
    return lane


def _stop_a_rebase(lane: Path) -> None:
    git(lane, "rebase", "--autostash", "--exec", "exit 1", "HEAD~1", check=False)
    git(lane, "checkout", "-q", BRANCH)


def _stop_an_am(lane: Path) -> None:
    patch = git(lane, "format-patch", "--stdout", "-1", "HEAD")
    git(lane, "am", check=False, typed=f"{patch}\n")


def _stop_a_merge(lane: Path) -> None:
    git(lane, "merge", "--autostash", "--no-ff", "--no-commit", "-s", "ours", "main")


def _stop_a_cherry_pick(lane: Path) -> None:
    git(lane, "cherry-pick", "HEAD", check=False)


def _stop_a_revert(lane: Path) -> None:
    git(lane, "revert", "--no-commit", "HEAD")
    git(lane, "checkout", "-q", "HEAD", "--", ".")


def _start_a_bisect(lane: Path) -> None:
    git(lane, "bisect", "start")


STOPPED = {
    "rebase-merge": _stop_a_rebase,
    "rebase-apply": _stop_an_am,
    "MERGE_HEAD": _stop_a_merge,
    "CHERRY_PICK_HEAD": _stop_a_cherry_pick,
    "REVERT_HEAD": _stop_a_revert,
    "BISECT_LOG": _start_a_bisect,
}


@pytest.mark.parametrize("mark", STOPPED)
def test_a_lane_with_an_unfinished_operation_is_kept(landed: Path, mark: str) -> None:
    STOPPED[mark](landed)
    assert git(landed, "status", "--porcelain", "--ignored=matching") == ""

    with pytest.raises(SystemExit) as refusal:
        worktree.cleanup("lane")

    assert landed.is_dir()
    assert mark in str(refusal.value)
    assert UNFINISHED in str(refusal.value)


@pytest.mark.parametrize("stop", [_stop_a_rebase, _stop_a_merge])
def test_a_lane_whose_edit_is_only_in_an_autostash_is_kept(
    git_repo: Path, landed: Path, stop: Callable[[Path], None]
) -> None:
    (landed / "README.md").write_text("not saved\n", encoding="utf-8")
    stop(landed)
    assert "not saved" not in (landed / "README.md").read_text(encoding="utf-8")
    assert git(landed, "status", "--porcelain") == ""

    with pytest.raises(SystemExit):
        worktree.cleanup("lane")
    told = lane_bundle.drop(git_repo, BRANCH, git(landed, "rev-parse", "HEAD"), landed)

    assert UNFINISHED in told
    assert landed.is_dir()


def _swept(repo: Path) -> lane_sweep.Verdict:
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    options = lane_sweep.Options([BRANCH], records=lambda _main: {}, merged_heads=None)
    (verdict,) = [one for one in lane_sweep.sweep(repo, {}, options) if one.branch == BRANCH]
    return verdict


def _rebase_without_a_switch_back(lane: Path) -> None:
    git(lane, "rebase", "--exec", "exit 1", "HEAD~1", check=False)


def _rebase_a_later_branch(lane: Path) -> None:
    git(lane, "checkout", "-q", "-b", "later")
    commit(lane, "third.txt")
    git(lane, "rebase", "--update-refs", "--exec", "exit 1", "HEAD~2", check=False)


def _bisect_to_another_commit(lane: Path) -> None:
    git(lane, "bisect", "start", "HEAD", "HEAD~2")


STOPS = {
    **STOPPED,
    "rebase-merge": _rebase_without_a_switch_back,
    "rebase of a later branch": _rebase_a_later_branch,
    "bisect away": _bisect_to_another_commit,
}


PLACES = ("lane folder on no branch", "lane folder on topic", "elsewhere", "the main checkout")


def _placed(repo: Path, lane: Path, place: str) -> Path:
    if place == "lane folder on topic":
        git(lane, "switch", "-q", "-c", "topic")
    else:
        git(lane, "switch", "-q", "--detach")
    if place == "elsewhere":
        git(repo, "worktree", "add", "-q", "--detach", str(repo.parent / place), BRANCH)
        return repo.parent / place
    if place == "the main checkout":
        git(repo, "switch", "-q", "--detach", BRANCH)
        return repo
    return lane


def _kept(repo: Path) -> str:
    head = git(repo, "rev-parse", BRANCH)
    verdict = _swept(repo)
    assert verdict.action == lane_sweep.KEEP
    assert git(repo, "rev-parse", BRANCH) == head
    assert worktree.list_sessions(repo)
    return verdict.reason


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("stop", STOPS)
def test_the_sweep_keeps_each_branch_while_an_operation_is_stopped_anywhere(
    git_repo: Path, landed: Path, stop: str, place: str
) -> None:
    folder = _placed(git_repo, landed, place)
    STOPS[stop](folder)

    told = _kept(git_repo)

    assert lane_unseen.STOPPED in told
    assert ("the main checkout" if folder == git_repo else folder.name) in told


@pytest.mark.parametrize("change", ["move", "lose .git"])
def test_the_sweep_finds_a_stopped_operation_without_the_lane_folder(
    git_repo: Path, landed: Path, change: str
) -> None:
    git(landed, "switch", "-q", "--detach")
    _stop_a_cherry_pick(landed)
    if change == "move":
        git(git_repo, "worktree", "unlock", str(landed), check=False)
        git(git_repo, "worktree", "move", str(landed), str(git_repo.parent / "new place"))
    else:
        (landed / ".git").unlink()

    assert "CHERRY_PICK_HEAD" in _kept(git_repo)


def _forget(lane: Path) -> None:
    (lane / ".git").unlink()


LOST: dict[str, Callable[[Path], object]] = {
    "moved by hand": lambda folder: folder.rename(folder.with_name("moved")),
    "deleted by hand": shutil.rmtree,
    "without its .git file": _forget,
}
COMMANDS: dict[str, Callable[[Path], object]] = {
    "sweep": _swept,
    "cleanup": lambda _repo: worktree.cleanup("lane", missing_ok=True),
}


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("lost", LOST)
@pytest.mark.parametrize("place", ["lane folder on no branch", "elsewhere"])
def test_no_command_forgets_a_stopped_operation_in_a_folder_that_is_gone(
    git_repo: Path, landed: Path, place: str, lost: str, command: str
) -> None:
    folder = _placed(git_repo, landed, place)
    if folder != landed:
        git(landed, "switch", "-q", BRANCH)
    git(git_repo, "worktree", "unlock", str(landed), check=False)
    _stop_a_cherry_pick(folder)
    own = Path(git(folder, "rev-parse", "--absolute-git-dir"))
    head = git(git_repo, "rev-parse", BRANCH)
    LOST[lost](folder)

    for _again in range(2):
        with contextlib.suppress(SystemExit):
            COMMANDS[command](git_repo)

    assert git(git_repo, "rev-parse", BRANCH) == head
    assert (own / "CHERRY_PICK_HEAD").exists()


@pytest.mark.parametrize("lost", ["moved by hand", "deleted by hand"])
def test_force_removes_the_lost_lane_and_no_other_stopped_operation(
    git_repo: Path, landed: Path, lost: str
) -> None:
    other = _placed(git_repo, landed, "elsewhere")
    owners = [Path(git(one, "rev-parse", "--absolute-git-dir")) for one in (landed, other)]
    for folder in (landed, other):
        _stop_a_cherry_pick(folder)
    LOST["deleted by hand"](other)
    LOST[lost](landed)

    worktree.cleanup("lane", force=True)

    assert git(git_repo, "branch", "--list", BRANCH) == ""
    assert not owners[0].exists()
    assert (owners[1] / "CHERRY_PICK_HEAD").exists()


@pytest.mark.parametrize("gone", [False, True])
def test_cleanup_deletes_no_branch_on_origin_while_an_operation_is_stopped(
    git_repo: Path, landed: Path, tmp_path: Path, gone: bool
) -> None:
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(git_repo, "remote", "add", "origin", str(origin))
    git(git_repo, "push", "-q", "origin", "main", BRANCH, f"{BRANCH}:{BRANCH}-2")
    git(git_repo, "fetch", "-q", "origin")
    other = _placed(git_repo, landed, "elsewhere")
    git(landed, "switch", "-q", BRANCH)
    _start_a_bisect(other)
    if gone:
        git(git_repo, "worktree", "unlock", str(landed), check=False)
        git(git_repo, "worktree", "remove", str(landed))
        git(git_repo, "branch", "-D", BRANCH)

    worktree.cleanup("lane")
    assert len(git(origin, "branch", "--list", f"{BRANCH}*").splitlines()) == 2

    git(other, "bisect", "reset")
    worktree.cleanup("lane")
    assert not git(origin, "branch", "--list", f"{BRANCH}*")


def test_the_sweep_keeps_the_branch_when_a_git_folder_cannot_be_read(
    git_repo: Path, landed: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git(landed, "switch", "-q", "--detach")
    own = Path(git(landed, "rev-parse", "--absolute-git-dir"))
    listed = Path.iterdir

    def refuse(folder: Path) -> Iterator[Path]:
        if folder == own:
            raise PermissionError(folder)
        return listed(folder)

    monkeypatch.setattr(Path, "iterdir", refuse)

    assert "cannot be read" in _kept(git_repo)


def test_a_pull_keeps_each_merged_lane_while_an_operation_is_stopped(
    git_repo: Path, landed: Path
) -> None:
    git(git_repo, "update-ref", "refs/remotes/origin/main", "main")
    git(git_repo, "worktree", "add", "-q", "--detach", str(git_repo.parent / "elsewhere"), BRANCH)
    _start_a_bisect(git_repo.parent / "elsewhere")

    lines = lane_prune.prune(git_repo, {}, records=lambda _main: ({}, ()))

    assert any(lane_unseen.STOPPED in line for line in lines)
    assert landed.is_dir()


def test_the_sweep_removes_the_branch_of_an_idle_folder_that_moved_off_it(
    git_repo: Path, landed: Path
) -> None:
    git(landed, "switch", "-q", "--detach")

    assert _swept(git_repo).action == "removed"
    assert landed.is_dir()


def test_the_sweep_removes_the_lane_after_the_rebase_ends(git_repo: Path, landed: Path) -> None:
    _rebase_without_a_switch_back(landed)
    git(landed, "rebase", "--continue")

    assert _swept(git_repo).action == "removed"
    assert not landed.exists()


def test_a_tag_with_the_name_of_an_operation_does_not_keep_the_lane(
    git_repo: Path, landed: Path
) -> None:
    git(git_repo, "tag", "MERGE_HEAD")

    removed(git_repo, landed)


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
    _stop_a_cherry_pick(lane)

    told = lane_bundle.drop(repo, BRANCH, head, lane)

    assert "CHERRY_PICK_HEAD" in told
    assert lane.is_dir()

    git(lane, "cherry-pick", "--abort")
    git(repo, "worktree", "add", "-q", "--orphan", str(tmp_path / "empty"))

    assert lane_unseen.stopped(repo) == ""

    git(lane, "switch", "-q", "--detach")
    _stop_a_cherry_pick(lane)
    tables = Path(git(lane, "rev-parse", "--absolute-git-dir")) / "reftable" / "tables.list"
    tables.write_text("", encoding="utf-8")
    assert "cannot be read" in lane_unseen.stopped(repo)
    tables.unlink()
    assert "cannot be read" in lane_unseen.stopped(repo)


def test_a_lane_is_removed_after_its_operation_ends(git_repo: Path, landed: Path) -> None:
    _stop_a_rebase(landed)
    git(landed, "rebase", "--abort")

    removed(git_repo, landed)
