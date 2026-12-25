from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from basicly import lane_sweep
from tests.lane_prune_fixture import Repo, git, make_repo
from tests.test_lane_sweep import Ledger, _has_branch, _lane, _one, _sweep


def _ask(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, answer: str | Exception, code: int = 0
) -> lane_sweep.Verdict:
    def reply(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        if isinstance(answer, Exception):
            raise answer
        return subprocess.CompletedProcess(argv, code, answer, "")

    monkeypatch.setattr(lane_sweep, "run", reply)
    asked = _sweep(repo, Ledger(app_9="closed"), merged_heads=lane_sweep.gh_merged_heads)
    return _one(asked, "harness/g1")


def _only_reads(repo: Repo, reason: str) -> None:
    command = reason.rpartition("read it with git ")[2]
    assert "work 0" in git(repo.main, *command.split())
    assert "--force" not in reason and "branch -D" not in reason


@pytest.mark.parametrize("head", ["", "0" * 40, None])
def test_a_merged_pull_request_does_not_prove_a_branch_that_the_base_lacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, head: str | None
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "g1", "app-9")
    last = git(repo.main, "rev-parse", "harness/g1")
    answer = json.dumps([{"headRefOid": last if head == "" else head}])

    found = _ask(repo, monkeypatch, answer)

    assert found.action == "keep"
    assert f"origin/main does not hold its last commit {last[:12]}" in found.reason
    _only_reads(repo, found.reason)
    assert path.exists() and _has_branch(repo, "harness/g1")


def _gh_on_path(folder: Path, monkeypatch: pytest.MonkeyPatch, merged: str) -> None:
    folder.mkdir()
    program = folder / "gh"
    program.write_text(
        f"#!{sys.executable}\nimport sys\nasked = sys.argv\n"
        "base = asked[asked.index('--base') + 1] if '--base' in asked else 'release'\n"
        f"print({merged!r} if base == 'release' else '[]')\n",
        encoding="utf-8",
    )
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


@pytest.mark.skipif(os.name == "nt", reason="Windows starts no script without a suffix")
def test_a_gh_program_that_filters_by_base_does_not_lose_the_lane(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "g1", "app-9")
    merged = json.dumps([{"headRefOid": git(repo.main, "rev-parse", "harness/g1")}])
    _gh_on_path(tmp_path / "bin", monkeypatch, merged)

    asked = _sweep(repo, Ledger(app_9="closed"), merged_heads=lane_sweep.gh_merged_heads)
    found = _one(asked, "harness/g1")

    assert found.action == "keep" and "GitHub lists a merged pull request" in found.reason
    assert path.exists() and _has_branch(repo, "harness/g1")


def test_a_pull_request_that_merged_into_another_branch_keeps_the_lane(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    path = _lane(repo, "g1", "app-9")
    (repo.main / ".git" / "info" / "exclude").write_text("notes.local\n", encoding="utf-8")
    (path / "notes.local").write_text("only copy\n", encoding="utf-8")
    merged = json.dumps([{"headRefOid": git(repo.main, "rev-parse", "harness/g1")}])

    def github(argv: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        base = argv[argv.index("--base") + 1] if "--base" in argv else "release"
        return subprocess.CompletedProcess(argv, 0, merged if base == "release" else "[]", "")

    monkeypatch.setattr(lane_sweep, "run", github)
    asked = _sweep(repo, Ledger(app_9="closed"), merged_heads=lane_sweep.gh_merged_heads)
    found = _one(asked, "harness/g1")

    assert found.action == "keep" and "GitHub lists a merged pull request" in found.reason
    assert _has_branch(repo, "harness/g1")
    assert (path / "notes.local").read_text(encoding="utf-8") == "only copy\n"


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

    found = _ask(repo, monkeypatch, answer, code)

    assert found.action == "keep" and "GitHub gave no clear answer" in found.reason
    _only_reads(repo, found.reason)
    assert path.exists() and _has_branch(repo, "harness/g1")


def test_a_closed_lane_without_a_pull_request_is_bundled_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    _lane(repo, "g1", "app-9")

    assert _ask(repo, monkeypatch, "[]").action == "bundled and removed"
    assert list((repo.main.parent / "proj.worktrees" / ".bundles").glob("*.bundle"))
