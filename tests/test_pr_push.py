from __future__ import annotations

import sys
from pathlib import Path

import pytest

from basicly import ci_landing, delivery_pr
from tests.delivery_pr_fixture import CLOCK, Gh, _git, _lane, _repo


def _pre_push(repo: Path, script: str) -> None:
    hook = repo / ".git" / "hooks" / "pre-push"
    hook.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    hook.chmod(0o755)


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell hook")
def test_a_refused_push_shows_git_and_hook_text_without_machine_paths(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    candidate = _lane(repo)
    _pre_push(
        repo,
        "echo 'required lefthook version (9.9.9) is higher than current at "
        "/home/someone/repo/lefthook' >&2\nexit 1",
    )
    gh = Gh(repo)

    with pytest.raises(delivery_pr.PrDeliveryError) as refused:
        delivery_pr.deliver(repo, candidate, "main", gh, CLOCK)

    text = str(refused.value)
    assert text.startswith(f"git push of {candidate.head[:12]} to pr/lane-a/")
    assert "git said:" in text
    assert "required lefthook version (9.9.9) is higher than current" in text
    assert "/home/someone" not in text
    assert not [call for call in gh.calls if call[:2] == ["pr", "create"]]


def _runtime(checkout: Path, version: str) -> None:
    binary = checkout / ".basicly" / "bin" / "lefthook"
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
    binary.chmod(0o755)


@pytest.mark.skipif(sys.platform == "win32", reason="a POSIX shell hook")
@pytest.mark.parametrize(("base", "lane"), [("2.2.2", "2.2.3"), ("2.2.3", "2.2.2")])
def test_the_pr_push_runs_a_hook_runtime_that_meets_the_pushed_pin(
    tmp_path: Path, base: str, lane: str
) -> None:
    repo = _repo(tmp_path)
    first = _lane(repo)
    worktree = tmp_path / "repo.worktrees" / "lane-a"
    _git(repo, "worktree", "add", "-q", str(worktree), "harness/lane-a")
    (worktree / ".basicly" / "lefthook.yml").write_text("min_version: 2.2.3\n", encoding="utf-8")
    _git(worktree, "add", ".basicly/lefthook.yml")
    _git(worktree, "commit", "-q", "-m", "build: raise the lefthook pin")
    head = _git(worktree, "rev-parse", "HEAD")
    candidate = ci_landing.Candidate(first.lane, first.record, first.base, head)
    _runtime(repo, base)
    _runtime(worktree, lane)
    _pre_push(
        repo,
        "grep -q refs/heads/pr/ || exit 0\n"
        '[ "$(.basicly/bin/lefthook version)" = 2.2.3 ] || '
        "{ echo 'required lefthook version (2.2.3) is higher than current' >&2; exit 1; }",
    )

    landed = delivery_pr.deliver(repo, candidate, "main", Gh(repo), CLOCK)

    assert _git(repo, "rev-parse", f"{landed.commit}^2") == head
