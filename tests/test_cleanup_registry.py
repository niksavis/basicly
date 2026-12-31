from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from basicly import cleanup_registry, lane_owner, lane_prune, removal_log, tracker_write
from basicly.checkout import git_common_dir
from tests.flipped_tracker import seed_records
from tests.lane_prune_fixture import Repo, git, make_repo, no_records

HOOK = Path(__file__).resolve().parent.parent / ".basicly/core/hooks/lane-cleanup.py"
ENV: dict[str, str] = {}
PREFIX = cleanup_registry.PREFIX


def done(_main: Path) -> set[str]:
    return {"acme-done"}


def nothing_closed(_main: Path) -> set[str]:
    return set()


def scratch(repo: Repo, record: str) -> Path:
    owner = cleanup_registry.Owner("scratch", record=record)
    folder = cleanup_registry.make(repo.main, cleanup_registry.SCRATCH, f"{record}-1", owner)
    (folder / "notes.txt").write_text("temp\n", encoding="utf-8")
    return folder


def preserved(repo: Repo, lane: str) -> Path:
    owner = cleanup_registry.Owner("preserved", lane=lane, keep_days=7)
    return cleanup_registry.make(repo.main, cleanup_registry.PRESERVED, f"{lane}-1", owner)


def test_a_scratch_folder_is_removed_once_its_record_is_closed(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    folder = scratch(repo, "acme-done")

    lines = lane_prune.prune(repo.main, ENV, records=no_records, closed=done)

    assert lines == [f"{PREFIX}: removed basicly-scratch/acme-done-1 (scratch, age 0.0 days)"]
    assert not folder.exists()
    assert cleanup_registry.entries(git_common_dir(repo.main)) == []


@pytest.mark.parametrize("record", ["acme-open", "dev-elsewhere"])
def test_a_scratch_folder_is_kept_unless_the_ledger_shows_its_record_closed(
    tmp_path: Path, record: str
) -> None:
    repo = make_repo(tmp_path)
    folder = scratch(repo, record)

    lines = lane_prune.prune(repo.main, ENV, records=no_records, closed=nothing_closed)

    reason = f"its record {record} is not closed in this ledger"
    assert lines == [f"{PREFIX}: kept basicly-scratch/{record}-1: {reason}"]
    assert folder.exists()


def test_a_scratch_folder_that_cannot_be_removed_is_kept_with_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    folder = scratch(repo, "acme-done")

    def refuse(_path: Path) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(cleanup_registry.shutil, "rmtree", refuse)

    lines = lane_prune.prune(repo.main, ENV, records=no_records, closed=done)

    assert lines == [f"{PREFIX}: kept basicly-scratch/acme-done-1: could not remove it: in use"]
    assert folder.exists()
    assert len(cleanup_registry.entries(git_common_dir(repo.main))) == 1


def test_the_scratch_command_refuses_a_record_the_ledger_does_not_hold(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    args = argparse.Namespace(record="acme-none")

    assert cleanup_registry.cmd_scratch(args, repo.main, lambda _record: False) == 2
    assert not (git_common_dir(repo.main) / cleanup_registry.SCRATCH).exists()


def test_a_preserved_archive_is_kept_for_seven_days_then_removed(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    folder = preserved(repo, "gone-lane")
    now = datetime.now(UTC)

    young = cleanup_registry.prune(
        git_common_dir(repo.main), set(), lambda _name: "", now + timedelta(days=6)
    )
    assert young == [
        f"{PREFIX}: kept basicly-preserved/gone-lane-1: younger than 7 days (age 6.0 days)"
    ]
    assert folder.exists()

    old = cleanup_registry.prune(
        git_common_dir(repo.main), set(), lambda _name: "", now + timedelta(days=8)
    )
    assert old == [f"{PREFIX}: removed basicly-preserved/gone-lane-1 (preserved, age 8.0 days)"]
    assert not folder.exists()


def test_an_entry_outside_the_allowed_roots_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    common = git_common_dir(repo.main)
    outside = repo.root / "outside"
    outside.mkdir()
    entry = {
        "path": "../../outside",
        "kind": "scratch",
        "record": "",
        "lane": "",
        "keep_days": 0,
        "created": "2020-01-01T00:00:00+00:00",
    }
    (common / cleanup_registry.FILE).write_text(json.dumps(entry) + "\n", encoding="utf-8")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == [f"{PREFIX}: kept ../../outside: outside the allowed roots"]
    assert outside.exists()


def test_a_registered_path_that_became_a_symlink_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    folder = scratch(repo, "acme-done")
    target = repo.root / "target"
    target.mkdir()
    (target / "keep.txt").write_text("keep\n", encoding="utf-8")
    shutil.rmtree(folder)
    try:
        folder.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("this system cannot make a symlink")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == [f"{PREFIX}: kept basicly-scratch/acme-done-1: a symlink is never removed"]
    assert (target / "keep.txt").exists()


def test_an_archive_of_a_dirty_lane_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("z1-dirty")
    repo.land("z1-dirty")
    repo.pull()
    (path / "notes.txt").write_text("keep me\n", encoding="utf-8")
    folder = preserved(repo, "z1-dirty")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    reason = "not clean: git status --porcelain lists 1 path(s)"
    assert lines == [
        f"lane cleanup: kept z1-dirty: {reason}",
        f"{PREFIX}: kept basicly-preserved/z1-dirty-1: {reason}",
    ]
    assert folder.exists()


def test_an_archive_of_an_unmerged_lane_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    repo.lane("z2-open")
    folder = preserved(repo, "z2-open")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    reason = "not merged into origin/main"
    assert lines == [
        f"lane cleanup: kept z2-open: {reason}",
        f"{PREFIX}: kept basicly-preserved/z2-open-1: {reason}",
    ]
    assert folder.exists()


def test_an_archive_of_a_removed_but_unmerged_lane_branch_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("z3-branch")
    git(repo.main, "worktree", "remove", str(path))
    folder = preserved(repo, "z3-branch")

    lines = cleanup_registry.prune(
        git_common_dir(repo.main),
        set(),
        lambda name: lane_prune.lane_reason(
            repo.main, name, "refs/remotes/origin/main", set(), _context(repo)
        ),
        datetime.now(UTC) + timedelta(days=30),
    )

    assert lines == [
        f"{PREFIX}: kept basicly-preserved/z3-branch-1: its lane is not merged into origin/main"
    ]
    assert folder.exists()


def _context(repo: Repo) -> lane_prune.own_cleanup.Context:
    return lane_prune.own_cleanup.Context(repo.main, "", "", live={})


def test_an_archive_of_a_live_lane_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("z4-live")
    repo.land("z4-live")
    repo.pull()
    git(repo.main, "worktree", "lock", str(path))
    folder = preserved(repo, "z4-live")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    reason = "a live session works in it: the worktree is locked"
    assert lines == [
        f"lane cleanup: kept z4-live: {reason}",
        f"{PREFIX}: kept basicly-preserved/z4-live-1: {reason}",
    ]
    assert folder.exists()


def _pull_with_the_hook(repo: Repo, session: str) -> str:
    hook = repo.main / ".git" / "hooks" / "post-merge"
    hook.write_text(
        f"#!/bin/sh\nexec '{Path(sys.executable).as_posix()}' '{HOOK.as_posix()}'\n",
        encoding="utf-8",
        newline="\n",
    )
    hook.chmod(0o755)
    engine = shutil.which("basicly")
    assert engine, "the test needs the basicly engine on PATH"
    env = {**os.environ, "PATH": f"{Path(engine).parent}{os.pathsep}{os.environ['PATH']}"}
    env["BASICLY_TRACKER_SESSION"] = session

    done = subprocess.run(
        ["git", "pull", "--ff-only"],
        cwd=repo.main,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    output = done.stdout + done.stderr
    assert done.returncode == 0, output
    return output


def _aged(repo: Repo, name: str, days: float) -> Path:
    folder = preserved(repo, name)
    common = git_common_dir(repo.main)
    [entry] = [e for e in cleanup_registry.entries(common) if e.path.endswith(f"/{name}-1")]
    created = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    line = json.dumps({**asdict(entry), "created": created})
    with (common / cleanup_registry.FILE).open("a", encoding="utf-8") as registry:
        registry.write(f"{line}\n")
    return folder


def test_a_pull_names_each_removed_leftover_last_and_logs_the_hook_and_its_maker(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    repo.lane("z7-hook")
    known = _aged(repo, "y1-known", 8.5)
    lane_owner.record(known / "manifest.json", {"BASICLY_TRACKER_SESSION": "maker"})
    _aged(repo, "y2-unknown", 9.5)
    fresh = _aged(repo, "y3-fresh", 1.5)
    seed_records(repo.main, [{"id": "acme-done", "status": "closed", "title": "done"}])
    repo.land("z7-hook")

    output = _pull_with_the_hook(repo, "puller")

    shown = [line for line in output.splitlines() if "cleanup: " in line]
    assert shown[-4:-1] == [
        "lane cleanup: removed z7-hook (merged, clean, no record found)",
        f"{PREFIX}: removed basicly-preserved/y1-known-1 (preserved, age 8.5 days)",
        f"{PREFIX}: removed basicly-preserved/y2-unknown-1 (preserved, age 9.5 days)",
    ]
    assert shown[-1].startswith("lane cleanup: removals logged to ")
    assert not known.exists()
    assert fresh.exists()
    log = removal_log.location(git_common_dir(repo.main)).read_text(encoding="utf-8")
    logged = [json.loads(line) for line in log.splitlines()]
    assert [(e["path"].split("/")[-1], e["trigger"], e["made_by"]) for e in logged] == [
        ("z7-hook", "post-merge hook", ""),
        ("y1-known-1", "post-merge hook", "maker"),
        ("y2-unknown-1", "post-merge hook", ""),
    ]


def test_git_pull_runs_the_cleanup_with_no_agent_delete_call(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    lane = repo.lane("z5-hook")
    folder = scratch(repo, "acme-done")
    seed_records(repo.main, [{"id": "acme-done", "status": "closed", "title": "done"}])
    repo.land("z5-hook")

    output = _pull_with_the_hook(repo, "puller")

    assert "lane cleanup: removed z5-hook" in output
    assert f"{PREFIX}: removed basicly-scratch/acme-done-1" in output
    assert not lane.exists()
    assert not folder.exists()


def _closed(monkeypatch: pytest.MonkeyPatch, cwd: Path) -> None:
    receipt = SimpleNamespace(landed=["acme-done closed"], replayed=0)
    monkeypatch.setattr(tracker_write.tracker, "write", lambda _root, _argv: receipt)
    monkeypatch.setattr(tracker_write.own_cleanup, "closed_records", done)
    monkeypatch.chdir(cwd)
    assert tracker_write._record(["close", "acme-done", "--reason", "done"]) == 0


def test_a_close_in_the_main_checkout_runs_the_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    folder = scratch(repo, "acme-done")

    _closed(monkeypatch, repo.main)

    assert f"{PREFIX}: removed basicly-scratch/acme-done-1" in capsys.readouterr().out
    assert not folder.exists()


def test_a_close_inside_a_lane_removes_the_scratch_and_leaves_lane_archives_to_the_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    lane = repo.lane("z6-here")
    folder = scratch(repo, "acme-done")
    archive = preserved(repo, "z6-here")

    _closed(monkeypatch, lane)

    out = capsys.readouterr().out
    assert f"{PREFIX}: removed basicly-scratch/acme-done-1" in out
    assert f"{PREFIX}: kept basicly-preserved/z6-here-1: {tracker_write.LANE_WAITS}" in out
    assert not folder.exists()
    assert archive.exists()
