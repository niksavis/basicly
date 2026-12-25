from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from basicly import (
    lane_bundle,
    lane_meta,
    lane_prune,
    lane_sweep,
    removal_log,
    tracker,
    worktree,
)
from basicly.checkout import git_common_dir
from tests import flipped_tracker
from tests.lane_prune_fixture import Repo, git, make_repo

ME = {"BASICLY_TRACKER_SESSION": "me"}
NOW = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


class Ledger:
    def __init__(self, **statuses: str) -> None:
        self.statuses = {key.replace("_", "-"): value for key, value in statuses.items()}
        self.comments: list[tuple[str, str]] = []

    def read(self, _main: Path) -> dict[str, str]:
        return dict(self.statuses)

    def comment(self, _main: Path, record: str, text: str) -> None:
        self.comments.append((record, text))


def _lane(
    repo: Repo, name: str, record: str, session: str = "me", trial: tuple[str, datetime] = ("", NOW)
) -> Path:
    path = repo.lane(name)
    expires, made = trial
    purpose = "experiment" if expires else "deliver"
    meta = lane_meta.make(record, session, purpose, expires, now=made)
    lane_meta.write(repo.main, f"harness/{name}", meta)
    return path


def _options(ledger: Ledger, **kw: object) -> lane_sweep.Options:
    base = lane_sweep.Options(
        records=ledger.read, comment=ledger.comment, merged_heads=None, now=NOW
    )
    return replace(base, **kw)


def _sweep(repo: Repo, ledger: Ledger, **kw: object) -> list[lane_sweep.Verdict]:
    return lane_sweep.sweep(repo.main, ME, _options(ledger, **kw))


def _one(verdicts: list[lane_sweep.Verdict], branch: str) -> lane_sweep.Verdict:
    return next(v for v in verdicts if v.branch == branch)


def _has_branch(repo: Repo, branch: str) -> bool:
    return bool(git(repo.main, "branch", "--list", branch))


def test_an_own_merged_lane_of_a_closed_record_is_removed_with_its_metadata(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "m1", "app-1")
    repo.land("m1")
    repo.pull()

    found = _one(_sweep(repo, Ledger(app_1="closed")), "harness/m1")

    assert (found.kind, found.action) == ("merged", "removed")
    assert not path.exists()
    assert not _has_branch(repo, "harness/m1")
    assert lane_meta.read(repo.main, "harness/m1") is None
    assert worktree.load_session("m1", repo.main) is None
    log = removal_log.location(git_common_dir(repo.main)).read_text(encoding="utf-8")
    assert "harness/m1" in log


def test_a_merged_lane_of_an_open_record_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "m2", "app-2")
    repo.land("m2")
    repo.pull()

    found = _one(_sweep(repo, Ledger(app_2="open")), "harness/m2")

    assert (found.kind, found.action) == ("open", "keep")
    assert path.exists()


@pytest.mark.parametrize("ledger", [Ledger(), None])
def test_an_owner_record_that_cannot_be_read_keeps_even_a_merged_lane(
    tmp_path: Path, ledger: Ledger | None
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "m3", "app-3")
    repo.land("m3")
    repo.pull()

    def broken(_main: Path) -> dict[str, str]:
        raise RuntimeError("ledger unreadable")

    used = ledger or Ledger()
    verdicts = lane_sweep.sweep(
        repo.main,
        ME,
        lane_sweep.Options(
            records=used.read if ledger else broken,
            comment=used.comment,
            merged_heads=None,
            now=NOW,
        ),
    )

    found = _one(verdicts, "harness/m3")
    assert (found.kind, found.action) == ("owner-unreadable", "keep")
    assert path.exists() and _has_branch(repo, "harness/m3")


def test_a_closed_unmerged_lane_is_bundled_commented_then_removed(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "c1", "app-4")
    head = git(repo.main, "rev-parse", "harness/c1")
    ledger = Ledger(app_4="closed")

    found = _one(_sweep(repo, ledger), "harness/c1")

    assert (found.kind, found.action) == ("closed", "bundled and removed")
    bundles = list((repo.main.parent / "proj.worktrees" / ".bundles").glob("*.bundle"))
    assert len(bundles) == 1
    assert f"{head} refs/heads/harness/c1" in git(
        repo.main, "bundle", "list-heads", str(bundles[0])
    )
    assert ledger.comments == [("app-4", ledger.comments[0][1])]
    assert f"proj.worktrees/.bundles/{bundles[0].name}" in ledger.comments[0][1]
    since = git(repo.main, "rev-parse", "origin/main")
    assert f"only the commits origin/main lacked at {since}" in ledger.comments[0][1]
    assert str(tmp_path) not in ledger.comments[0][1]
    assert not _has_branch(repo, "harness/c1")


