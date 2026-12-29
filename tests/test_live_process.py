from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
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


def _sweep(repo: Repo, *approved: str) -> list[lane_sweep.Verdict]:
    options = lane_sweep.Options(
        approve=approved,
        records=lambda _main: {"app-1": "closed"},
        merged_heads=None,
    )
    return lane_sweep.sweep(repo.main, {}, options)


@contextmanager
def _worker(folder: Path) -> Iterator[int]:
    code = "import sys; print(flush=True); sys.stdin.read()"
    with subprocess.Popen(
        [sys.executable, "-c", code],
        cwd=folder,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=True,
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

    assert f"locked by a session ({reason})" in str(refused.value)
    assert f"run: git worktree unlock {path}" in str(refused.value)
    assert path.exists()


@procfs
@pytest.mark.parametrize("first", ["bwrap\n", "init.sh\n", "systemd-x\n", None])
def test_a_process_list_of_a_sandbox_proves_no_ended_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, first: str | None
) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u8-inside", f"claude session x (pid {_ended()})")
    listed = tmp_path / "proc"
    (listed / "1").mkdir(parents=True)
    (listed / "self").symlink_to("/proc/self")
    (listed / str(os.getpid())).symlink_to(f"/proc/{os.getpid()}")
    if first is not None:
        (listed / "1" / "comm").write_text(first, encoding="utf-8")
    monkeypatch.setattr(live_process, "PROC", listed)

    with pytest.raises(SystemExit, match="locked by a session"):
        _clean_up(repo, "u8-inside", force=True)

    assert path.exists()


@procfs
@pytest.mark.parametrize("moved", [False, True])
def test_a_commit_on_no_branch_stays_behind_the_lock_of_an_ended_session(
    tmp_path: Path, moved: bool
) -> None:
    repo = make_repo(tmp_path)
    path = tmp_path / "proj.worktrees" / "u9-detached"
    git(repo.main, "worktree", "add", "--detach", str(path))
    (path / "only-here.txt").write_text("work", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "-m", "feat: only here")
    commit = git(path, "rev-parse", "HEAD").strip()
    git(repo.main, "worktree", "lock", "--reason", f"claude session x (pid {_ended()})", str(path))
    if moved:
        path.rename(tmp_path / "elsewhere")

    with suppress(SystemExit):
        _clean_up(repo, "u9-detached")
    lane_prune.prune(repo.main, {}, records=no_records)

    listed = git(repo.main, "worktree", "list", "--porcelain")
    assert f"HEAD {commit}" in listed
    assert path.exists() is not moved


@procfs
@pytest.mark.parametrize("lock", ["ended", "lost", "own"])
@pytest.mark.parametrize("command", ["cleanup", "prune"])
def test_a_moved_lane_with_a_record_keeps_its_commit_on_no_branch(
    tmp_path: Path, lock: str, command: str
) -> None:
    repo = make_repo(tmp_path)
    reason = f"claude session x (pid {_ended()})" if lock == "ended" else OWN
    path = _landed(repo, "u11-moved", reason)
    if lock == "own":
        lane_meta.write(repo.main, "harness/u11-moved", lane_meta.make("app-1", "me"))
    git(path, "checkout", "--detach")
    git(path, "commit", "--allow-empty", "-m", "feat: only here")
    commit = git(path, "rev-parse", "HEAD")
    path.rename(tmp_path / "elsewhere")

    if command == "cleanup":
        with pytest.raises(SystemExit, match=r"git worktree unlock .*\n.*git worktree repair"):
            _clean_up(repo, "u11-moved")
    else:
        _sweep(repo)

    assert f"HEAD {commit}" in git(repo.main, "worktree", "list", "--porcelain")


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


@pytest.mark.parametrize("force", [False, True])
@pytest.mark.parametrize("state", ["detached", "gone"])
def test_another_lock_is_named_when_the_lane_holds_no_branch_or_no_folder(
    tmp_path: Path, state: str, force: bool
) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u14-other", "keep it")
    if state == "detached":
        git(path, "checkout", "-q", "--detach")
    else:
        shutil.rmtree(path)

    with pytest.raises(SystemExit) as refused:
        _clean_up(repo, "u14-other", force=force)

    assert "locked by its owner (keep it)" in str(refused.value)
    assert f"run: git worktree unlock {path}" in str(refused.value)
    assert ("git worktree repair" in str(refused.value)) is (state == "gone")
    assert "harness/u14-other" in repo.branches()
    assert "locked keep it" in git(repo.main, "worktree", "list", "--porcelain")

    git(repo.main, "worktree", "unlock", str(path))
    if state == "gone":
        _clean_up(repo, "u14-other")
        assert repo.branches() == ""


