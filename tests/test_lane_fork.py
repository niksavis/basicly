from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from basicly import worktree


def _clean_env() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=_clean_env()
    )


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "README.md").write_text("hi\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "init")
    return repo


@pytest.fixture(autouse=True)
def _stub_provisioning(monkeypatch: pytest.MonkeyPatch) -> None:

    monkeypatch.setattr(worktree, "provision_deps", lambda *_a, **_kw: ["deps: stubbed"])
    monkeypatch.setattr(worktree, "install_worktree_hooks", lambda _wt: "hooks: stubbed")


def _rev(repo: Path, ref: str) -> str:
    return subprocess.run(
        ["git", "rev-parse", ref],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
        env=_clean_env(),
    ).stdout.strip()


def _tracked_main(git_repo: Path, tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "--bare", "-b", "main", str(origin))
    _git(git_repo, "remote", "add", "origin", str(origin))
    _git(git_repo, "push", "-u", "origin", "main")
    peer = tmp_path / "peer"
    _git(tmp_path, "clone", str(origin), str(peer))
    _git(peer, "config", "user.name", "Peer")
    _git(peer, "config", "user.email", "peer@example.com")
    _git(peer, "commit", "--allow-empty", "-m", "pushed by a peer")
    _git(peer, "push", "origin", "main")
    _git(git_repo, "commit", "--allow-empty", "-m", "unpushed by another session")
    return peer


def test_create_forks_from_the_fetched_upstream_and_names_local_commits_left_out(
    git_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    peer = _tracked_main(git_repo, tmp_path)
    monkeypatch.chdir(git_repo)

    session = worktree.create("fresh", base="main")

    tip = _rev(peer, "HEAD")
    assert _rev(session.path, "HEAD") == tip
    assert session.base == "main"
    assert tip.startswith(session.base_head)
    printed = capsys.readouterr().out
    assert f"forked from origin/main @ {session.base_head}" in printed
    assert "left out 1 local commit(s) of main that origin/main lacks:" in printed
    assert "unpushed by another session" in printed


def test_create_refuses_by_name_when_the_upstream_fetch_fails(
    git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _tracked_main(git_repo, tmp_path)
    _git(git_repo, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    monkeypatch.chdir(git_repo)

    with pytest.raises(SystemExit, match=r"worktree 'offline' was not created: git fetch origin"):
        worktree.create("offline", base="main")
    assert worktree.load_session("offline", git_repo) is None
