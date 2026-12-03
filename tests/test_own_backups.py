from __future__ import annotations

from pathlib import Path

import pytest

from basicly import own_cleanup_run, tracker
from basicly.checkout import git
from tests.own_cleanup_fixture import (
    RECORD,
    branch_exists,
    cleanup,
    install_ledger,
    land,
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
    landed = git(["rev-parse", "HEAD"], cwd=repo).stdout.strip()
    landing = {"status": "ci-verified", "lane": "feat-2", "head": landed}
    monkeypatch.setattr(tracker, "landing_of", lambda _root, _id: ("closed", landing))
    return repo


def test_backups_refuses_to_delete_and_changes_nothing(main, tmp_path):
    path, _ = lane_of_record(main, "feat")
    with pytest.raises(SystemExit, match="deletes nothing"):
        cleanup(main, tmp_path / "home", backups=True)
    assert path.exists() and branch_exists(main, "feat")


def test_backups_lists_only_older_versions_of_the_merged_record(main, tmp_path):
    lane_of_record(main, "feat")
    lane_of_record(main, "feat-3")
    lane_of_record(main, "feat-1", "basicly-other")
    lines = cleanup(main, tmp_path / "home", backups=True, dry_run=True)
    assert verdict(lines, "feat").endswith("delete an older version of the merged change")
    assert "not merged" in verdict(lines, "feat-3")
    assert "not merged" in verdict(lines, "feat-1")


def test_backups_keeps_everything_of_an_open_record(main, tmp_path, monkeypatch):
    monkeypatch.setattr(tracker, "landing_of", lambda _root, _id: ("open", None))
    with pytest.raises(SystemExit, match="is open, not closed"):
        cleanup(main, tmp_path / "home", backups=True, dry_run=True)


def test_backups_deletes_the_older_version_and_its_own_bundle(main, tmp_path, monkeypatch):
    monkeypatch.setattr(own_cleanup_run, "BACKUP_DELETES", True)
    home = tmp_path / "home"
    lane_of_record(main, "feat")
    cleanup(main, home, discard=("feat",))
    bundles = home / ".local/share/basicly/bundles/repo"
    assert len(list(bundles.glob("*.bundle"))) == 1
    path, _ = lane_of_record(main, "feat-1")
    cleanup(main, home, backups=True)
    assert not path.exists() and not branch_exists(main, "feat-1")
    assert list(bundles.iterdir()) == []
