from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from basicly import lane_sweep
from tests.lane_prune_fixture import git, make_repo
from tests.test_lane_sweep import ME, Ledger, _has_branch, _lane

if TYPE_CHECKING:
    import pytest


def test_a_close_sweeps_only_the_lanes_of_that_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    one = _lane(repo, "k1", "app-21")
    two = _lane(repo, "k2", "app-22")
    for name in ("k1", "k2"):
        repo.land(name)
    repo.pull()
    ledger = Ledger(app_21="closed", app_22="closed")
    monkeypatch.setattr(lane_sweep, "statuses", ledger.read)

    def trap(*_a: object) -> list[str]:
        raise AssertionError("gh was called")

    monkeypatch.setattr(lane_sweep, "gh_merged_heads", trap)
    monkeypatch.setattr(lane_sweep.shutil, "which", lambda _name: None)

    lines = lane_sweep.after_close(repo.main, "app-21", ME)

    assert lines == ["lane sweep: removed harness/k1 (merged, record app-21)"]
    assert not one.exists()
    assert two.exists() and _has_branch(repo, "harness/k2")


def test_a_close_keeps_the_lane_it_runs_inside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "k3", "app-23")
    repo.land("k3")
    repo.pull()
    monkeypatch.setattr(lane_sweep, "statuses", Ledger(app_23="closed").read)
    monkeypatch.chdir(repo.root)

    lines = lane_sweep.after_close(path, "app-23", ME)

    assert lines == [
        "lane sweep: keep harness/k3 (merged, record app-23): this command runs inside it"
    ]
    assert path.exists()


def test_a_close_with_gh_removes_a_squash_merged_lane_without_a_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "k4", "app-24")
    head = git(repo.main, "rev-parse", "harness/k4")
    monkeypatch.setattr(lane_sweep, "statuses", Ledger(app_24="closed").read)
    monkeypatch.setattr(lane_sweep.shutil, "which", lambda _name: "gh")
    monkeypatch.setattr(lane_sweep, "gh_merged_heads", lambda _main, _branch: [head])

    lines = lane_sweep.after_close(repo.main, "app-24", ME)

    assert lines == ["lane sweep: removed harness/k4 (squash-merged, record app-24)"]
    assert not (repo.main.parent / "proj.worktrees" / ".bundles").exists()
