from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from basicly import lane_meta, lane_prune, lane_sweep, live_process, own_cleanup, worktree
from tests.lane_prune_fixture import Repo, git, make_repo, no_records

OWN = "basicly lane: app-1"
procfs = pytest.mark.skipif(not Path("/proc/self/stat").is_file(), reason="needs /proc")


def _landed(repo: Repo, name: str, reason: str | None = None) -> Path:
    path = repo.lane(name)
    repo.land(name)
    repo.pull()
    if reason is not None:
        why = ["--reason", reason] if reason else []
        git(repo.main, "worktree", "lock", *why, str(path))
    return path


def _clean_up(repo: Repo, name: str, *, force: bool = False) -> None:
    lane_prune.cleanup_named(name, force=force, repo_root=repo.main, environ={})


@contextmanager
def _worker(folder: Path) -> Iterator[int]:
    code = "import sys; print(flush=True); sys.stdin.read()"
    with subprocess.Popen(
        [sys.executable, "-c", code], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as made:
        assert made.stdout is not None
        made.stdout.readline()
        yield made.pid


def _ended() -> int:
    with subprocess.Popen([sys.executable, "-c", ""]) as made:
        made.wait()
    return made.pid


def test_a_merged_lane_with_the_lock_of_basicly_and_no_metadata_goes_without_force(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u1-lost", OWN)

    _clean_up(repo, "u1-lost")

    assert not path.exists()
    assert repo.branches() == ""


@procfs
@pytest.mark.parametrize("form", ["claude session x (pid {})", "claude agent a-1 (pid {} start 7)"])
def test_the_lock_of_an_ended_session_does_not_hold_a_merged_lane(
    tmp_path: Path, form: str
) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u2-ended", form.format(_ended()))

    _clean_up(repo, "u2-ended")

    assert not path.exists()
    assert repo.branches() == ""


def test_the_lock_of_a_live_session_holds_a_merged_lane(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    reason = f"claude session x (pid {os.getpid()} start 7)"
    path = _landed(repo, "u3-live", reason)

    with pytest.raises(SystemExit) as refused:
        _clean_up(repo, "u3-live", force=True)

    assert f"locked by a live session: {reason}" in str(refused.value)
    assert path.exists()


@pytest.mark.parametrize(("reason", "said"), [("keep it", "keep it"), ("", "no reason given")])
def test_any_other_lock_is_refused_with_its_reason_and_the_unlock_command(
    tmp_path: Path, reason: str, said: str
) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u4-foreign", reason)

    with pytest.raises(SystemExit) as refused:
        _clean_up(repo, "u4-foreign", force=True)

    assert f"locked by its owner ({said})" in str(refused.value)
    assert f"run: git worktree unlock {path}" in str(refused.value)
    assert path.exists()


def test_a_lane_that_did_not_land_keeps_its_branch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("u5-open")
    git(repo.main, "worktree", "lock", "--reason", OWN, str(path))

    _clean_up(repo, "u5-open")

    assert "harness/u5-open" in repo.branches()


@procfs
def test_every_clean_up_keeps_a_lane_in_which_a_process_works(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u6-used")
    inner = path / "inner"
    inner.mkdir()
    lane_meta.write(repo.main, "harness/u6-used", lane_meta.make("app-1", "me"))
    session = next(one for one in worktree.list_sessions(repo.main) if one.name == "u6-used")

    with _worker(inner) as pid:
        with pytest.raises(SystemExit) as refused:
            _clean_up(repo, "u6-used", force=True)
        pruned = lane_prune.prune(repo.main, {}, records=no_records)
        swept = lane_sweep.sweep(
            repo.main,
            {},
            lane_sweep.Options(
                approve=("harness/u6-used",),
                records=lambda _main: {"app-1": "closed"},
                merged_heads=None,
            ),
        )
        own = own_cleanup.live(own_cleanup.Context(repo.main, "me", "main"), session)

    said = [str(refused.value), "\n".join(pruned), "\n".join(one.reason for one in swept), own]
    assert [f"(pid {pid})" in text for text in said] == [True] * 4
    assert path.exists()

    _clean_up(repo, "u6-used")

    assert not path.exists()


@procfs
def test_the_caller_that_stands_in_the_lane_can_clean_it_up(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u7-caller")
    code = "import subprocess, sys; sys.exit(subprocess.run(sys.argv[1:], check=False).returncode)"
    start = "from basicly.entry import main; raise SystemExit(main())"
    command = [sys.executable, "-c", start, "worktree", "cleanup", "u7-caller"]

    done = subprocess.run(
        [sys.executable, "-c", code, *command],
        cwd=path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == 0, done.stdout + done.stderr
    assert not path.exists()


@procfs
def test_a_reused_process_id_is_not_the_process_that_began_earlier() -> None:
    assert live_process.alive(os.getpid())
    assert not live_process.alive(os.getpid(), 1)