def test_a_bundle_that_fails_verify_keeps_the_branch_and_writes_no_comment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "c2", "app-5")
    ledger = Ledger(app_5="closed")
    monkeypatch.setattr(lane_bundle, "bundle_heads", lambda *_a: "")

    found = _one(_sweep(repo, ledger), "harness/c2")

    assert found.action == "failed"
    assert "bundle" in found.reason
    assert ledger.comments == []
    assert _has_branch(repo, "harness/c2")


def test_a_failed_record_comment_keeps_the_branch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "c3", "app-6")

    def refuse(*_a: object) -> None:
        raise RuntimeError("ledger locked")

    found = _one(
        lane_sweep.sweep(
            repo.main,
            ME,
            lane_sweep.Options(
                records=Ledger(app_6="closed").read, comment=refuse, merged_heads=None, now=NOW
            ),
        ),
        "harness/c3",
    )

    assert found.action == "failed" and "ledger locked" in found.reason
    assert _has_branch(repo, "harness/c3")


def test_an_expired_experiment_is_bundled_and_a_live_one_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    old = NOW - timedelta(days=3)
    _lane(repo, "e1", "app-7", trial=("2d", old))
    _lane(repo, "e2", "app-7", trial=("3d", NOW))

    verdicts = _sweep(repo, Ledger(app_7="open"))

    assert _one(verdicts, "harness/e1").kind == "expired"
    assert _one(verdicts, "harness/e1").action == "bundled and removed"
    assert (_one(verdicts, "harness/e2").kind, _one(verdicts, "harness/e2").action) == (
        "open",
        "keep",
    )
    assert _has_branch(repo, "harness/e2")


def test_an_expired_experiment_that_main_holds_is_removed_without_a_bundle(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "e3", "app-7", trial=("2d", NOW - timedelta(days=3)))
    repo.land("e3")
    repo.pull()

    found = _one(_sweep(repo, Ledger(app_7="open")), "harness/e3")

    assert (found.kind, found.action) == ("expired", "removed")
    assert not (repo.main.parent / "proj.worktrees" / ".bundles").exists()
    assert not _has_branch(repo, "harness/e3")


def test_another_sessions_lane_waits_for_approve(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "o1", "app-8", session="someone-else")
    repo.land("o1")
    repo.pull()
    ledger = Ledger(app_8="closed")

    waiting = _one(_sweep(repo, ledger), "harness/o1")

    assert waiting.action == "would-remove"
    assert "--approve harness/o1" in waiting.reason
    assert path.exists()
    approved = _one(_sweep(repo, ledger, approve={"harness/o1"}), "harness/o1")
    assert approved.action == "removed"
    assert not path.exists()


