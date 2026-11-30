from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from basicly import delivery_pr, landing_recovery, tracker
from tests.delivery_pr_fixture import CLOCK, RECORD, Gh, _lane, _repo

if TYPE_CHECKING:
    from pathlib import Path


def _artifact(repo: Path) -> dict:
    found = tracker.read_artifacts(repo, RECORD).get("landing-verification")
    return found if isinstance(found, dict) else {}


def _merged_without_evidence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Gh]:
    repo = _repo(tmp_path)
    gh = Gh(repo)

    def interrupted(*_args: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(delivery_pr.tracker, "add_artifact", interrupted)
        with pytest.raises(KeyboardInterrupt):
            delivery_pr.deliver(repo, _lane(repo), "main", gh, CLOCK)
    return repo, gh


def test_a_merge_interrupted_before_its_evidence_gets_the_evidence_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, gh = _merged_without_evidence(tmp_path, monkeypatch)
    assert _artifact(repo) == {}

    assert landing_recovery.recover(repo, "lane-a", RECORD, "main", gh) is None

    found = _artifact(repo)
    assert found["status"] == "ci-verified"
    assert found["head"] == gh.merged
    assert found["lane"] == "lane-a"
    assert found["run"] == "https://example.invalid/runs/7"
    assert len([call for call in gh.calls if call[:2] == ["pr", "merge"]]) == 1


def test_a_lane_with_no_merged_pull_request_is_refused_by_name(tmp_path: Path) -> None:
    repo = _repo(tmp_path)

    said = landing_recovery.recover(repo, "lane-a", RECORD, "main", Gh(repo))

    assert said == "no merged pull request of lane lane-a into main; nothing landed to confirm"
    assert _artifact(repo) == {}


def test_a_failed_run_on_the_merged_head_writes_no_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, gh = _merged_without_evidence(tmp_path, monkeypatch)
    gh.run["conclusion"] = "failure"

    said = landing_recovery.recover(repo, "lane-a", RECORD, "main", gh)

    assert said is not None
    assert "cannot be rebuilt" in said
    assert _artifact(repo) == {}
