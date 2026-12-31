from __future__ import annotations

import contextlib
import os
import subprocess
from pathlib import Path

import pytest

from basicly import held_branch, worktree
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

    assert "took a change back" in _kept(git_repo, _git(lane.path, "rev-parse", "HEAD"), capsys)


def test_a_removed_change_beside_landed_work_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(lane.path, "README.md", "an idea\n")
    _commit(lane.path, "README.md", "hi\n")
    head = _commit(lane.path, "work.txt")
    _squash(git_repo)

    assert "took a change back" in _kept(git_repo, head, capsys)


def test_a_removed_change_of_a_file_named_with_a_blank_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(git_repo, "config", "core.quotePath", "false")
    blank = "\N{NO-BREAK SPACE}"
    _commit(lane.path, blank)
    _drop(lane.path, blank)
    head = _commit(lane.path, "work.txt")
    _squash(git_repo)

    assert "took a change back" in _kept(git_repo, head, capsys)


def test_a_commit_that_changes_no_file_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(lane.path, "commit", "-q", "--allow-empty", "-m", "a note that nothing else holds")
    head = _git(lane.path, "rev-parse", "HEAD")

    printed = _kept(git_repo, head, capsys)

    assert head[:12] in printed and "its commits change no file" in printed


def test_a_resolution_that_a_later_commit_removed_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(git_repo, "README.md", "from main\n")
    _git(lane.path, "merge", "-q", "--no-ff", "--no-commit", "main")
    (lane.path / "merged.txt").write_text("only in the merge\n", encoding="utf-8")
    _git(lane.path, "add", "merged.txt")
    _git(lane.path, "commit", "-q", "-m", "merge main")
    _drop(lane.path, "merged.txt")

    assert "merge commit" in _kept(git_repo, _git(lane.path, "rev-parse", "HEAD"), capsys)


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


def test_a_squash_that_the_base_holds_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(lane.path, "work.txt", "first\n")
    _commit(lane.path, "work.txt", "second\n")
    head = _commit(lane.path, "more.txt")
    _commit(git_repo, "sibling.txt")
    _squash(git_repo)

    assert "a squash or a rebase landed its files" in _kept(git_repo, head, capsys)

    worktree.cleanup("lane", force=True)

    assert _git(git_repo, "branch", "--list", BRANCH) == ""
    assert worktree.load_session("lane", git_repo) is None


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


def _pointer(cwd: Path, name: str, sha: str) -> None:
    _git(cwd, "update-index", "--add", "--cacheinfo", f"160000,{sha},{name}")
    _git(cwd, "commit", "-q", "-m", f"point {name} at {sha[:7]}")


