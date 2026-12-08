from __future__ import annotations

import importlib.util
import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

from tests import kit_modules

COUNT = (
    "import sys; from pathlib import Path; p = Path(sys.argv[1]); "
    "p.write_text(str(int(p.read_text() or 0) + 1) if p.exists() else '1'); "
    "sys.exit(int(sys.argv[2]))"
)


def _runner():
    path = Path(__file__).resolve().parents[2] / ".basicly" / "core" / "hooks" / "check_runner.py"
    spec = importlib.util.spec_from_file_location("check_runner_reuse_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)  # nosec B603 B607


def _pre_push(repo: Path, monkeypatch: pytest.MonkeyPatch):
    path = Path(__file__).resolve().parents[2] / ".basicly" / "core" / "hooks" / "pre-push.py"
    hook = kit_modules.load(path, "pre_push_reuse_test")
    monkeypatch.setattr(hook, "project_root", lambda: repo)
    return hook


def _commit(repo: Path, value: int) -> str:
    (repo / "app.py").write_text(f"VALUE = {value}\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "c")
    clean = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    done = subprocess.run(  # nosec B603 B607
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        env=clean,
    )
    return done.stdout.strip()


def _push(hook, monkeypatch: pytest.MonkeyPatch, local: str, remote: str) -> int:
    monkeypatch.setenv("BASICLY_PUSH_REFS", f"refs/heads/main {local} refs/heads/main {remote}\n")
    return hook.main()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    (root / ".gitignore").write_text(".basicly/usage/\n", encoding="utf-8")
    (root / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(root, "add", "-A")
    monkeypatch.chdir(root)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("BASICLY_SNAPSHOT_TREE", "any")
    return root


def _configure(repo: Path, counter: Path, code: int = 0, inputs: str = "") -> None:
    command = [sys.executable, "-c", COUNT, str(counter), str(code)]
    scope = f"inputs = {json.dumps([inputs])}\n" if inputs else ""
    (repo / "basicly.toml").write_text(
        f'[[verify.checks]]\nname = "counted"\ncommand = {json.dumps(command)}\nmodes = ["fast"]\n'
        + scope,
        encoding="utf-8",
    )
    _git(repo, "add", "basicly.toml")


def _runs(counter: Path) -> int:
    return int(counter.read_text()) if counter.exists() else 0


def test_a_check_that_passed_for_this_tree_is_not_run_again(repo: Path, tmp_path: Path) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter)

    assert _runner().run_checks(repo, "fast") == 0
    assert _runner().run_checks(repo, "fast") == 0

    assert _runs(counter) == 1


def test_a_changed_tree_runs_the_check_again(repo: Path, tmp_path: Path) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter)
    assert _runner().run_checks(repo, "fast") == 0

    (repo / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(repo, "add", "app.py")
    assert _runner().run_checks(repo, "fast") == 0

    assert _runs(counter) == 2


def test_a_failed_check_is_never_reused(repo: Path, tmp_path: Path) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter, code=3)

    assert _runner().run_checks(repo, "fast") == 1
    assert _runner().run_checks(repo, "fast") == 1

    assert _runs(counter) == 2


def test_an_untracked_file_prevents_recording_a_pass(repo: Path, tmp_path: Path) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter)
    (repo / "draft.py").write_text("UNSTAGED = 1\n", encoding="utf-8")

    assert _runner().run_checks(repo, "fast") == 0
    assert _runner().run_checks(repo, "fast") == 0

    assert _runs(counter) == 2


@pytest.mark.parametrize("unset", ["outside a hook snapshot", "in CI"])
def test_reuse_is_off_outside_a_local_hook_snapshot(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unset: str
) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter)
    if unset == "in CI":
        monkeypatch.setenv("CI", "true")
    else:
        monkeypatch.delenv("BASICLY_SNAPSHOT_TREE")

    assert _runner().run_checks(repo, "fast") == 0
    assert _runner().run_checks(repo, "fast") == 0

    assert _runs(counter) == 2


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs a privilege on Windows")
def test_the_environment_links_of_a_hook_snapshot_do_not_block_reuse(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter)
    (repo / ".gitignore").write_text(".basicly/usage/\n.venv/\n", encoding="utf-8")
    _git(repo, "add", ".gitignore")
    (repo / ".venv").symlink_to(tmp_path, target_is_directory=True)
    monkeypatch.setenv("BASICLY_SNAPSHOT_LINKS", ".venv\n.basicly/usage")

    assert _runner().run_checks(repo, "fast") == 0
    assert _runner().run_checks(repo, "fast") == 0

    assert _runs(counter) == 1


def test_a_check_is_reused_while_its_declared_inputs_are_unchanged(
    repo: Path, tmp_path: Path
) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter, inputs="*.py")
    assert _runner().run_checks(repo, "fast") == 0

    (repo / "notes.txt").write_text("ledger-like change\n", encoding="utf-8")
    _git(repo, "add", "notes.txt")
    assert _runner().run_checks(repo, "fast") == 0
    assert _runs(counter) == 1

    (repo / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(repo, "add", "app.py")
    assert _runner().run_checks(repo, "fast") == 0
    assert _runs(counter) == 2


@pytest.mark.parametrize("inputs", ["", "*.py"])
def test_a_push_runs_a_check_that_passed_only_before_the_push(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inputs: str
) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter, inputs=inputs)
    first = _commit(repo, 1)
    second = _commit(repo, 2)
    assert _runner().run_checks(repo, "fast", scope_to_diff=True) == 0

    assert _push(_pre_push(repo, monkeypatch), monkeypatch, second, first) == 0

    assert _runs(counter) == 2


def test_a_push_of_the_same_range_reuses_its_own_pass(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter)
    first = _commit(repo, 1)
    second = _commit(repo, 2)
    hook = _pre_push(repo, monkeypatch)

    assert _push(hook, monkeypatch, second, first) == 0
    assert _push(hook, monkeypatch, second, first) == 0

    assert _runs(counter) == 1


def test_a_push_of_another_range_to_the_same_tree_runs_again(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter)
    first = _commit(repo, 1)
    second = _commit(repo, 2)
    third = _commit(repo, 3)
    hook = _pre_push(repo, monkeypatch)

    assert _push(hook, monkeypatch, third, second) == 0
    assert _push(hook, monkeypatch, third, first) == 0

    assert _runs(counter) == 2


def test_a_new_branch_without_a_base_is_never_reused(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = tmp_path / "runs"
    _configure(repo, counter)
    _commit(repo, 1)
    second = _commit(repo, 2)
    hook = _pre_push(repo, monkeypatch)

    assert _push(hook, monkeypatch, second, "0" * 40) == 0
    assert _push(hook, monkeypatch, second, "0" * 40) == 0

    assert _runs(counter) == 2
