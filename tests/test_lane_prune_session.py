from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from basicly import lane_prune, worktree
from tests.lane_prune_fixture import Repo, git, make_repo, no_records

HOOK = Path(__file__).resolve().parent.parent / ".basicly/core/hooks/lane-cleanup.py"
ENV: dict[str, str] = {}


def test_a_locked_worktree_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("y1-locked")
    repo.land("y1-locked")
    repo.pull()
    git(repo.main, "worktree", "lock", str(path))

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == [
        "lane cleanup: kept y1-locked: a live session works in it: the worktree is locked"
    ]


def test_a_fresh_empty_lane_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("y2-fresh", commits=0)

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == ["lane cleanup: kept y2-fresh: no commits of its own yet"]
    assert path.exists()


def test_a_landed_lane_with_one_more_unpushed_commit_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("y3-more")
    repo.land("y3-more")
    repo.pull()
    (path / "late.txt").write_text("late\n", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", "late")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == ["lane cleanup: kept y3-more: not merged into origin/main"]


def test_session_start_prints_one_count_for_everything_it_keeps(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    for name in ("y5-one", "y5-two", "y5-three"):
        repo.lane(name, commits=0)

    lines = lane_prune.session_start(repo.main, ENV)

    assert lines == [
        "lane cleanup: kept 3 items; `basicly worktree prune-merged` names each with its reason"
    ]


def test_session_start_still_prints_each_failed_step_and_each_removal() -> None:
    told = [
        "lane cleanup: kept a: cleanup refused: in use",
        "lane cleanup: kept b: tracker not read: no vault",
        "registry cleanup: kept c: could not remove it: in use",
        "registry cleanup: kept every entry: the registry is not readable: denied",
        "lane cleanup: kept f: not clean: git status failed: fatal: index file corrupt",
        "lane cleanup: kept g: a live session may work in it: git could not read its lock: x",
        "lane cleanup: kept h: no local branch harness/h",
        "registry cleanup: kept i: its creation time is not readable",
        "registry cleanup: kept j: not a folder",
        "registry cleanup: kept k: outside the allowed roots",
        "lane cleanup: removed d (merged, clean, no record found)",
    ]

    assert lane_prune.counted([*told, "lane cleanup: kept e: no commits of its own yet"]) == [
        *told,
        "lane cleanup: kept 1 item; `basicly worktree prune-merged` names each with its reason",
    ]


def test_a_run_inside_a_lane_changes_nothing(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("y4-here")
    repo.land("y4-here")
    repo.pull()

    assert lane_prune.prune(path, ENV, records=no_records) == []
    assert path.exists()


def test_a_saved_session_without_its_folder_is_skipped_silently(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    worktree.save_session(
        worktree.Session("y7-gone", "harness/y7-gone", "main", "", str(tmp_path / "gone"), ""),
        repo.main,
    )
    repo.lane("y7-open")

    lines = lane_prune.prune(repo.main, ENV, records=no_records)

    assert lines == ["lane cleanup: kept y7-open: not merged into origin/main"]


def _land_with_subject(repo: Repo, name: str, subject: str) -> Path:
    path = repo.lane(name, commits=0)
    (path / "kit.txt").write_text("kit\n", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", subject)
    git(path, "push", "-q", "origin", f"harness/{name}")
    repo.land(name)
    repo.pull()
    return path


def test_a_lane_whose_commit_names_an_open_record_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _land_with_subject(repo, "kit-0690", "feat(kit): pin the kit (dev-0vqd86)")

    lines = lane_prune.prune(repo.main, ENV, records=lambda _main: ({}, (("dev-0vqd86", "{}"),)))

    assert lines == ["lane cleanup: kept kit-0690: its record dev-0vqd86 is open"]
    assert path.exists()


def test_a_lane_whose_commit_names_only_a_closed_record_is_removed(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _land_with_subject(repo, "kit-0691", "feat(kit): pin the kit (dev-0vqd86)")

    lines = lane_prune.prune(repo.main, ENV, records=lambda _main: ({}, (("dev-other", "{}"),)))

    assert lines == ["lane cleanup: removed kit-0691 (merged, clean, no record found)"]
    assert not path.exists()


def test_a_subject_naming_several_ids_keeps_the_lane_for_any_open_one(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _land_with_subject(repo, "kit-0692", "feat(kit): pin the kit (dev-closed, dev-0vqd86)")

    lines = lane_prune.prune(repo.main, ENV, records=lambda _main: ({}, (("dev-0vqd86", "{}"),)))

    assert lines == ["lane cleanup: kept kit-0692: its record dev-0vqd86 is open"]


def test_the_commit_walk_stops_at_main_and_ignores_its_subjects(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo.other / "main.txt").write_text("main\n", encoding="utf-8")
    git(repo.other, "add", ".")
    git(repo.other, "commit", "-q", "-m", "fix(main): mend main (dev-open)")
    git(repo.other, "push", "-q", "origin", "main")
    repo.pull()
    path = repo.lane("kit-0693", commits=0)
    (path / "kit.txt").write_text("kit\n", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-q", "-m", "feat(kit): pin the kit (dev-closed)")
    (repo.other / "later.txt").write_text("later\n", encoding="utf-8")
    git(repo.other, "add", ".")
    git(repo.other, "commit", "-q", "-m", "chore(main): a later main commit")
    git(repo.other, "push", "-q", "origin", "main")
    git(path, "fetch", "-q", "origin")
    git(path, "merge", "-q", "--no-edit", "origin/main")
    git(path, "push", "-q", "origin", "harness/kit-0693")
    repo.land("kit-0693")
    repo.pull()

    lines = lane_prune.prune(repo.main, ENV, records=lambda _main: ({}, (("dev-open", "{}"),)))

    assert lines == ["lane cleanup: removed kit-0693 (merged, clean, no record found)"]
    assert not path.exists()


def test_a_lane_record_matches_by_binding_or_id_start_only() -> None:
    lane = worktree.Session(
        "3cy6wa0-65739-finish", "harness/3cy6wa0-65739-finish", "main", "", "", ""
    )
    ids = ["acme-3cy6wa0", "acme-3cy6wa0.65739", "acme-finish"]

    assert lane_prune.lane_record(lane, {}, ids) == "acme-3cy6wa0"
    assert lane_prune.lane_record(lane, {lane.branch: "acme-b1"}, ids) == "acme-b1"
    assert lane_prune.lane_record(lane, {}, ["acme-6573", "acme-finish"]) == ""


def test_the_post_merge_hook_removes_a_merged_lane_on_git_pull(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("y5-hook")
    repo.land("y5-hook")
    hook = repo.main / ".git" / "hooks" / "post-merge"
    hook.write_text(f"#!/bin/sh\nexec '{sys.executable}' '{HOOK}'\n", encoding="utf-8")
    hook.chmod(0o755)
    engine = shutil.which("basicly")
    assert engine, "the test needs the basicly engine on PATH"
    env = {**os.environ, "PATH": f"{Path(engine).parent}{os.pathsep}{os.environ['PATH']}"}

    done = subprocess.run(
        ["git", "pull", "--ff-only"],
        cwd=repo.main,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert "lane cleanup: removed y5-hook" in done.stdout + done.stderr
    assert not path.exists()


def test_session_start_pulls_a_clean_main_and_prunes(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("y6-start")
    repo.land("y6-start")

    lines = lane_prune.session_start(repo.main, ENV)

    assert git(repo.main, "rev-parse", "HEAD") == git(repo.main, "rev-parse", "origin/main")
    assert lines == ["lane cleanup: removed y6-start (merged, clean, no record found)"]
    assert not path.exists()