def test_a_detached_main_checkout_does_not_prove_the_lane(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(git_repo)
    _git(git_repo, "checkout", "-q", "--detach")
    lane = worktree.create("lane")
    head = _commit(lane.path, "work.txt")
    _git(git_repo, "checkout", "-q", "--detach", BRANCH)

    assert "names no branch" in _kept(git_repo, head, capsys)


@pytest.mark.parametrize("detached", [True, False])
def test_a_worktree_without_a_record_keeps_a_branch_that_git_does_not_delete(
    git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, detached: bool
) -> None:
    monkeypatch.chdir(git_repo)
    _on_origin(git_repo, tmp_path)
    folder = tmp_path / "loose"
    _git(git_repo, "worktree", "add", "-q", "-b", "topic", str(folder), "main")
    _commit(folder, "first.txt")
    _git(folder, "push", "-q", "-u", "origin", "topic")
    head = _commit(folder, "second.txt")
    _git(git_repo, "checkout", "-q", *(["--detach", "topic"] if detached else ["-b", "trial"]))
    if not detached:
        _git(git_repo, "merge", "-q", "topic")

    worktree.cleanup("loose")

    assert _git(git_repo, "rev-parse", "refs/heads/topic") == head


def test_a_worktree_without_a_record_keeps_a_branch_that_the_checkout_lacks(
    git_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(git_repo)
    folder = tmp_path / "loose"
    _git(git_repo, "worktree", "add", "-q", "-b", "topic", str(folder), "main")
    head = _commit(folder, "work.txt")

    worktree.cleanup("loose")

    assert _git(git_repo, "rev-parse", "refs/heads/topic") == head
    printed = capsys.readouterr().out
    assert "read it with git log -p" in printed and "git branch" not in printed
    assert "record of" not in printed and "clean up again" not in printed


def test_the_step_with_force_works_while_the_lane_record_stays(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane.path, "work.txt")
    assert "clean up again with --force" in _kept(git_repo, head, capsys)

    worktree.cleanup("lane", force=True)

    assert _git(git_repo, "for-each-ref", f"refs/heads/{BRANCH}") == ""
    assert worktree.load_session("lane", git_repo) is None


def test_a_branch_that_another_folder_uses_gets_no_step_with_force(
    git_repo: Path, lane: worktree.Session, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane.path, "work.txt")
    _git(git_repo, "worktree", "add", "-q", "--force", str(tmp_path / "other"), BRANCH)

    printed = _kept(git_repo, head, capsys)

    assert "read it with git log -p" in printed and "--force" not in printed


def test_a_loose_folder_gets_no_step_from_the_record_of_another_lane(
    git_repo: Path, lane: worktree.Session, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane.path, "work.txt")
    _git(lane.path, "checkout", "-q", "--detach")
    _git(git_repo, "worktree", "add", "-q", str(tmp_path / "loose"), BRANCH)

    worktree.cleanup("loose")

    printed = capsys.readouterr().out
    assert _git(git_repo, "rev-parse", f"refs/heads/{BRANCH}") == head
    assert "read it with git log -p" in printed
    assert "--force" not in printed and "record" not in printed
    assert worktree.load_session("lane", git_repo) is not None


def test_a_copy_on_origin_that_stays_names_no_record_that_does_not_exist(
    git_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(git_repo)
    _on_origin(git_repo, tmp_path)
    folder = tmp_path / "loose"
    _git(git_repo, "worktree", "add", "-q", "-b", "harness/loose", str(folder), "main")
    _commit(folder, "work.txt")
    _git(folder, "push", "-q", "origin", "harness/loose")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", "harness/loose")
    _git(git_repo, "push", "-q", "origin", "main")
    _git(git_repo, "remote", "set-head", "origin", "main")

    worktree.cleanup("loose")

    printed = capsys.readouterr().out
    assert "kept origin/harness/loose" in printed and "record" not in printed


def test_a_base_that_was_renamed_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    head = _commit(lane.path, "work.txt")
    _squash(git_repo)
    _git(git_repo, "branch", "-m", "main", "trunk")

    assert "names no branch" in _kept(git_repo, head, capsys)


def test_a_hidden_submodule_change_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(git_repo, "config", "diff.ignoreSubmodules", "all")
    _pointer(lane.path, "mod", _git(git_repo, "rev-parse", "HEAD"))
    (lane.path / "mod").mkdir()
    head = _commit(lane.path, "work.txt")
    _git(git_repo, "cherry-pick", BRANCH)

    assert "mod" in _kept(git_repo, head, capsys)


def test_an_empty_commit_of_the_base_does_not_stand_for_one_of_the_lane(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(lane.path, "commit", "-q", "--allow-empty", "-m", "a note that nothing else holds")
    head = _git(lane.path, "rev-parse", "HEAD")
    _git(git_repo, "commit", "-q", "--allow-empty", "-m", "start the checks")

    assert head[:12] in _kept(git_repo, head, capsys)


def test_a_file_that_two_merges_add_and_remove_keeps_the_branch(
    git_repo: Path, lane: worktree.Session, capsys: pytest.CaptureFixture[str]
) -> None:
    _commit(git_repo, "one.txt")
    _git(lane.path, "merge", "-q", "--no-ff", "--no-commit", "main")
    (lane.path / "merged.txt").write_text("only in the merge\n", encoding="utf-8")
    _git(lane.path, "add", "merged.txt")
    _git(lane.path, "commit", "-q", "-m", "merge main")
    _commit(git_repo, "two.txt")
    _git(lane.path, "merge", "-q", "--no-ff", "--no-commit", "main")
    _git(lane.path, "rm", "-q", "-f", "merged.txt")
    _git(lane.path, "commit", "-q", "-m", "merge main again")

    assert "merge commit" in _kept(git_repo, _git(lane.path, "rev-parse", "HEAD"), capsys)


def test_a_deleted_branch_is_not_reported_as_kept(
    git_repo: Path, lane: worktree.Session, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _on_origin(git_repo, tmp_path)
    _commit(lane.path, "work.txt")
    _git(lane.path, "push", "-q", "-u", "origin", BRANCH)
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", BRANCH)
    _git(git_repo, "push", "-q", "origin", "main")
    late = _git(git_repo, "commit-tree", f"{BRANCH}^{{tree}}", "-p", BRANCH, "-m", "late")
    _git(git_repo, "push", "-q", "origin", f"{late}:refs/heads/{BRANCH}")
    capsys.readouterr()

    worktree.cleanup("lane")

    printed = capsys.readouterr().out
    assert f"deleted branch {BRANCH}" in printed
    assert f"kept branch {BRANCH}" not in printed
    assert f"origin/{BRANCH}" in printed


def test_the_automatic_prune_keeps_a_branch_that_landed_by_content(
    git_repo: Path, lane: worktree.Session
) -> None:
    head = _commit(lane.path, "work.txt")
    _squash(git_repo)

    worktree.cleanup("lane", local_only=True)

    assert _git(git_repo, "rev-parse", f"refs/heads/{BRANCH}") == head


@pytest.mark.parametrize(
    "command", [["bisect", "start", BRANCH, f"{BRANCH}~2"], ["rebase", "-x", "false", "HEAD~2"]]
)
def test_a_branch_that_another_folder_bisects_or_rebases_stays(
    git_repo: Path,
    lane: worktree.Session,
    tmp_path: Path,
    command: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    for name in ("one.txt", "two.txt", "three.txt"):
        _commit(lane.path, name)
    head = _git(lane.path, "rev-parse", "HEAD")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", BRANCH)
    other = tmp_path / "other"
    _git(git_repo, "worktree", "add", "-q", "--force", str(other), BRANCH)
    with contextlib.suppress(subprocess.CalledProcessError):
        _git(other, *command)
    assert _git(other, "branch", "--show-current") == ""

    assert "a git operation can be stopped; look in other" in _kept(git_repo, head, capsys)


def test_a_commit_after_the_proof_keeps_the_branch(
    git_repo: Path,
    lane: worktree.Session,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    head = _commit(lane.path, "work.txt")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", BRANCH)
    later = _git(git_repo, "commit-tree", f"{head}^{{tree}}", "-p", head, "-m", "later work")
    holding = held_branch.holding_base

    def moved(main: Path, branch: str, base: str | None) -> tuple[str, str]:
        found = holding(main, branch, base)
        _git(git_repo, "update-ref", f"refs/heads/{BRANCH}", later)
        return found

    monkeypatch.setattr(held_branch, "holding_base", moved)

    assert "git refused to delete it" in _kept(git_repo, later, capsys)
