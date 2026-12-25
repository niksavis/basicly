from __future__ import annotations

import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from basicly import held_branch, worktree
from tests.test_worktree import (
    _branches,
    _commit_in,
    _git,
    _land_by_replay,
    _stub_provisioning,
    git_repo,
)

__all__ = ["_stub_provisioning", "git_repo"]

HELD = "harness/second"


def _held(repo: Path, monkeypatch: pytest.MonkeyPatch, branch: str = HELD) -> worktree.Session:
    monkeypatch.chdir(repo)
    session = worktree.create("lane")
    _git(session.path, "switch", "-q", "-c", branch)
    _commit_in(session.path, "work.txt")
    return session


def _read(repo: Path, *args: str) -> str:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    done = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True, env=env
    )
    return done.stdout.strip()


def _refused(session: worktree.Session, *, force: bool = False) -> str:
    with pytest.raises(SystemExit) as raised:
        worktree.cleanup("lane", force=force)
    assert session.path.is_dir()
    return str(raised.value)


def test_a_merged_held_branch_is_removed_with_its_lane(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", HELD)

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert _branches(git_repo) == {"main"}
    assert worktree.load_session("lane", git_repo) is None


def test_a_held_branch_landed_by_replay_stays_when_its_lane_is_removed(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = _held(git_repo, monkeypatch)
    _land_by_replay(git_repo, HELD)

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert _branches(git_repo) == {"main", HELD}
    assert f"kept branch {HELD}: main does not hold its last commit" in capsys.readouterr().out


def test_a_held_branch_merged_only_on_origin_is_removed_with_its_lane(
    git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _held(git_repo, monkeypatch)
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(git_repo, "remote", "add", "origin", str(origin))
    _git(git_repo, "push", "-q", "origin", f"{HELD}:main")
    _git(git_repo, "fetch", "-q", "origin")

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert HELD not in _branches(git_repo)


def test_a_held_branch_on_an_unpushed_base_gets_no_step_that_needs_its_lane(
    git_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(git_repo, "remote", "add", "origin", str(origin))
    _git(git_repo, "push", "-q", "origin", "main")
    _held(git_repo, monkeypatch)
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", HELD)

    worktree.cleanup("lane")

    assert HELD in _branches(git_repo)
    printed = capsys.readouterr().out
    kept = next(line for line in printed.splitlines() if f"kept branch {HELD}" in line)
    assert "read it with git log -p" in kept and "main holds it" in kept
    assert "clean up again" not in kept and "git branch" not in kept


def test_a_held_branch_without_the_harness_prefix_stays_when_its_lane_is_removed(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = _held(git_repo, monkeypatch, "topic")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", "topic")

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert _branches(git_repo) == {"main", "topic"}
    assert "kept branch topic" in capsys.readouterr().out


def test_a_held_branch_of_another_lane_stays_when_this_lane_is_removed(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(git_repo)
    other = worktree.create("second")
    _git(other.path, "switch", "-q", "-c", "topic")
    session = worktree.create("lane")
    _git(session.path, "switch", "-q", HELD)

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert HELD in _branches(git_repo)
    assert f"kept branch {HELD}" in capsys.readouterr().out


@pytest.mark.parametrize("force", [False, True])
def test_an_unmerged_held_branch_is_refused_by_name_and_reason(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, force: bool
) -> None:
    session = _held(git_repo, monkeypatch)

    said = _refused(session, force=force)

    assert HELD in said
    assert "work.txt" in said
    assert {HELD, "harness/lane"} <= _branches(git_repo)


@pytest.mark.parametrize("force", [False, True])
def test_a_merged_held_branch_with_unsaved_work_is_refused_by_name_and_reason(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, force: bool
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", HELD)
    (session.path / "unsaved.txt").write_text("unsaved\n", encoding="utf-8")

    said = _refused(session, force=force)

    assert HELD in said
    assert "unsaved.txt" in said
    assert (session.path / "unsaved.txt").is_file()


def test_a_detached_folder_is_refused_with_the_reason(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(session.path, "switch", "-q", "--detach")

    assert "no branch" in _refused(session, force=True)


def test_the_automatic_prune_is_refused_for_a_merged_held_branch(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", HELD)

    with pytest.raises(SystemExit, match=HELD):
        worktree.cleanup("lane", local_only=True)

    assert session.path.is_dir()


def test_a_tag_with_the_name_of_an_unmerged_held_branch_does_not_prove_it(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(git_repo, "tag", HELD, "main")

    assert "work.txt" in _refused(session)
    _git(git_repo, "tag", "-d", HELD)
    assert HELD in _branches(git_repo)


def test_a_tag_with_the_name_of_the_unmerged_lane_branch_does_not_prove_it(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repo)
    session = worktree.create("lane")
    _commit_in(session.path, "work.txt")
    _git(git_repo, "tag", "harness/lane", "main")

    worktree.cleanup("lane")

    _git(git_repo, "tag", "-d", "harness/lane")
    assert "harness/lane" in _branches(git_repo)


@pytest.mark.parametrize("base", ["refs/heads/harness/second", "heads/harness/second", "HEAD"])
def test_a_base_that_is_no_branch_name_does_not_prove_a_held_branch(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, base: str
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(git_repo, "switch", "-q", "--detach", HELD)
    worktree.save_session(replace(session, base=base), git_repo)

    assert "names no branch" in _refused(session)
    assert HELD in _branches(git_repo)


def test_force_keeps_the_unmerged_lane_branch_beside_a_merged_held_branch(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repo)
    session = worktree.create("lane")
    _commit_in(session.path, "own.txt")
    _git(session.path, "switch", "-q", "-c", HELD, "main")

    worktree.cleanup("lane", force=True)

    assert not session.path.exists()
    assert _branches(git_repo) == {"main", "harness/lane"}


def test_a_held_branch_whose_commits_are_not_in_the_base_stays_when_its_lane_is_removed(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(session.path, "rm", "-q", "work.txt")
    _git(session.path, "commit", "-q", "-m", "drop the work")

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert HELD in _branches(git_repo)
    assert f"kept branch {HELD}" in capsys.readouterr().out


def test_a_folder_with_the_name_of_a_merged_held_branch_does_not_stop_the_proof(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", HELD)
    (git_repo / HELD).mkdir(parents=True)

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert HELD not in _branches(git_repo)


def test_a_held_branch_with_a_merge_commit_that_the_base_lacks_stays_with_that_reason(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = _held(git_repo, monkeypatch)
    for side in ("one", "two"):
        _git(session.path, "switch", "-q", "-c", side, "main")
        _commit_in(session.path, f"{side}.txt")
    _git(git_repo, "cherry-pick", HELD, "one", "two")
    _git(session.path, "switch", "-q", HELD)
    _git(session.path, "merge", "-q", "--no-ff", "--no-commit", "one")
    (session.path / "merge-only.txt").write_text("only here\n", encoding="utf-8")
    _git(session.path, "add", "merge-only.txt")
    _git(session.path, "commit", "-q", "-m", "merge one")
    _git(session.path, "merge", "-q", "--no-ff", "--no-commit", "two")
    _git(session.path, "rm", "-q", "-f", "merge-only.txt")
    _git(session.path, "commit", "-q", "-m", "merge two")

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert HELD in _branches(git_repo)
    said = capsys.readouterr().out
    assert f"kept branch {HELD}" in said
    assert "merge commit" in said


def test_a_commit_written_between_the_proof_and_the_delete_keeps_the_held_branch(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", HELD)
    tree = _read(git_repo, "rev-parse", f"{HELD}^{{tree}}")
    late = _read(git_repo, "commit-tree", tree, "-p", HELD, "-m", "late")
    prove = held_branch.holding_base

    def proof_then_commit(main: Path, branch: str, base: str) -> tuple[str, str]:
        found = prove(main, branch, base)
        if branch == HELD:
            _git(git_repo, "update-ref", f"refs/heads/{HELD}", late)
        return found

    monkeypatch.setattr(held_branch, "holding_base", proof_then_commit)

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert _read(git_repo, "rev-parse", f"refs/heads/{HELD}") == late
    assert f"kept branch {HELD}: git refused to delete it" in capsys.readouterr().out


def test_the_settings_of_a_deleted_held_branch_go_with_it(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _held(git_repo, monkeypatch)
    _git(git_repo, "config", f"branch.{HELD}.description", "second")
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", HELD)

    worktree.cleanup("lane")

    assert HELD not in _branches(git_repo)
    assert HELD not in _read(git_repo, "config", "--local", "--list")


def test_a_merged_held_branch_that_another_folder_uses_stays(
    git_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    session = _held(git_repo, monkeypatch)
    _git(git_repo, "merge", "-q", "--no-ff", "-m", "land", HELD)
    _git(git_repo, "worktree", "add", "-q", "--force", str(tmp_path / "other"), HELD)

    worktree.cleanup("lane")

    assert not session.path.exists()
    assert HELD in _branches(git_repo)
    assert f"kept branch {HELD}" in capsys.readouterr().out
