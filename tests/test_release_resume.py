from __future__ import annotations

from pathlib import Path

import pytest

from basicly import release
from tests.release_history_fixture import git
from tests.release_repo_fixture import seeded


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return seeded(tmp_path)


@pytest.fixture
def no_regen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(release, "_regenerate", lambda _root: None)


def _cut_and_merge(repo: Path) -> str:
    result = release.run_release(
        repo, release.plan_release(repo, "0.6.0", date="2026-07-26"), issue_id="fx-1"
    )
    assert not result.refused
    git(repo, "push", "-q", "origin", "HEAD:refs/heads/main")
    return git(repo, "rev-parse", "HEAD")


def _resume(repo: Path, *, dry_run: bool = False) -> release.ReleaseResult:
    plan = release.plan_release(repo, "0.6.0", date="2026-07-26")
    return release.run_release(repo, plan, issue_id="fx-1", dry_run=dry_run)


@pytest.mark.usefixtures("no_regen")
def test_a_cut_makes_no_tag_and_names_the_command_that_tags_after_the_merge(repo: Path) -> None:
    result = release.run_release(
        repo, release.plan_release(repo, "0.6.0", date="2026-07-26"), issue_id="fx-1"
    )

    assert not result.refused and not result.tagged
    assert git(repo, "tag", "--list", "v0.6.0") == ""
    assert any(
        "after the merge" in step and "basicly release 0.6.0 --issue fx-1" in step
        for step in result.steps
    )


@pytest.mark.usefixtures("no_regen")
def test_a_merged_release_with_no_tag_is_resumed_by_tagging_head_without_a_push(
    repo: Path,
) -> None:
    head = _cut_and_merge(repo)

    result = _resume(repo)

    assert not result.refused and result.tagged
    assert git(repo, "rev-parse", "refs/tags/v0.6.0^{commit}") == head
    assert git(repo, "cat-file", "-t", "v0.6.0") == "tag"
    assert "v0.6.0 (2026-07-26)" in git(repo, "cat-file", "-p", "v0.6.0")
    assert any("git push origin v0.6.0" in step for step in result.steps)
    assert "v0.6.0" not in git(repo, "ls-remote", "--tags", "origin")
    assert git(repo, "rev-parse", "HEAD") == head and git(repo, "status", "--porcelain") == ""


@pytest.mark.usefixtures("no_regen")
def test_a_resume_dry_run_names_the_tag_and_writes_nothing(repo: Path) -> None:
    _cut_and_merge(repo)

    result = _resume(repo, dry_run=True)

    assert not result.refused and not result.tagged
    assert any("tag HEAD" in step and "v0.6.0" in step for step in result.steps)
    assert git(repo, "tag", "--list", "v0.6.0") == ""


@pytest.mark.usefixtures("no_regen")
def test_a_resume_refuses_a_release_that_origin_already_publishes(repo: Path) -> None:
    head = _cut_and_merge(repo)
    git(repo, "tag", "-a", "v0.6.0", "-m", "v0.6.0", head)
    git(repo, "push", "-q", "origin", "refs/tags/v0.6.0")

    result = _resume(repo)

    assert result.refused and not result.tagged
    assert any("v0.6.0 is already published on origin" in r for r in result.refusals)


@pytest.mark.usefixtures("no_regen")
def test_a_resume_names_but_never_deletes_a_local_tag_on_another_commit(repo: Path) -> None:
    head = _cut_and_merge(repo)
    older = git(repo, "rev-parse", "HEAD~1")
    git(repo, "tag", "-a", "v0.6.0", "-m", "v0.6.0", older)

    result = _resume(repo)

    assert result.refused and not result.tagged
    named = [r for r in result.refusals if "git tag -d v0.6.0" in r]
    assert len(named) == 1 and older[:12] in named[0] and head[:12] in named[0]
    assert git(repo, "rev-parse", "refs/tags/v0.6.0^{commit}") == older


@pytest.mark.usefixtures("no_regen")
def test_a_resume_refuses_without_a_replace_command_when_origin_cannot_be_read(
    repo: Path, tmp_path: Path
) -> None:
    _cut_and_merge(repo)
    git(repo, "tag", "-a", "v0.6.0", "-m", "v0.6.0", "HEAD~1")
    git(repo, "remote", "set-url", "origin", str(tmp_path / "missing.git"))

    result = _resume(repo)

    assert result.refused and not result.tagged
    assert any("cannot read the tags of origin" in r for r in result.refusals)
    assert not any("git tag -d" in r for r in result.refusals)


@pytest.mark.usefixtures("no_regen")
def test_a_resume_refuses_a_head_that_origin_main_does_not_hold(repo: Path) -> None:
    release.run_release(
        repo, release.plan_release(repo, "0.6.0", date="2026-07-26"), issue_id="fx-1"
    )

    result = _resume(repo)

    assert result.refused and not result.tagged
    assert any("not on the main branch of origin" in r for r in result.refusals)
    assert git(repo, "tag", "--list", "v0.6.0") == ""
