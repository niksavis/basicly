from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from basicly import delivery_pr, release, release_delivery, release_resume
from tests.delivery_pr_fixture import CLOCK, RECORD, Gh, _git, _repo

TAG = "v9.9.9"
CUT = release_delivery.Release(TAG, "2026-11-26", RECORD)


def test_a_release_that_merged_without_its_tag_resumes_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    version = repo / release.VERSION_FILE
    version.parent.mkdir(parents=True)
    version.write_text('__version__ = "9.9.9"\n', encoding="utf-8")
    notes = repo / release.CHANGELOG_FILE
    notes.write_text(f"## {TAG} - 2026-11-25\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", f"{release.COMMIT_SUBJECT} ({RECORD})")
    gh = Gh(repo)

    def unreadable_push(argv: list[str]) -> str | None:
        return None if argv[:2] == ["run", "list"] and "push" in argv else gh(argv)

    again = f"to continue, run basicly release 9.9.9 --issue {RECORD}"
    with pytest.raises(delivery_pr.PrDeliveryError, match=again):
        release_delivery.deliver(repo, CUT, gh=unreadable_push, clock=CLOCK)
    assert not _git(repo, "ls-remote", "origin", f"refs/tags/{TAG}")
    (repo / "later.txt").write_text("later\n", encoding="utf-8")
    _git(repo, "add", "later.txt")
    _git(repo, "commit", "-q", "-m", "chore: later")
    _git(repo, "push", "-q", "origin", "main")

    def resume(*, dry_run: bool = False) -> int | None:
        args = argparse.Namespace(issue=RECORD, dry_run=dry_run, autonomous=False)
        plan = release.ReleasePlan("9.9.9", "9.9.9", "2026-11-26", pins=())
        return release_resume.attempt(args, repo, plan, gh=gh, clock=CLOCK)

    assert resume(dry_run=True) == 0
    assert not _git(repo, "ls-remote", "origin", f"refs/tags/{TAG}")
    assert resume() == 0
    assert _git(repo, "rev-parse", f"{TAG}^{{commit}}") == gh.merged
    assert _git(repo, "tag", "--list", TAG, "--format=%(contents:subject)") == f"{TAG} (2026-11-25)"
    published = _git(repo, "ls-remote", "origin", f"refs/tags/{TAG}")
    assert published

    assert resume() == 1
    assert f"{TAG} is already published on origin" in capsys.readouterr().err
    assert _git(repo, "ls-remote", "origin", f"refs/tags/{TAG}") == published
