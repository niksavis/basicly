from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basicly import cli, lane_meta, lane_owner, tracker, worktree
from tests import flipped_tracker

NOW = datetime(2026, 12, 11, 8, 0, tzinfo=UTC)
CLEAN = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=CLEAN
    )
    return done.stdout


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "README.md").write_text("hi\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    return repo


@pytest.fixture
def tracked_repo(git_repo: Path) -> Path:
    return flipped_tracker.flipped_repo(git_repo)


@pytest.fixture(autouse=True)
def _stub_provisioning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worktree, "provision_deps", lambda *_a, **_kw: ["deps: stubbed"])
    monkeypatch.setattr(worktree, "install_worktree_hooks", lambda _wt: "hooks: stubbed")


def test_cli_worktree_create_list_cleanup(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(git_repo)
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "creator")

    assert cli.main(["worktree", "create", "cli-a", "--record", "app-1"]) == 0
    assert (git_repo.parent / "repo.worktrees" / "cli-a").is_dir()
    assert lane_owner.owner(worktree.session_file("cli-a", git_repo)) == "creator"
    assert cli.main(["worktree", "list"]) == 0

    assert cli.main(["worktree", "cleanup", "cli-a"]) == 0
    assert worktree.load_session("cli-a", git_repo) is None


def test_cli_worktree_enforces_concurrency_cap(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (git_repo / "basicly.toml").write_text("[worktree]\nconcurrency = 1\n", encoding="utf-8")
    monkeypatch.chdir(git_repo)

    assert cli.main(["worktree", "create", "first", "--record", "app-1"]) == 0
    assert cli.main(["worktree", "create", "second", "--record", "app-2"]) == 1
    assert worktree.load_session("second", git_repo) is None


def test_cli_worktree_uses_configured_base_branch(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(git_repo, "branch", "develop")
    (git_repo / "basicly.toml").write_text(
        '[worktree]\nbase_branch = "develop"\n', encoding="utf-8"
    )
    monkeypatch.chdir(git_repo)

    assert cli.main(["worktree", "create", "on-develop", "--record", "app-1"]) == 0
    session = worktree.load_session("on-develop", git_repo)
    assert session is not None
    assert session.base == "develop"


def test_cli_create_binds_nothing_for_a_name_that_is_not_a_record(
    tracked_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.chdir(tracked_repo)

    assert cli.main(["worktree", "create", "not-a-record", "--record", "app-1"]) == 0

    assert worktree.load_session("not-a-record", tracked_repo) is not None
    assert tracker.read_record(tracked_repo, "not-a-record") is None
    assert flipped_tracker.ledger_events(tracked_repo) == []


def test_a_name_that_is_no_record_and_no_record_flag_is_refused_with_the_fix(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(git_repo)

    assert cli.main(["worktree", "create", "sfa"]) == 2

    assert "run: basicly worktree create sfa --record RECORD" in capsys.readouterr().err
    assert worktree.load_session("sfa", git_repo) is None
    assert not (git_repo.parent / "repo.worktrees" / "sfa").exists()


def test_a_name_that_is_a_record_is_its_own_record(
    tracked_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flipped_tracker.seed(tracked_repo, "wt-9", issue_type="task")
    monkeypatch.chdir(tracked_repo)

    assert cli.main(["worktree", "create", "wt-9"]) == 0

    meta = lane_meta.read(tracked_repo, "harness/wt-9")
    assert meta is not None and meta.record == "wt-9" and meta.purpose == "deliver"


def test_the_lane_metadata_survives_a_removed_folder(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repo)
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "maker")
    argv = ["worktree", "create", "trial", "--record", "app-7", "--purpose", "experiment"]

    assert cli.main([*argv, "--expires", "2d"]) == 0
    _git(
        git_repo, "worktree", "remove", "--force", str(git_repo.parent / "repo.worktrees" / "trial")
    )

    meta = lane_meta.read(git_repo, "harness/trial")
    assert meta is not None
    assert (meta.record, meta.session, meta.purpose) == ("app-7", "maker", "experiment")
    created = datetime.fromisoformat(meta.created)
    assert datetime.fromisoformat(meta.expires) - created == lane_meta.MAX_EXPIRY * 2 / 3


def test_the_cli_owner_file_still_names_the_session(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repo)
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "owner-1")

    assert cli.main(["worktree", "create", "own", "--record", "app-1"]) == 0

    assert lane_owner.owner(worktree.session_file("own", git_repo)) == "owner-1"
    assert tracker.read_record(git_repo, "own") is None
