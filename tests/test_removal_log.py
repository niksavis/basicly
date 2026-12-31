from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

from basicly import cleanup_registry, lane_prune, removal_log
from tests import own_cleanup_fixture as own
from tests.lane_prune_fixture import git, make_repo, no_records

LOG = "basicly-removals.jsonl"


def _common(main: Path) -> Path:
    return Path(git(main, "rev-parse", "--path-format=absolute", "--git-common-dir"))


def _entries(main: Path) -> list[dict[str, str]]:
    text = (_common(main) / LOG).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def _none(_main: Path) -> set[str]:
    return set()


def test_prune_merged_logs_the_removed_lane_with_its_branch_commit_time_and_remover(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    repo.lane("x1-done")
    head = git(repo.main, "rev-parse", "harness/x1-done")
    repo.land("x1-done")
    repo.pull()

    lane_prune.prune(repo.main, {"BASICLY_TRACKER_SESSION": "s-1"}, records=no_records)

    [entry] = _entries(repo.main)
    assert entry["kind"] == "worktree"
    assert entry["path"] == "proj.worktrees/x1-done"
    assert entry["branch"] == "harness/x1-done"
    assert entry["commit"] == head
    assert entry["remover"] == "basicly worktree prune-merged session s-1"
    assert datetime.fromisoformat(entry["at"]).utcoffset() is not None


def test_a_kept_lane_writes_no_log_line(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    repo.lane("x2-open")

    lane_prune.prune(repo.main, {}, records=no_records)

    assert not (_common(repo.main) / LOG).exists()


def test_prune_merged_output_names_the_log_after_a_removal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    repo.lane("x3-done")
    repo.land("x3-done")
    repo.pull()
    real = lane_prune.prune
    monkeypatch.setattr(lane_prune, "prune", lambda main, env: real(main, env, records=no_records))

    lane_prune.cmd_prune(argparse.Namespace(), repo.main, {})

    shown = capsys.readouterr().out
    assert f"lane cleanup: removals logged to {_common(repo.main) / LOG}" in shown


def test_a_registry_removal_after_a_record_close_is_logged_with_its_remover(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    owner = cleanup_registry.Owner("scratch", record="r-1")
    cleanup_registry.make(repo.main, cleanup_registry.SCRATCH, "n1", owner)

    cleanup_registry.prune(
        _common(repo.main),
        {"r-1"},
        lambda _name: "",
        cause=removal_log.Cause("basicly tracker write close"),
    )

    [entry] = _entries(repo.main)
    assert entry["kind"] == "scratch"
    assert entry["path"] == "basicly-scratch/n1"
    assert entry["remover"] == "basicly tracker write close"
    assert entry["branch"] == ""
    assert entry["commit"] == ""


@pytest.mark.parametrize("owner", [b"", b"two words\n", b"\xff\xfe\n"])
def test_a_leftover_with_no_readable_maker_is_removed_and_logged_without_one(
    tmp_path: Path, owner: bytes
) -> None:
    repo = make_repo(tmp_path)
    made = cleanup_registry.Owner("preserved", lane="gone")
    folder = cleanup_registry.make(repo.main, cleanup_registry.PRESERVED, "n2", made)
    (folder / "manifest.owner").write_bytes(owner)

    lane_prune.prune(
        repo.main, {removal_log.TRIGGER_ENV: "some other text"}, records=no_records, closed=_none
    )

    [entry] = _entries(repo.main)
    assert not folder.exists()
    assert entry["made_by"] == ""
    assert entry["trigger"] == ""


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs a privilege on Windows")
def test_a_linked_owner_file_names_no_maker(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    made = cleanup_registry.Owner("preserved", lane="gone")
    folder = cleanup_registry.make(repo.main, cleanup_registry.PRESERVED, "n3", made)
    outside = tmp_path / "outside"
    outside.write_text("outside-word\n", encoding="utf-8")
    (folder / "manifest.owner").symlink_to(outside)

    lane_prune.prune(repo.main, {}, records=no_records, closed=_none)

    [entry] = _entries(repo.main)
    assert not folder.exists()
    assert outside.exists()
    assert entry["made_by"] == ""


def test_basicly_cleanup_logs_each_lane_it_deletes_and_names_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own.install_ledger(monkeypatch)
    main = own.make_repo(tmp_path)
    _path, head = own.make_lane(main, "lane")
    own.land(main, head)

    lines = own.cleanup(main, tmp_path / "home")

    [entry] = _entries(main)
    assert entry["kind"] == "worktree"
    assert entry["path"] == "repo.worktrees/lane"
    assert entry["branch"] == "harness/lane"
    assert entry["branch_deleted"] is True
    assert entry["commit"] == head
    assert entry["remover"] == f"basicly cleanup session {own.SESSION}"
    assert f"basicly cleanup: removals logged to {_common(main) / LOG}" in lines


def test_worktree_cleanup_by_name_logs_the_removal(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    repo.lane("x4-done")
    head = git(repo.main, "rev-parse", "harness/x4-done")
    repo.land("x4-done")
    repo.pull()

    lane_prune.cleanup_named(
        "x4-done", force=False, repo_root=repo.main, environ={"BASICLY_TRACKER_SESSION": "s-2"}
    )

    [entry] = _entries(repo.main)
    assert entry["path"] == "proj.worktrees/x4-done"
    assert entry["branch"] == "harness/x4-done"
    assert entry["branch_deleted"] is True
    assert entry["commit"] == head
    assert entry["remover"] == "basicly worktree cleanup session s-2"


def test_worktree_cleanup_logs_the_held_branch_that_it_deletes(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    lane = repo.lane("x4-held")
    git(lane, "switch", "-q", "-c", "harness/second")
    head = git(repo.main, "rev-parse", "harness/second")
    repo.land("x4-held")
    repo.pull()

    lane_prune.cleanup_named("x4-held", force=False, repo_root=repo.main, environ={})

    held = _entries(repo.main)[-1]
    assert held["kind"] == "branch"
    assert held["branch"] == "harness/second"
    assert held["branch_deleted"] is True
    assert held["commit"] == head
