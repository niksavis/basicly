from __future__ import annotations

from pathlib import Path

import pytest

from basicly import lane_owner, own_cleanup_run, tracker
from basicly.checkout import git
from tests.own_cleanup_fixture import (
    ENV,
    RECORD,
    branch_exists,
    cleanup,
    commit,
    install_ledger,
    land,
    land_a_copy,
    make_lane,
    make_repo,
    verdict,
)


def lane_of_record(main: Path, name: str, record: str = RECORD) -> tuple[Path, str]:
    path, _ = make_lane(main, name)
    git(["commit", "-q", "--amend", "-m", f"feat: {name} ({record})"], cwd=path)
    return path, git(["rev-parse", "HEAD"], cwd=path).stdout.strip()


@pytest.fixture
def main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    install_ledger(monkeypatch)
    repo = make_repo(tmp_path)
    _, head = lane_of_record(repo, "feat-2")
    land(repo, head)
    monkeypatch.setattr(tracker, "open_refusal", lambda _root, _id: "")
    return repo


def test_backups_refuses_to_delete_and_changes_nothing(main, tmp_path):
    path, _ = lane_of_record(main, "feat")
    with pytest.raises(SystemExit, match="deletes nothing"):
        cleanup(main, tmp_path / "home", backups=True)
    assert path.exists() and branch_exists(main, "feat")


def test_backups_lists_a_fully_merged_lane_of_the_record(main, tmp_path):
    lines = cleanup(main, tmp_path / "home", backups=True, dry_run=True)
    assert verdict(lines, "feat-2").endswith(": delete")


def test_backups_does_not_list_a_newer_unmerged_attempt_or_another_record(main, tmp_path):
    lane_of_record(main, "feat-3")
    lane_of_record(main, "feat-1", "basicly-other")
    lines = cleanup(main, tmp_path / "home", backups=True, dry_run=True)
    assert "not merged" in verdict(lines, "feat-3")
    assert "not merged" in verdict(lines, "feat-1")


def test_backups_refuses_a_record_that_upstream_does_not_hold(main, tmp_path):
    with pytest.raises(SystemExit, match=r"holds no commit whose subject ends with"):
        cleanup_other(main, tmp_path / "home")


def cleanup_other(main: Path, home: Path) -> list[str]:
    lines: list[str] = []
    options = own_cleanup_run.Options(
        True, "basicly-other", [], home, False, home.parent / "temp", True
    )
    own_cleanup_run.run(main, {"BASICLY_TRACKER_SESSION": "session-own"}, options, lines.append)
    return lines


def test_backups_keeps_everything_of_an_open_record(main, tmp_path, monkeypatch):
    monkeypatch.setattr(tracker, "open_refusal", lambda _root, _id: f"{_id} is open, not closed")
    with pytest.raises(SystemExit, match="is open, not closed"):
        cleanup(main, tmp_path / "home", backups=True, dry_run=True)


def _bundle(main: Path, home: Path, name: str) -> Path:
    head = git(["rev-parse", f"harness/{name}"], cwd=main).stdout.strip()
    target = home / ".local/share/basicly/bundles/repo" / f"harness-{name}-{head[:12]}.bundle"
    target.parent.mkdir(parents=True, exist_ok=True)
    git(["bundle", "create", str(target), f"harness/{name}"], cwd=main)
    lane_owner.record(target, ENV)
    return target


def test_backups_deletes_only_the_bundle_of_a_merged_copy(main, tmp_path, monkeypatch):
    monkeypatch.setattr(own_cleanup_run, "BACKUP_DELETES", True)
    home = tmp_path / "home"
    lane_of_record(main, "feat-3")
    merged, newer = _bundle(main, home, "feat-2"), _bundle(main, home, "feat-3")
    cleanup(main, home, backups=True)
    assert not merged.exists()
    assert newer.exists()


def _deliver_by_merge_commit(main: Path, name: str) -> None:
    git(["merge", "-q", "--no-ff", f"harness/{name}", "-m", "Merge pull request #9"], cwd=main)
    git(["push", "-q", "origin", "main"], cwd=main)


def _listed(main: Path, tmp_path: Path, bundle: Path) -> list[str]:
    lines = cleanup(main, tmp_path / "home", backups=True, dry_run=True)
    return [line for line in lines if line.startswith(f"backup {bundle.name}")]


def test_backups_lists_a_lane_and_its_bundle_that_landed_as_a_copy_and_deletes_neither(
    main, tmp_path
):
    path, head = lane_of_record(main, "feat-9")
    land_a_copy(main, head)
    bundle = _bundle(main, tmp_path / "home", "feat-9")

    lines = cleanup(main, tmp_path / "home", backups=True, dry_run=True)

    assert verdict(lines, "feat-9").endswith(": delete a merged copy of the change")
    assert [line for line in lines if line.startswith(f"backup {bundle.name}")] == [
        f"backup {bundle.name} at {head[:12]}: delete"
    ]
    with pytest.raises(SystemExit, match="deletes nothing"):
        cleanup(main, tmp_path / "home", backups=True)
    assert path.exists() and bundle.exists() and branch_exists(main, "feat-9")


def test_backups_lists_the_bundle_of_a_lane_delivered_by_a_merge_commit(main, tmp_path):
    lane_of_record(main, "feat-4")
    _deliver_by_merge_commit(main, "feat-4")
    bundle = _bundle(main, tmp_path / "home", "feat-4")

    listed = _listed(main, tmp_path, bundle)

    assert len(listed) == 1 and listed[0].endswith(": delete")


def test_backups_lists_a_merge_delivered_lane_that_merged_main_into_itself(main, tmp_path):
    path, _ = lane_of_record(main, "feat-6")
    commit(main, "other.txt")
    git(["push", "-q", "origin", "main"], cwd=main)
    message = "Merge remote-tracking branch 'origin/main' into harness/feat-6"
    git(["merge", "-q", "--no-ff", "main", "-m", message], cwd=path)
    _deliver_by_merge_commit(main, "feat-6")
    bundle = _bundle(main, tmp_path / "home", "feat-6")

    listed = _listed(main, tmp_path, bundle)

    assert len(listed) == 1 and listed[0].endswith(": delete")


def test_backups_does_not_list_a_merge_delivered_lane_of_another_record(main, tmp_path):
    lane_of_record(main, "feat-5", "basicly-other")
    _deliver_by_merge_commit(main, "feat-5")

    assert _listed(main, tmp_path, _bundle(main, tmp_path / "home", "feat-5")) == []


def test_backups_does_not_list_a_lane_merged_by_fast_forward(main, tmp_path):
    lane_of_record(main, "feat-7")
    git(["merge", "-q", "--ff-only", "harness/feat-7"], cwd=main)
    git(["push", "-q", "origin", "main"], cwd=main)

    assert _listed(main, tmp_path, _bundle(main, tmp_path / "home", "feat-7")) == []


def test_backups_does_not_list_a_merge_delivered_lane_with_later_unmerged_work(main, tmp_path):
    path, _ = lane_of_record(main, "feat-8")
    _deliver_by_merge_commit(main, "feat-8")
    git(["commit", "-q", "--allow-empty", "-m", f"feat: more ({RECORD})"], cwd=path)

    assert _listed(main, tmp_path, _bundle(main, tmp_path / "home", "feat-8")) == []