@procfs
@pytest.mark.parametrize("lock", ["ended", "lost"])
def test_the_sweep_saves_the_ignored_files_of_a_lane_with_a_left_over_lock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], lock: str
) -> None:
    repo = make_repo(tmp_path)
    reason = f"claude session x (pid {_ended()})" if lock == "ended" else OWN
    path = _landed(repo, "u15-notes", reason)
    if lock == "ended":
        lane_meta.write(repo.main, "harness/u15-notes", lane_meta.make("app-1", "me"))
    exclude = repo.main / ".git" / "info" / "exclude"
    exclude.write_text("notes.txt\n", encoding="utf-8")
    (path / "notes.txt").write_text("only here", encoding="utf-8")

    _sweep(repo, "harness/u15-notes")

    assert not path.exists()
    saved = list((repo.main / ".git").rglob("notes.txt"))
    assert [one.read_text(encoding="utf-8") for one in saved] == ["only here"]
    shown = capsys.readouterr()
    assert shown.out == ""
    assert "Preserved 1 generated artifact" in shown.err


@procfs
@pytest.mark.parametrize("lock", [None, "own", "ended", "keep it"])
def test_every_clean_up_keeps_a_lane_in_which_a_process_works(
    tmp_path: Path, lock: str | None
) -> None:
    repo = make_repo(tmp_path)
    ended = f"claude session x (pid {_ended()})"
    path = _landed(repo, "u6-used", {"own": OWN, "ended": ended}.get(lock or "", lock))
    inner = path / "inner"
    inner.mkdir()
    lane_meta.write(repo.main, "harness/u6-used", lane_meta.make("app-1", "me"))
    session = next(one for one in worktree.list_sessions(repo.main) if one.name == "u6-used")

    with _worker(inner) as pid:
        with pytest.raises(SystemExit) as refused:
            _clean_up(repo, "u6-used", force=True)
        pruned = lane_prune.prune(repo.main, {}, records=no_records)
        swept = [*_sweep(repo, "harness/u6-used"), *_sweep(repo)]
        with pytest.raises(SystemExit) as direct:
            worktree.cleanup("u6-used", repo_root=repo.main)
        own = own_cleanup.live(own_cleanup.Context(repo.main, "me", "main"), session)

    said = [str(refused.value), str(direct.value), "\n".join(pruned), own]
    said += [one.reason for one in swept]
    assert [f"(pid {pid})" in text for text in said] == [True] * 6
    assert path.exists()

    if lock == "keep it":
        git(repo.main, "worktree", "unlock", str(path))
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
def test_a_pipe_behind_the_clean_up_in_the_lane_does_not_hold_it(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u10-piped")
    start = "from basicly.entry import main; raise SystemExit(main())"
    script = '"$0" -c "$1" worktree cleanup u10-piped 2>&1 | cat'

    done = subprocess.run(
        ["sh", "-c", script, sys.executable, start],
        cwd=path,
        capture_output=True,
        text=True,
        check=False,
        start_new_session=True,
    )

    assert not path.exists(), done.stdout + done.stderr


CLEAN = '"$0" -c "$1" worktree cleanup u12-beside'
WORK = '(cd "$2" && exec sleep 60) & echo $! > "$3"; sleep 0.2; '
STOP = 'kill "$(cat "$3")"'


@procfs
@pytest.mark.parametrize(
    "script",
    [
        f"{WORK}{CLEAN} 2>&1 | cat; {STOP}",
        f"{{ {WORK}{CLEAN}; {STOP}; }} 2>&1 | cat",
        f"{{ {WORK}echo; }} | {CLEAN} 2>&1; {STOP}",
    ],
    ids=["before", "same-pipe", "into"],
)
def test_work_that_the_same_script_started_earlier_in_the_lane_holds_it(
    tmp_path: Path, script: str
) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u12-beside")
    start = "from basicly.entry import main; raise SystemExit(main())"
    noted, said = tmp_path / "pid", tmp_path / "said"

    with said.open("w", encoding="utf-8") as out:
        subprocess.run(
            ["sh", "-c", script, sys.executable, start, path, noted],
            cwd=repo.main,
            stdout=out,
            stderr=out,
            check=False,
            start_new_session=True,
        )

    assert f"sleep (pid {noted.read_text().strip()})" in said.read_text(encoding="utf-8")
    assert path.exists()


@procfs
@pytest.mark.parametrize("lock", ["ended", "lost"])
@pytest.mark.parametrize("command", ["cleanup", "prune"])
def test_a_moved_lane_on_its_branch_keeps_its_staged_work(
    tmp_path: Path, lock: str, command: str
) -> None:
    repo = make_repo(tmp_path)
    reason = f"claude session x (pid {_ended()})" if lock == "ended" else OWN
    path = _landed(repo, "u13-moved", reason)
    (path / "draft.txt").write_text("staged", encoding="utf-8")
    git(path, "add", "draft.txt")
    (path / "draft.txt").write_text("later", encoding="utf-8")
    moved = path.rename(tmp_path / "elsewhere")

    if command == "cleanup":
        with pytest.raises(SystemExit, match=r"git worktree unlock .*\n.*git worktree repair"):
            _clean_up(repo, "u13-moved")
    else:
        _sweep(repo)
    git(repo.main, "worktree", "repair", str(moved))

    assert git(moved, "show", ":draft.txt").strip() == "staged"
    assert "harness/u13-moved" in repo.branches()


@procfs
@pytest.mark.parametrize("inner", ["", "inner"])
def test_a_process_that_reached_the_lane_by_another_path_holds_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inner: str
) -> None:
    lane = tmp_path / "lane"
    (lane / "inner").mkdir(parents=True)
    monkeypatch.setattr(Path, "readlink", lambda _self: Path("/mnt/elsewhere"))

    with _worker(lane / inner) as pid:
        assert live_process.inside(lane).endswith(f"(pid {pid})")
        assert live_process.inside(tmp_path / "lane" / "inner", {pid}) == ""


