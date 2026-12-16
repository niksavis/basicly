from __future__ import annotations

import json
from pathlib import Path

import pytest

from basicly import gh_cli, release
from basicly.consumer_proof import NIGHTLY
from tests.release_history_fixture import git
from tests.release_repo_fixture import seeded


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(release, "_regenerate", lambda _root: None)
    root = seeded(tmp_path)
    workflow = root / NIGHTLY
    workflow.parent.mkdir(parents=True, exist_ok=True)
    workflow.write_text("name: consumer-proof\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "ci: prove the consumers")
    git(root, "push", "-q", "origin", "HEAD:refs/heads/main")
    return root


def _answer(monkeypatch: pytest.MonkeyPatch, runs: str | None) -> None:
    def run(argv: list[str]) -> str | None:
        return runs if argv[0] == "run" else "[]"

    monkeypatch.setattr(gh_cli, "run", run)


def _runs(*commits: str) -> str:
    return json.dumps([{"headSha": commit} for commit in commits])


def _release(repo: Path, *, dry_run: bool = False) -> release.ReleaseResult:
    plan = release.plan_release(repo, "0.6.0", date="2026-07-26")
    return release.run_release(repo, plan, issue_id="fx-1", dry_run=dry_run)


def _cut_and_merge(repo: Path) -> tuple[str, str, str]:
    before = git(repo, "rev-parse", "HEAD")
    git(repo, "switch", "-q", "-c", "release-v0.6.0")
    assert not _release(repo).refused
    cut = git(repo, "rev-parse", "HEAD")
    git(repo, "switch", "-q", "-c", "merged", before)
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge the release", cut)
    git(repo, "push", "-q", "origin", "HEAD:refs/heads/main")
    return before, cut, git(repo, "rev-parse", "HEAD")


def _no_tag(repo: Path, result: release.ReleaseResult) -> str:
    assert result.refused and not result.tagged
    assert git(repo, "tag", "--list", "v0.6.0") == ""
    return " ".join(result.refusals)


def test_a_proof_of_the_commit_before_the_release_commit_does_not_allow_the_tag(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answer(monkeypatch, "[]")
    before, _, _ = _cut_and_merge(repo)
    _answer(monkeypatch, _runs(before))

    text = _no_tag(repo, _release(repo))

    assert before[:12] in text and "gh workflow run consumer-proof.yml --ref main" in text
    assert "git push origin HEAD:refs/heads/release-v0.6.0" in text


@pytest.mark.parametrize("tested", ["release branch", "merge commit"])
def test_a_proof_of_the_same_files_allows_the_tag(
    repo: Path, monkeypatch: pytest.MonkeyPatch, tested: str
) -> None:
    _answer(monkeypatch, "[]")
    before, cut, merged = _cut_and_merge(repo)
    _answer(monkeypatch, _runs(before, cut if tested == "release branch" else merged))

    result = _release(repo)

    assert not result.refused and result.tagged
    assert git(repo, "rev-parse", "refs/tags/v0.6.0^{commit}") == merged


@pytest.mark.parametrize("runs", ["[]", None, "not json", "{}", '[{"headSha": null}]'])
def test_no_readable_proof_refuses_the_tag(
    repo: Path, monkeypatch: pytest.MonkeyPatch, runs: str | None
) -> None:
    _answer(monkeypatch, "[]")
    _cut_and_merge(repo)
    _answer(monkeypatch, runs)

    assert "consumer proof" in _no_tag(repo, _release(repo))


def test_a_proof_of_a_commit_that_this_clone_does_not_hold_refuses_the_tag(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answer(monkeypatch, "[]")
    _cut_and_merge(repo)
    _answer(monkeypatch, _runs("0" * 39 + "1"))

    assert "no green consumer proof" in _no_tag(repo, _release(repo))


def test_the_cut_needs_no_proof_because_its_commit_does_not_exist_yet(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answer(monkeypatch, "[]")

    assert not _release(repo, dry_run=True).refused
