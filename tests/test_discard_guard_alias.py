from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / ".scripts" / "check_guard_parity.py"

REFUSED = [
    "git -c alias.x=clean x -f",
    "git -c alias.x=clean x -fd",
    "git -c 'alias.x=clean -f' x",
    "git -c 'alias.x=clean -fd' x -x",
    "git -c alias.x='!git clean -f' x",
    "git -c alias.x=reset x --hard",
    "git -c 'alias.p=push --force' p origin main",
    "git -C x -c alias.x=clean x --force",
    "git clean\t-f",
    "git -C x clean\t-f",
    "git -C x clean\t-d\t--force",
    "git clean -fd",
    "git -C x clean -f",
    "git -C x clean -d --force",
    "git clean --force",
    "git clean -xdf",
    "git -C x clean -df",
]
ADMITTED = [
    'git commit -m "clean up" -f',
    "git -c alias.x=clean x -n",
    "git -c alias.x=status x -f",
    "git -c alias.st=status st",
    "git -c user.name=clean commit -m x",
    "git -c alias.x=clean st",
]


@pytest.fixture
def blocks(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(REPO_ROOT)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "basicly.holder")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "")
    spec = importlib.util.spec_from_file_location("check_guard_parity_alias", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    gate: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    guard = gate.load_guard()
    return lambda command: gate.claude_blocks(guard, gate.bash(command))


@pytest.mark.parametrize("command", REFUSED)
def test_a_forced_discard_through_an_alias_or_a_tab_is_refused(blocks, command: str) -> None:
    assert blocks(command)


@pytest.mark.parametrize("command", ADMITTED)
def test_a_command_that_discards_nothing_is_admitted(blocks, command: str) -> None:
    assert not blocks(command)