@procfs
def test_a_reused_process_id_is_not_the_process_that_began_earlier() -> None:
    assert live_process.alive(os.getpid())
    assert not live_process.alive(os.getpid(), 1)


THREAD_ONLY = """
import ctypes, os, threading
def stay():
    os.write(1, bytes([10]))
    os.read(0, 1)
    os._exit(0)
threading.Thread(target=stay).start()
ctypes.CDLL(None).pthread_exit(None)
"""


def _until_first_thread_ended(pid: int) -> None:
    ends = time.monotonic() + 10
    while time.monotonic() < ends:
        try:
            Path(f"/proc/{pid}/cwd").readlink()
        except OSError:
            return
        time.sleep(0.02)
    raise AssertionError("the first thread of the process did not end")


@procfs
def test_a_process_whose_first_thread_ended_still_holds_the_lane(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u16-thread", OWN)

    with subprocess.Popen(
        [sys.executable, "-c", THREAD_ONLY],
        cwd=path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=True,
    ) as made:
        assert made.stdout is not None
        made.stdout.readline()
        _until_first_thread_ended(made.pid)
        with pytest.raises(SystemExit, match=rf"\(pid {made.pid}\)"):
            _clean_up(repo, "u16-thread")
        assert made.stdin is not None
        made.stdin.close()

    _clean_up(repo, "u16-thread")

    assert not path.exists()


@procfs
@pytest.mark.parametrize("lock", [None, OWN, "ended"])
def test_a_second_worktree_in_the_lane_keeps_it(tmp_path: Path, lock: str | None) -> None:
    repo = make_repo(tmp_path)
    reason = f"claude session x (pid {_ended()})" if lock == "ended" else lock
    path = _landed(repo, "u17-outer", reason)
    (repo.main / ".git" / "info" / "exclude").write_text("agents/\n", encoding="utf-8")
    inner = path / "agents" / "one"
    git(repo.main, "worktree", "add", "--detach", str(inner), "HEAD")
    lane_meta.write(repo.main, "harness/u17-outer", lane_meta.make("app-1", "me"))

    with pytest.raises(SystemExit) as refused:
        _clean_up(repo, "u17-outer")
    pruned = "\n".join(lane_prune.prune(repo.main, {}, records=no_records))
    swept = [one.reason for one in _sweep(repo, "harness/u17-outer")]

    assert f"git worktree remove {inner}" in str(refused.value)
    assert [str(inner) in text for text in (pruned, *swept)] == [True, True]
    assert inner.exists()

    git(repo.main, "worktree", "remove", str(inner))
    _clean_up(repo, "u17-outer")

    assert not path.exists()
