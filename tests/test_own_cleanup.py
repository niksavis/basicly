from __future__ import annotations

import os
from pathlib import Path

import pytest

from basicly import loop_state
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


@pytest.mark.parametrize(
    ("owner", "reason"),
    [("other-session", "not own: another session created it"), (None, "no creation log")],
)
def test_refuses_a_lane_it_does_not_own(main, ledger, tmp_path, owner, reason):
    path, head = make_lane(main, "lane", owner)
    land(main, head)
    lines = cleanup(main, tmp_path / "home")
    assert reason in verdict(lines, "lane")
    assert path.exists() and branch_exists(main, "lane") and ledger.comments == []


@pytest.mark.usefixtures("ledger")
def test_refuses_an_unmerged_lane(main, tmp_path):
    path, _ = make_lane(main, "lane")
    assert "not merged: 1 commit(s)" in verdict(cleanup(main, tmp_path / "home"), "lane")
    assert path.exists() and branch_exists(main, "lane")


@pytest.mark.usefixtures("ledger")
def test_refuses_a_lane_with_uncommitted_work(main, tmp_path):
    path, head = make_lane(main, "lane")
    land(main, head)
    (path / "draft.txt").write_text("draft", encoding="utf-8")
    assert "not clean" in verdict(cleanup(main, tmp_path / "home"), "lane")
    assert (path / "draft.txt").exists()


@pytest.mark.parametrize("source", ["store", "landing"])
@pytest.mark.usefixtures("ledger")
def test_refuses_a_lane_a_live_session_works_in(main, tmp_path, source):
    path, head = make_lane(main, "lane")
    land(main, head)
    env = dict(ENV)
    if source == "store":
        sessions = tmp_path / "store" / "sessions"
        sessions.mkdir(parents=True)
        text = f'{{"name": "peer", "cwd": "{path.as_posix()}", "pid": {os.getpid()}}}'
        (sessions / "peer.json").write_text(text, encoding="utf-8")
        env["ORCH_STATE_ROOT"] = str(tmp_path / "store")
    else:
        lock = main / ".basicly" / "usage" / "landing.lock"
        lock.parent.mkdir(parents=True)
        lock.write_text('{"lane": "lane", "record": "basicly-x"}', encoding="utf-8")
    assert "a live session works in it" in verdict(
        cleanup(main, tmp_path / "home", env=env), "lane"
    )
    assert path.exists()


def test_refuses_a_lane_an_open_record_names(main, ledger, tmp_path):
    path, head = make_lane(main, "lane")
    land(main, head)
    ref = loop_state.format_worktree_ref("lane", "harness/lane")
    ledger.records.append({"id": "basicly-open", "status": "open", "external_ref": ref})
    assert "an open record names it as its lane: basicly-open" in verdict(
        cleanup(main, tmp_path / "home"), "lane"
    )
    assert path.exists()


@pytest.mark.usefixtures("ledger")
def test_a_failed_compare_refuses(main, tmp_path):
    path, head = make_lane(main, "lane")
    land(main, head)
    git(["remote", "set-url", "origin", str(tmp_path / "missing.git")], cwd=main)
    assert "so it was not compared" in verdict(cleanup(main, tmp_path / "home"), "lane")
    assert path.exists()


def test_dry_run_changes_nothing(main, ledger, tmp_path):
    path, head = make_lane(main, "lane")
    land(main, head)
    scratch = tmp_path / "home" / ".cache/basicly/scratch" / SESSION
    scratch.mkdir(parents=True)
    refs = git(["for-each-ref", "refs/heads", "refs/tags"], cwd=main).stdout
    lines = cleanup(main, tmp_path / "home", dry_run=True)
    assert verdict(lines, "lane").endswith(": delete")
    assert git(["for-each-ref", "refs/heads", "refs/tags"], cwd=main).stdout == refs
    assert path.exists() and scratch.is_dir() and ledger.comments == []


@pytest.mark.usefixtures("ledger")
def test_refuses_a_lane_whose_only_unlanded_work_is_a_merge_resolution(main, tmp_path):
    path, head = make_lane(main, "lane")
    first = commit(main, "main-side.txt")
    git(["push", "-q", "origin", "main"], cwd=main)
    land(main, head)
    git(["merge", "-q", "--no-commit", "--no-ff", first], cwd=path)
    (path / "resolution.txt").write_text("resolved", encoding="utf-8")
    git(["add", "resolution.txt"], cwd=path)
    git(["commit", "-q", "-m", "merge with resolution"], cwd=path)
    cherry = git(["cherry", "origin/main", "harness/lane"], cwd=main).stdout
    assert "+" not in cherry
    assert "not merged: 1 commit(s)" in verdict(cleanup(main, tmp_path / "home"), "lane")
    assert path.exists() and branch_exists(main, "lane")


def test_refuses_a_lane_an_open_record_names_in_its_text(main, ledger, tmp_path):
    path, head = make_lane(main, "lane-in-text")
    land(main, head)
    note = {"text": "work goes on in harness/lane-in-text"}
    ledger.records.append({"id": "basicly-text", "status": "open", "comments": [note]})
    lines = cleanup(main, tmp_path / "home")
    assert "an open record names it as its lane: basicly-text" in verdict(lines, "lane-in-text")
    assert path.exists()


@pytest.mark.usefixtures("ledger")
def test_dry_run_names_the_known_limit_of_the_live_check(main, tmp_path):
    lines = cleanup(main, tmp_path / "home", dry_run=True)
    assert any(line.startswith("known limit: a live session is seen only") for line in lines)
