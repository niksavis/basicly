from __future__ import annotations

import os
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from basicly import cli, lane_meta, lane_owner, owned_store, tracker, worktree
from tests import flipped_tracker

REAL_HOOK_INSTALL = worktree.install_worktree_hooks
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


@pytest.fixture
def repo(tracked_repo: Path) -> Path:
    for record in ("app-1", "app-2", "app-7"):
        flipped_tracker.seed(tracked_repo, record, issue_type="task")
    _git(tracked_repo, "add", "-A")
    _git(tracked_repo, "commit", "-m", "tracker")
    return tracked_repo


@pytest.fixture(autouse=True)
def _stub_provisioning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worktree, "provision_deps", lambda *_a, **_kw: ["deps: stubbed"])
    monkeypatch.setattr(worktree, "install_worktree_hooks", lambda _wt: "hooks: stubbed")


def test_cli_worktree_create_list_cleanup(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(repo)
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "creator")

    assert cli.main(["worktree", "create", "cli-a", "--record", "app-1"]) == 0
    assert (repo.parent / "repo.worktrees" / "cli-a").is_dir()
    assert lane_owner.owner(worktree.session_file("cli-a", repo)) == "creator"
    assert cli.main(["worktree", "list"]) == 0

    assert cli.main(["worktree", "cleanup", "cli-a"]) == 0
    assert worktree.load_session("cli-a", repo) is None


