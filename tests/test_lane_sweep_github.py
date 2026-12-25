from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from basicly import lane_sweep
from tests.lane_prune_fixture import Repo, git, make_repo
from tests.test_lane_sweep import Ledger, _has_branch, _lane, _one, _sweep


def _github(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, answer: str | Exception, code: int = 0
) -> None:
    git(repo.main, "remote", "set-url", "origin", "git@github.com:Team/proj.git")

    def reply(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        if isinstance(answer, Exception):
            raise answer
        return subprocess.CompletedProcess(argv, code, answer, "")

    monkeypatch.setattr(lane_sweep, "run", reply)


def _merged(repo: Repo, **changed: object) -> dict[str, object]:
    return {
        "headRefOid": git(repo.main, "rev-parse", "harness/g1"),
        "baseRefName": "main",
        "isCrossRepository": False,
        "url": "https://github.com/team/proj/pull/7",
        **changed,
    }


def _ask_github(repo: Repo) -> lane_sweep.Verdict:
    asked = _sweep(repo, Ledger(app_9="closed"), merged_heads=lane_sweep.gh_merged_heads)
    return _one(asked, "harness/g1")


def test_a_pull_request_merged_at_the_last_commit_proves_the_lane(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "g1", "app-9")
    foreign = _merged(repo, isCrossRepository=True)
    _github(repo, monkeypatch, json.dumps([foreign, _merged(repo)]))

    found = _ask_github(repo)

    assert (found.kind, found.action) == ("squash-merged", "removed")
    assert not _has_branch(repo, "harness/g1")


@pytest.mark.parametrize(
    "changed",
    [
        {"isCrossRepository": True},
        {"isCrossRepository": None},
        {"url": "https://github.com/upstream/proj/pull/7"},
        {"url": None},
        {"baseRefName": "dev"},
        {"baseRefName": None},
        {"headRefOid": "0" * 40},
        {"headRefOid": None},
    ],
)
def test_another_merged_pull_request_keeps_the_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: dict[str, object]
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "g1", "app-9")
    _github(repo, monkeypatch, json.dumps([_merged(repo, **changed)]))

    found = _ask_github(repo)

    assert found.action == "keep" and found.reason
    assert path.exists() and _has_branch(repo, "harness/g1")


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        ("", 1),
        ("[]", 1),
        ("", 0),
        ("no json", 0),
        ("{}", 0),
        ("[7]", 0),
        (OSError("no gh"), 0),
        (subprocess.TimeoutExpired("gh", 30), 0),
    ],
)
def test_no_clear_answer_of_github_keeps_the_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str | Exception, code: int
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "g1", "app-9")
    _github(repo, monkeypatch, answer, code)

    found = _ask_github(repo)

    assert found.action == "keep" and "GitHub" in found.reason
    assert "basicly worktree cleanup g1 --force" in found.reason
    assert path.exists() and _has_branch(repo, "harness/g1")


def test_a_dirty_lane_with_a_merged_pull_request_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "g1", "app-9")
    (path / "notes.txt").write_text("keep\n", encoding="utf-8")
    _github(repo, monkeypatch, json.dumps([_merged(repo)]))

    found = _ask_github(repo)

    assert found.action == "keep" and "not clean" in found.reason
    assert (path / "notes.txt").exists() and _has_branch(repo, "harness/g1")


def test_a_closed_lane_without_a_pull_request_is_bundled_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "g1", "app-9")
    _github(repo, monkeypatch, "[]")

    assert _ask_github(repo).action == "bundled and removed"
    assert list((repo.main.parent / "proj.worktrees" / ".bundles").glob("*.bundle"))
