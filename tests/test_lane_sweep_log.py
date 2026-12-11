from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from basicly import lane_sweep, removal_log, worktree
from basicly.checkout import git_common_dir
from tests.lane_prune_fixture import git, make_repo
from tests.test_lane_sweep import ME, Ledger, _has_branch, _lane, _one, _options, _sweep

if TYPE_CHECKING:
    import pytest


def _full_disk(_common: Path, _removal: removal_log.Removal) -> Path:
    raise OSError("no space left on device")


def test_a_removal_missing_from_the_log_is_reported_removed_and_exits_non_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "m1", "app-1")
    kept = _lane(repo, "m2", "app-2")
    repo.land("m1")
    repo.land("m2")
    repo.pull()
    head = git(repo.main, "rev-parse", "harness/m1").strip()
    monkeypatch.setattr(removal_log, "write", _full_disk)
    classify = lane_sweep.classify
    monkeypatch.setattr(
        lane_sweep, "classify", lambda *args: replace(classify(*args), reason="main holds it")
    )
    ledger = Ledger(app_1="closed", app_2="open")

    code = lane_sweep.report(repo.main, ME, _options(ledger), json_out=False)

    shown = capsys.readouterr()
    removed = next(line for line in shown.out.splitlines() if "harness/m1" in line)
    assert code == 1
    assert removed.startswith("lane sweep: removed harness/m1")
    assert ": main holds it; the removal log was not written: no space left on device" in removed
    assert f"lane {path}, head {head}, bundle none" in removed
    assert "lane sweep: keep harness/m2" in shown.out
    assert "1 removal(s) are missing from the removal log" in shown.err
    assert not path.exists() and kept.exists()
    assert not _has_branch(repo, "harness/m1")


def test_a_bundled_removal_missing_from_the_log_names_its_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "u1", "app-1")
    monkeypatch.setattr(removal_log, "write", _full_disk)

    found = _one(_sweep(repo, Ledger(app_1="closed")), "harness/u1")

    assert found.action == "bundled and removed"
    assert ".bundle" in found.reason
    assert not path.exists()


def test_a_stale_session_missing_from_the_log_is_named_after_every_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "m2", "app-2")
    options = _options(Ledger(app_2="open"))
    kept = [v.line() for v in lane_sweep.sweep(repo.main, ME, options)]
    for name in ("g1", "g3"):
        worktree.save_session(
            worktree.Session(name, f"harness/{name}", "main", "", str(tmp_path / name), ""),
            repo.main,
        )
    log = removal_log.location(git_common_dir(repo.main))
    log.mkdir()
    refused = ""
    try:
        log.open("a").close()
    except OSError as exc:
        refused = str(exc)

    code = lane_sweep.report(repo.main, ME, options, json_out=False)

    shown = capsys.readouterr()
    assert shown.out.splitlines() == kept + [
        f"lane sweep: removed harness/{name} (session): the removal log was not written: "
        f"{refused}; add the entry by hand: session {name}, branch harness/{name}"
        for name in ("g1", "g3")
    ]
    assert shown.err == "lane sweep: 2 removal(s) are missing from the removal log\n"
    assert code == 1
    assert worktree.load_session("g1", repo.main) is None