def test_a_legacy_branch_takes_its_record_from_the_name_and_waits_for_approve(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("q9z-old")
    repo.land("q9z-old")
    repo.pull()
    ledger = Ledger(app_q9z="closed")

    waiting = _one(_sweep(repo, ledger), "harness/q9z-old")

    assert (waiting.kind, waiting.action, waiting.record) == ("merged", "would-remove", "app-q9z")
    assert path.exists()
    approved = _one(_sweep(repo, ledger, approve={"harness/q9z-old"}), "harness/q9z-old")
    assert approved.action == "removed"


def test_a_branch_with_no_metadata_and_no_record_is_only_reported(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("nobody")

    found = _one(_sweep(repo, Ledger(), approve={"harness/nobody"}), "harness/nobody")

    assert (found.kind, found.action) == ("unknown", "report")
    assert path.exists() and _has_branch(repo, "harness/nobody")


def test_a_squash_merged_branch_stays_with_its_folder(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    paths = {"s1": _lane(repo, "s1", "app-9"), "s2": _lane(repo, "s2", "app-9")}
    s1 = git(repo.main, "rev-parse", "harness/s1")
    heads = {"harness/s1": [s1], "harness/s2": ["0" * 40]}

    verdicts = _sweep(repo, Ledger(app_9="closed"), merged_heads=lambda _m, b: heads[b])

    for name, path in paths.items():
        found = _one(verdicts, f"harness/{name}")
        assert (found.kind, found.action) == ("closed", "keep")
        assert "GitHub lists a merged pull request" in found.reason
        assert "read it with git log -p" in found.reason and "--force" not in found.reason
        assert path.exists() and _has_branch(repo, f"harness/{name}")


def test_without_network_no_pull_request_is_looked_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "s3", "app-10")

    def trap(*_a: object) -> list[str]:
        raise AssertionError("gh was called")

    monkeypatch.setattr(lane_sweep, "gh_merged_heads", trap)
    options = lane_sweep.Options(
        dry_run=True, merged_heads=None, records=Ledger(app_10="closed").read
    )

    assert lane_sweep.report(repo.main, ME, options, json_out=False) == 0
    assert "harness/s3" in capsys.readouterr().out


def test_a_dirty_own_lane_is_kept(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "d1", "app-11")
    repo.land("d1")
    repo.pull()
    (path / "notes.txt").write_text("keep\n", encoding="utf-8")

    found = _one(_sweep(repo, Ledger(app_11="closed")), "harness/d1")

    assert found.action == "keep" and "not clean" in found.reason
    assert (path / "notes.txt").exists()


def _state(repo: Repo) -> tuple[str, ...]:
    root = repo.main.parent / "proj.worktrees"
    files = sorted(str(p.relative_to(repo.root)) for p in repo.root.rglob("*"))
    return (
        git(repo.main, "for-each-ref"),
        git(repo.main, "config", "--list", "--local"),
        git(repo.main, "worktree", "list", "--porcelain"),
        str(sorted(p.name for p in root.iterdir())),
        "\n".join(files),
    )


def test_the_lane_fixture_starts_no_background_maintenance(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    for folder in (repo.origin, repo.main, repo.other):
        assert git(folder, "config", "--local", "maintenance.auto") == "false"


def test_a_dry_run_writes_nothing(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "r1", "app-12")
    gone = _lane(repo, "r2", "app-12")
    repo.land("r1")
    repo.pull()
    git(repo.main, "worktree", "remove", "--force", str(gone))
    ledger = Ledger(app_12="closed")
    before = _state(repo)

    verdicts = _sweep(repo, ledger, dry_run=True)

    assert _state(repo) == before
    assert ledger.comments == []
    assert {v.action for v in verdicts} == {"would-remove", "would-bundle-remove"}


def test_a_session_file_goes_only_when_its_folder_and_branch_are_gone(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    for name in ("g1", "g2"):
        worktree.save_session(
            worktree.Session(name, f"harness/{name}", "main", "", str(tmp_path / name), ""),
            repo.main,
        )
    git(repo.main, "branch", "harness/g2")

    _sweep(repo, Ledger())

    assert worktree.load_session("g1", repo.main) is None
    assert worktree.load_session("g2", repo.main) is not None
    log = removal_log.location(git_common_dir(repo.main)).read_text(encoding="utf-8")
    assert "g1" in log


def test_the_json_output_is_one_document(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "j1", "app-13")
    options = lane_sweep.Options(dry_run=True, records=Ledger(app_13="open").read)

    assert lane_sweep.report(repo.main, ME, options, json_out=True) == 0

    found = json.loads(capsys.readouterr().out)
    assert {"branch": "harness/j1", "class": "open", "action": "keep"}.items() <= found[0].items()


def test_an_unreadable_tracker_keeps_even_an_approved_legacy_merged_branch(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    path = repo.lane("legacy-done")
    repo.land("legacy-done")
    repo.pull()

    def broken(_main: Path) -> dict[str, str]:
        raise RuntimeError("ledger unreadable")

    verdicts = lane_sweep.sweep(
        repo.main,
        ME,
        lane_sweep.Options(
            approve={"harness/legacy-done"},
            records=broken,
            comment=Ledger().comment,
            merged_heads=None,
            now=NOW,
        ),
    )

    found = _one(verdicts, "harness/legacy-done")
    assert (found.kind, found.action) == ("owner-unreadable", "keep")
    assert path.exists()


def test_session_start_never_looks_up_a_pull_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "h1", "app-15")

    def trap(*_a: object) -> list[str]:
        raise AssertionError("gh was called")

    monkeypatch.setattr(lane_sweep, "gh_merged_heads", trap)

    lane_prune.session_start(repo.main, ME)

    assert _has_branch(repo, "harness/h1")


def test_the_bundle_comment_lands_through_the_real_tracker_writer(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "c9", "app-9")
    flipped_tracker.flipped_repo(repo.main)
    flipped_tracker.seed_records(repo.main, [{"id": "app-9", "status": "closed"}])
    options = lane_sweep.Options(merged_heads=None, now=NOW)

    found = _one(lane_sweep.sweep(repo.main, ME, options), "harness/c9")

    assert (found.kind, found.action) == ("closed", "bundled and removed")
    record = tracker.read_record(repo.main, "app-9")
    assert record is not None
    texts = [str(row.get("text", "")) for row in record.get("comments", [])]
    assert any("harness/c9" in text and "bundled to" in text for text in texts)
    assert not _has_branch(repo, "harness/c9")


def test_an_approved_action_that_did_not_complete_exits_non_zero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "c8", "app-8")

    def refuse(*_a: object) -> None:
        raise tracker.TrackerWriteRefusedError("refused")

    code = lane_sweep.report(
        repo.main, ME, _options(Ledger(app_8="closed"), comment=refuse), json_out=True
    )

    assert code == 1
    shown = json.loads(capsys.readouterr().out)
    assert [row["action"] for row in shown if row["branch"] == "harness/c8"] == ["failed"]
    assert _has_branch(repo, "harness/c8")
