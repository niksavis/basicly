from __future__ import annotations

from pathlib import Path

import pytest

from basicly import lane_meta, lane_sweep, loop, worktree
from tests.lane_prune_fixture import Repo, git, make_repo
from tests.test_lane_sweep import ME, Ledger, _has_branch, _lane
from tests.test_loop import CONFIG, _state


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


def test_a_close_with_gh_keeps_a_squash_merged_lane_with_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "k4", "app-24")
    head = git(repo.main, "rev-parse", "harness/k4")
    monkeypatch.setattr(lane_sweep, "statuses", Ledger(app_24="closed").read)
    monkeypatch.setattr(lane_sweep.shutil, "which", lambda _name: "gh")
    monkeypatch.setattr(lane_sweep, "gh_merged_heads", lambda _main, _branch: [head])

    lines = lane_sweep.after_close(repo.main, "app-24", ME)

    assert len(lines) == 1
    assert lines[0].startswith("lane sweep: keep harness/k4 (closed, record app-24): ")
    assert "read it with git log -p" in lines[0] and "--force" not in lines[0]
    assert path.exists() and _has_branch(repo, "harness/k4")
    assert not (repo.main.parent / "proj.worktrees" / ".bundles").exists()


def test_a_close_keeps_the_lane_the_process_runs_inside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "k5", "app-25")
    repo.land("k5")
    repo.pull()
    monkeypatch.setattr(lane_sweep, "statuses", Ledger(app_25="closed").read)
    monkeypatch.setattr(lane_sweep.shutil, "which", lambda _name: None)
    monkeypatch.chdir(path)

    lines = lane_sweep.after_close(repo.main, "app-25", ME)

    assert lines == [
        "lane sweep: keep harness/k5 (merged, record app-25): this command runs inside it"
    ]
    assert path.exists()


def test_a_failure_on_one_lane_still_reports_the_lanes_already_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    lanes = {name: _lane(repo, name, "app-26") for name in ("k6", "k7")}
    for name in lanes:
        repo.land(name)
    repo.pull()
    head = git(repo.main, "rev-parse", "harness/k7")
    monkeypatch.setattr(lane_sweep, "statuses", Ledger(app_26="closed").read)
    monkeypatch.setattr(lane_sweep.shutil, "which", lambda _name: None)
    logged: list[object] = []

    def log_once(_common: object, entry: object) -> None:
        if logged:
            raise OSError("disk full")
        logged.append(entry)

    monkeypatch.setattr(lane_sweep.removal_log, "write", log_once)

    lines = lane_sweep.after_close(repo.main, "app-26", ME)

    assert lines[0] == "lane sweep: removed harness/k6 (merged, record app-26)"
    assert lines[1] == (
        "lane sweep: removed harness/k7 (merged, record app-26): "
        "the removal log was not written: disk full; add the entry by hand: "
        f"lane {lanes['k7']}, head {head}, bundle none"
    )


def _close_a_lane_whose_folder_is_away(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, land: bool
) -> str:
    if land:
        repo.land("k8")
        repo.pull()
    lane = repo.main.parent / "proj.worktrees" / "k8"
    lane.rename(repo.root / "lane-away")
    monkeypatch.setattr(lane_sweep, "statuses", Ledger(app_28="closed").read)
    monkeypatch.setattr(lane_sweep, "comment", lambda *_a: None)
    monkeypatch.setattr(lane_sweep.shutil, "which", lambda _name: None)
    lines = lane_sweep.after_close(repo.main, "app-28", ME)
    (repo.root / "lane-away").rename(lane)
    return "\n".join(lines)


@pytest.mark.parametrize("land", [True, False])
def test_a_close_leaves_another_worktree_whose_folder_is_away(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, land: bool
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "k8", "app-28")
    other = tmp_path / "loose"
    git(repo.main, "worktree", "add", "-q", "--detach", str(other))
    (other / "only.txt").write_text("only copy\n", encoding="utf-8")
    git(other, "add", ".")
    git(other, "commit", "-q", "-m", "only here")
    head = git(other, "rev-parse", "HEAD")
    other.rename(tmp_path / "loose-away")

    said = _close_a_lane_whose_folder_is_away(repo, monkeypatch, land)
    (tmp_path / "loose-away").rename(other)

    assert "removed harness/k8" in said and not _has_branch(repo, "harness/k8")
    assert git(other, "rev-parse", "HEAD") == head
    assert git(other, "show", "HEAD:only.txt") == "only copy"
    assert head in git(repo.main, "worktree", "list", "--porcelain")


def test_a_close_keeps_a_missing_lane_that_a_person_locked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    lane = _lane(repo, "k8", "app-28")
    git(repo.main, "worktree", "lock", "--reason", "on my other drive", str(lane))

    said = _close_a_lane_whose_folder_is_away(repo, monkeypatch, land=True)

    assert "on my other drive" in said and "removed harness/k8" not in said
    assert _has_branch(repo, "harness/k8") and git(lane, "status", "--porcelain") == ""
    assert lane_meta.read(repo.main, "harness/k8") is not None
    assert worktree.load_session("k8", repo.main) is not None


def test_a_close_keeps_a_missing_lane_with_a_commit_in_a_submodule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    lane = _lane(repo, "k8", "app-28")
    allow = ("-c", "protocol.file.allow=always")
    git(lane, *allow, "submodule", "--quiet", "add", str(repo.origin), "sub")
    git(lane, "commit", "-q", "-m", "add sub")
    git(lane, "push", "-q", "origin", "harness/k8")
    git(lane / "sub", "commit", "-q", "--allow-empty", "-m", "only here")
    head = git(lane / "sub", "rev-parse", "HEAD")

    said = _close_a_lane_whose_folder_is_away(repo, monkeypatch, land=True)

    assert "submodules can hold commits" in said and "removed harness/k8" not in said
    assert _has_branch(repo, "harness/k8") and git(lane / "sub", "rev-parse", "HEAD") == head


def test_a_loop_close_prints_what_the_sweep_did(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx = loop._Ctx(tmp_path, "i", _state("build"), CONFIG, loop.Inputs(execution="worker"))
    monkeypatch.setattr(loop, "_write", lambda *_a, **_k: None)
    monkeypatch.setattr(
        lane_sweep, "after_close", lambda *_a: ["lane sweep: removed harness/i (merged)"]
    )

    assert loop._close_record(ctx, "i", "shipped") is None

    assert "lane sweep: removed harness/i (merged)" in capsys.readouterr().err
