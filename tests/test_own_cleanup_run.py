from __future__ import annotations

import argparse
import os
from pathlib import Path

import pytest

from basicly import lane_hooks, lefthook_binary, own_cleanup_run, tracker, worktree
from basicly.checkout import git
from tests.own_cleanup_fixture import (
    ENV,
    SESSION,
    Ledger,
    branch_exists,
    cleanup,
    commit,
    install_ledger,
    land,
    land_a_copy,
    make_lane,
    make_repo,
    verdict,
)


@pytest.fixture
def ledger(monkeypatch: pytest.MonkeyPatch) -> Ledger:
    return install_ledger(monkeypatch)


@pytest.fixture
def main(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def test_keeps_a_lane_that_landed_as_a_copy_and_gives_the_reason(main, tmp_path):
    path, head = make_lane(main, "lane")
    land_a_copy(main, head)
    assert "a squash or a rebase landed its files" in verdict(
        cleanup(main, tmp_path / "home"), "lane"
    )
    assert path.exists() and branch_exists(main, "lane")


def test_deletes_a_merged_lane_and_lists_its_last_commit(main, ledger, tmp_path):
    path, head = make_lane(main, "lane")
    land(main, head)
    assert git(["rev-parse", "origin/main"], cwd=main).stdout.strip() != head
    lines = cleanup(main, tmp_path / "home")
    assert verdict(lines, "lane").endswith(": delete")
    assert not path.exists() and not branch_exists(main, "lane")
    assert worktree.load_session("lane", main) is None
    assert f"branch harness/lane at {head}" in ledger.comments[0]


@pytest.mark.usefixtures("ledger")
def test_a_cleanup_prints_that_another_version_left_the_hooks(main, tmp_path, monkeypatch, capsys):
    _path, head = make_lane(main, "lane")
    land(main, head)
    (main / "lefthook.yml").write_text("extends: []\n", encoding="utf-8")
    said = f"{lane_hooks.LEFT}; installed by 99.0.0"
    monkeypatch.setattr(lane_hooks, "left_alone", lambda *_: said)

    cleanup(main, tmp_path / "home")

    assert said in capsys.readouterr().out


def test_discard_bundles_and_names_it_before_deleting(main, ledger, tmp_path, monkeypatch):
    path, head = make_lane(main, "lane")
    home = tmp_path / "home"
    bundle = home / ".local/share/basicly/bundles/repo" / f"harness-lane-{head[:12]}.bundle"
    seen: list[bool] = []

    def record(_root, _id, body):
        seen.append(bundle.is_file() and branch_exists(main, "lane"))
        ledger.comments.append(body)

    monkeypatch.setattr(tracker, "add_comment", record)
    cleanup(main, home, discard=("lane",))
    assert seen == [True]
    assert (
        f"bundle ~/.local/share/basicly/bundles/repo/harness-lane-{head[:12]}.bundle"
        in ledger.comments[0]
    )
    assert not path.exists() and not branch_exists(main, "lane")
    assert git(["bundle", "verify", str(bundle)], cwd=main, check=False).returncode == 0


def test_a_failed_record_write_deletes_nothing(main, tmp_path, monkeypatch):
    path, head = make_lane(main, "lane")
    land(main, head)
    monkeypatch.setattr(tracker, "all_records", lambda _root: [])

    def refuse(_root, _id, _body):
        raise RuntimeError("ledger refused")

    monkeypatch.setattr(tracker, "add_comment", refuse)
    with pytest.raises(RuntimeError, match="ledger refused"):
        cleanup(main, tmp_path / "home")
    assert path.exists() and branch_exists(main, "lane")


@pytest.mark.usefixtures("ledger")
def test_deletes_only_its_own_scratch_folders(main, tmp_path, monkeypatch):
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    root = tmp_path / "home" / ".cache/basicly/scratch"
    (root / SESSION).mkdir(parents=True)
    (root / "other-session").mkdir()
    claude = tmp_path / "temp" / "claude-1000" / "project"
    (claude / "claude-own" / "scratchpad").mkdir(parents=True)
    (claude / "claude-own" / "tasks").mkdir()
    env = {**ENV, "CLAUDE_CODE_SESSION_ID": "claude-own"}
    kept = cleanup(main, tmp_path / "home", env=env)
    assert (
        f"scratch scratch/{SESSION}: kept: this session is live; pass --end when the session ends"
        in kept
    )
    assert (root / SESSION).is_dir()
    lines = cleanup(main, tmp_path / "home", end=True, env=env)
    assert f"deleted scratch scratch/{SESSION}" in lines
    assert "deleted scratch claude-own/scratchpad" in lines
    assert not (root / SESSION).exists() and (root / "other-session").is_dir()
    assert not (claude / "claude-own" / "scratchpad").exists()
    assert (claude / "claude-own" / "tasks").is_dir()


@pytest.mark.usefixtures("ledger")
def test_refuses_a_delete_without_a_record_or_a_session(main, tmp_path):
    options = own_cleanup_run.Options(False, None, [], tmp_path)
    with pytest.raises(SystemExit, match="--record RECORD"):
        own_cleanup_run.run(main, ENV, options, print)
    with pytest.raises(SystemExit, match="needs the session id"):
        own_cleanup_run.run(main, {}, options, print)


def test_the_command_has_no_flag_that_skips_the_bundle_or_forces():
    groups = argparse.ArgumentParser().add_subparsers()
    own_cleanup_run.add_parser(groups)
    actions = groups.choices["cleanup"]._actions
    flags = {flag for action in actions for flag in action.option_strings}
    assert flags == {"-h", "--help", "--dry-run", "--record", "--discard", "--end", "--backups"}


@pytest.mark.usefixtures("ledger")
def test_deletes_a_landed_branch_when_main_has_a_newer_version_of_its_file(main, tmp_path):
    path, head = make_lane(main, "lane")
    land(main, head)
    (main / "lane.txt").write_text("newer", encoding="utf-8")
    git(["commit", "-q", "-a", "-m", "newer"], cwd=main)
    git(["push", "-q", "origin", "main"], cwd=main)
    assert "deleted worktree lane" in cleanup(main, tmp_path / "home")
    assert not path.exists() and not branch_exists(main, "lane")


def test_keeps_a_branch_that_moved_after_the_proof(main, ledger, tmp_path, monkeypatch):
    path, head = make_lane(main, "lane")
    land(main, head)

    def record(_root, _id, body):
        if not ledger.comments:
            commit(path, "later.txt")
        ledger.comments.append(body)

    monkeypatch.setattr(tracker, "add_comment", record)
    lines = cleanup(main, tmp_path / "home")
    assert "kept worktree lane: its branch moved after the check" in lines
    assert "kept worktree lane" in ledger.comments[1]
    assert path.exists() and branch_exists(main, "lane")


@pytest.mark.usefixtures("ledger")
def test_keeps_a_branch_that_moves_while_its_worktree_is_removed(main, tmp_path, monkeypatch):
    path, head = make_lane(main, "lane")
    land(main, head)
    monkeypatch.setattr(
        lefthook_binary, "refuse_cleanup", lambda _main, _name: commit(path, "later.txt")
    )
    lines = cleanup(main, tmp_path / "home")
    assert any(f"kept branch harness/lane: git did not delete it at {head}" in x for x in lines)
    assert branch_exists(main, "lane")


@pytest.mark.usefixtures("ledger")
@pytest.mark.parametrize("gone", [False, True])
def test_keeps_each_branch_while_an_operation_is_stopped_in_another_worktree(main, tmp_path, gone):
    _path, head = make_lane(main, "lane")
    land(main, head)
    other = tmp_path / "other"
    git(["worktree", "add", "-q", "--detach", str(other), "main"], cwd=main)
    git(["bisect", "start"], cwd=other)
    if gone:
        other.rename(tmp_path / "moved")

    lines = cleanup(main, tmp_path / "home")

    told = [line for line in lines if line.startswith("kept branch harness/lane: ")]
    assert "look in other: BISECT_LOG" in " ".join(told)
    assert branch_exists(main, "lane")
