from __future__ import annotations

from pathlib import Path

import pytest

from basicly import __version__, hooks, lane_hooks, state, worktree
from tests.test_worktree import _git, _init_repo

STATE = ".basicly/state/install.json"
NEWER, OLDER = "999.0.0", "0.0.1"
EDITED = b"echo written by the installed version\n"
CALLS = b"#!/bin/sh\nlefthook run pre-commit\n"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _init_repo(tmp_path / "repo")
    (root / "lefthook.yml").write_text("output: false\n", encoding="utf-8")
    _git(root, "add", "lefthook.yml")
    _git(root, "commit", "-m", "chore: lefthook")
    monkeypatch.setattr(worktree, "provision_deps", lambda *_a, **_kw: [])
    return root


def _held(repo: Path) -> dict[str, tuple[bytes, int]]:
    return {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in (repo / ".git/hooks").iterdir()
        if path.is_file()
    }


def _launchers(repo: Path) -> list[Path]:
    stages = hooks.hook_stages(hooks.load_hook_specs())
    assert hooks.install_hooks(repo, stages)[0]
    return [repo / ".git/hooks" / stage for stage in stages]


@pytest.mark.parametrize(
    ("installed", "repair"), [(NEWER, "uv tool install --force "), (OLDER, "basicly install")]
)
def test_another_version_leaves_the_launchers_and_names_the_repair(
    repo: Path, capsys: pytest.CaptureFixture[str], installed: str, repair: str
) -> None:
    for launcher in _launchers(repo):
        launcher.write_bytes(launcher.read_bytes() + EDITED)
    state.write_install_state(repo / STATE, installed, {})
    before = _held(repo)

    worktree.create("other", repo_root=repo)

    line = next(line for line in capsys.readouterr().out.splitlines() if "hooks: " in line)
    assert "left as they are; " in line
    assert installed in line and __version__ in line and repair in line
    assert _held(repo) == before

    worktree.cleanup("other", repo_root=repo)

    assert line in capsys.readouterr().out.splitlines()
    assert _held(repo) == before


@pytest.mark.parametrize("installed", [__version__, None], ids=["same", "no-state"])
def test_the_same_version_writes_the_launchers(repo: Path, installed: str | None) -> None:
    launchers = _launchers(repo)
    written = [launcher.read_bytes() for launcher in launchers]
    if installed:
        state.write_install_state(repo / STATE, installed, {})
    for step in (
        lambda: worktree.create("same", repo_root=repo),
        lambda: worktree.cleanup("same", repo_root=repo),
    ):
        for launcher in launchers:
            launcher.write_bytes(launcher.read_bytes() + EDITED)

        step()

        assert [launcher.read_bytes() for launcher in launchers] == written


def test_another_version_names_the_launchers_that_are_not_there(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    state.write_install_state(repo / STATE, NEWER, {})

    worktree.create("bare", repo_root=repo)

    line = next(line for line in capsys.readouterr().out.splitlines() if "hooks: " in line)
    assert "the basicly launcher is not in post-merge, post-commit, pre-commit, " in line
    assert NEWER in line


def test_a_lane_of_a_bare_repository_names_the_version_that_installed_it(
    repo: Path, tmp_path: Path
) -> None:
    state.write_install_state(repo / STATE, NEWER, {})
    _git(repo, "add", "-f", STATE)
    _git(repo, "commit", "-m", "chore: install")
    bare, lane = tmp_path / "home" / ".git", tmp_path / "home" / "lane"
    _git(tmp_path, "clone", "-q", "--bare", str(repo), str(bare))
    _git(bare, "worktree", "add", "-q", "-b", "lane", str(lane))

    note = lane_hooks.left_alone(lane, ["pre-commit"])

    assert note is not None and NEWER in note


def test_a_hook_that_calls_lefthook_stops_create_before_a_lane_exists(repo: Path) -> None:
    hook = repo / ".git/hooks/pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_bytes(CALLS)
    before = _held(repo)

    with pytest.raises(RuntimeError, match=r"no worktree was made: .*pre-commit") as refused:
        worktree.create("held", repo_root=repo)

    assert "\nuv" in str(refused.value) or "\nbasicly" in str(refused.value)
    assert worktree.load_session("held", repo) is None
    assert _held(repo) == before
    assert len(worktree.registered_worktrees(repo)) <= 1


def test_another_version_makes_the_lane_beside_a_hook_that_calls_lefthook(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _launchers(repo)
    (repo / ".git/hooks/pre-commit").write_bytes(CALLS)
    state.write_install_state(repo / STATE, NEWER, {})
    before = _held(repo)

    session = worktree.create("beside", repo_root=repo)

    assert session.path.exists()
    assert _held(repo) == before
    assert "the basicly launcher is not in pre-commit; " in capsys.readouterr().out


def test_a_hook_that_calls_lefthook_does_not_stop_cleanup(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _launchers(repo)
    session = worktree.create("late", repo_root=repo)
    hook = repo / ".git/hooks/pre-commit"
    hook.write_bytes(CALLS)
    capsys.readouterr()

    worktree.cleanup("late", repo_root=repo)

    assert not session.path.exists()
    assert hook.read_bytes() == CALLS
    shown = capsys.readouterr()
    assert "--back-up pre-commit" in shown.out + shown.err
