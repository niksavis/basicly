from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from basicly import lane_meta, lane_prune
from tests.lane_prune_fixture import git, make_repo, no_records
from tests.test_live_process import OWN, _clean_up, _ended, _landed, _sweep, procfs


@procfs
@pytest.mark.parametrize("held", [None, "a trial"])
@pytest.mark.parametrize("hidden", ["agents/\n", ""])
def test_the_command_for_a_second_worktree_in_the_lane_removes_it(
    tmp_path: Path, hidden: str, held: str | None
) -> None:
    repo = make_repo(tmp_path)
    path = _landed(repo, "u18-outer", OWN)
    (repo.main / ".git" / "info" / "exclude").write_text(hidden, encoding="utf-8")
    inner = path / "agents" / "one"
    lock = [] if held is None else ["--lock", "--reason", held]
    git(repo.main, "worktree", "add", *lock, "--detach", str(inner), "HEAD")
    lane_meta.write(repo.main, "harness/u18-outer", lane_meta.make("app-1", "me"))

    pruned = "\n".join(lane_prune.prune(repo.main, {}, records=no_records))
    swept = "\n".join(one.reason for one in _sweep(repo, "harness/u18-outer"))

    for text in (pruned, swept):
        assert (held or "") in text
        command = next(line for line in text.splitlines() if str(inner) in line)
    subprocess.run(["sh", "-c", command.partition("run: ")[2]], cwd=repo.main, check=True)
    assert not inner.exists()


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