def test_a_refused_hook_install_prints_its_command_on_a_line_of_its_own(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    hooks = repo / ".git/hooks"
    hooks.mkdir(exist_ok=True)
    (hooks / "pre-commit").write_text("#!/bin/sh\n", encoding="utf-8")
    saved = hooks / "pre-commit.basicly-original"
    saved.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    monkeypatch.setattr(worktree, "install_worktree_hooks", REAL_HOOK_INSTALL)
    monkeypatch.chdir(repo)

    assert cli.main(["worktree", "create", "held", "--record", "app-1"]) != 0

    lines = capsys.readouterr().err.splitlines()
    command = next(line for line in lines if line.startswith("mv "))
    moved = saved.with_name(f"{saved.name}.1")
    assert [Path(word) for word in shlex.split(command)[1:]] == [saved, moved]


def test_cli_worktree_enforces_concurrency_cap(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / "basicly.toml").write_text("[worktree]\nconcurrency = 1\n", encoding="utf-8")
    monkeypatch.chdir(repo)

    assert cli.main(["worktree", "create", "first", "--record", "app-1"]) == 0
    assert cli.main(["worktree", "create", "second", "--record", "app-2"]) == 2
    assert worktree.load_session("second", repo) is None


def test_cli_worktree_uses_configured_base_branch(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(repo, "branch", "develop")
    (repo / "basicly.toml").write_text('[worktree]\nbase_branch = "develop"\n', encoding="utf-8")
    monkeypatch.chdir(repo)

    assert cli.main(["worktree", "create", "on-develop", "--record", "app-1"]) == 0
    session = worktree.load_session("on-develop", repo)
    assert session is not None
    assert session.base == "develop"


def test_cli_create_binds_nothing_for_a_name_that_is_not_a_record(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    before = flipped_tracker.ledger_events(repo)

    assert cli.main(["worktree", "create", "not-a-record", "--record", "app-1"]) == 0

    assert worktree.load_session("not-a-record", repo) is not None
    assert tracker.read_record(repo, "not-a-record") is None
    assert flipped_tracker.ledger_events(repo) == before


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
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "maker")
    argv = ["worktree", "create", "trial", "--record", "app-7", "--purpose", "experiment"]

    assert cli.main([*argv, "--expires", "2d"]) == 0
    lane = str(repo.parent / "repo.worktrees" / "trial")
    _git(repo, "worktree", "unlock", lane)
    _git(repo, "worktree", "remove", "--force", lane)

    meta = lane_meta.read(repo, "harness/trial")
    assert meta is not None
    assert (meta.record, meta.session, meta.purpose) == ("app-7", "maker", "experiment")
    created = datetime.fromisoformat(meta.created)
    assert datetime.fromisoformat(meta.expires) - created == lane_meta.MAX_EXPIRY * 2 / 3


def test_the_cli_owner_file_still_names_the_session(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(repo)
    monkeypatch.setenv("BASICLY_TRACKER_SESSION", "owner-1")

    assert cli.main(["worktree", "create", "own", "--record", "app-1"]) == 0

    assert lane_owner.owner(worktree.session_file("own", repo)) == "owner-1"
    assert tracker.read_record(repo, "own") is None


def _no_lane(repo: Path, name: str) -> bool:
    branch = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/harness/{name}"],
        cwd=repo,
        check=False,
        env=CLEAN,
    )
    return (
        branch.returncode != 0
        and worktree.load_session(name, repo) is None
        and not (repo.parent / "repo.worktrees" / name).exists()
    )


def test_a_record_name_with_another_record_flag_is_refused_naming_both(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(repo)

    assert cli.main(["worktree", "create", "app-2", "--record", "app-1"]) == 2

    err = capsys.readouterr().err
    assert "app-2" in err and "--record app-1" in err
    assert _no_lane(repo, "app-2")
    assert not (tracker.read_record(repo, "app-2") or {}).get("external_ref")


def test_a_record_the_tracker_cannot_read_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(repo)

    assert cli.main(["worktree", "create", "typo", "--record", "app-404"]) == 2

    assert "basicly tracker show app-404" in capsys.readouterr().err
    assert _no_lane(repo, "typo")


def test_a_bad_lane_option_exits_2_with_the_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(repo)
    argv = ["worktree", "create", "trial", "--record", "app-1", "--purpose", "experiment"]

    assert cli.main(argv) == 2

    assert "Error: --purpose experiment needs --expires" in capsys.readouterr().err
    assert _no_lane(repo, "trial")


def test_the_loop_path_passes_its_claimed_record_without_the_cli_check(git_repo: Path) -> None:
    meta = lane_meta.for_record("loop-1")

    worktree.create("loop-1", repo_root=git_repo, meta=meta)

    found = lane_meta.read(git_repo, "harness/loop-1")
    assert found is not None and found.record == "loop-1"


def test_a_failed_metadata_write_leaves_no_lane(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_a: object) -> None:
        raise RuntimeError("config is locked")

    monkeypatch.setattr(lane_meta, "write", broken)

    with pytest.raises(RuntimeError, match="config is locked"):
        worktree.create("locked", repo_root=git_repo, meta=lane_meta.make("app-1", "s"))

    assert _no_lane(git_repo, "locked")


def test_a_failed_add_clears_the_keys_it_wrote(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = worktree.git

    def refuse_add(
        args: list[str], *, cwd: Path | str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        if args[:2] == ["worktree", "add"]:
            raise RuntimeError("worktree add failed")
        return real(args, cwd=cwd, check=check)

    monkeypatch.setattr(worktree, "git", refuse_add)

    with pytest.raises(RuntimeError, match="worktree add failed"):
        worktree.create("fresh", repo_root=git_repo, meta=lane_meta.make("app-1", "s"))

    assert lane_meta.read(git_repo, "harness/fresh") is None


def test_a_failed_add_keeps_the_keys_a_branch_already_had(git_repo: Path) -> None:
    _git(git_repo, "branch", "harness/dup")
    old = lane_meta.make("old-1", "first", now=NOW)
    lane_meta.write(git_repo, "harness/dup", old)

    with pytest.raises(RuntimeError, match="already exists"):
        worktree.create("dup", repo_root=git_repo, meta=lane_meta.make("app-1", "second"))

    assert lane_meta.read(git_repo, "harness/dup") == old


def test_a_repo_without_a_tracker_takes_the_record_by_its_shape(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repo)

    assert cli.main(["worktree", "create", "plain", "--record", "app-1"]) == 0

    found = lane_meta.read(git_repo, "harness/plain")
    assert found is not None and found.record == "app-1"


def test_a_vault_backed_tracker_counts_as_a_ledger(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not tracker.has_ledger(git_repo)
    monkeypatch.setattr(owned_store, "vault_context", lambda _root: object())

    assert tracker.has_ledger(git_repo)
