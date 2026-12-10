from __future__ import annotations

import fnmatch
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / ".scripts" / "check_guard_parity.py"
GUARD = REPO_ROOT / ".basicly" / "core" / "hooks" / "guard.py"


def _gate() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_guard_parity_under_test", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def gate(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.chdir(REPO_ROOT)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "basicly.holder")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "")
    return _gate()


def test_the_gate_fixture_leaves_the_guard_no_held_record_to_read(gate: ModuleType) -> None:
    gate.load_guard()

    planned = sys.modules["guard_tests"].lt_planned_files(REPO_ROOT)

    assert planned == frozenset()


def test_every_refusal_is_refused_by_every_agent_that_has_its_tool(gate: ModuleType) -> None:
    findings, counts, _skipped = gate.parity(gate.load_guard())

    assert findings == []
    assert all(counts[agent] > 0 for agent in gate.AGENTS)


def test_a_check_that_one_agent_drops_is_reported_as_that_agent_allowing(
    gate: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    guard = gate.load_guard()
    kept = tuple(check for check in guard.CODEX_PRE_CHECKS if check.check_id != "discard-guard")
    monkeypatch.setattr(guard, "CODEX_PRE_CHECKS", kept)

    findings, _counts, _skipped = gate.parity(guard)

    assert any("discard-guard" in line and ": codex allow what" in line for line in findings)


def test_a_table_sample_that_no_claude_deny_pattern_matches_is_reported(
    gate: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    guard = gate.load_guard()
    rules = sys.modules["guard_shell"].RULES
    monkeypatch.setitem(rules["force_push"], "claude", ["Bash(git push --mirror*)"])

    findings, _counts, _skipped = gate.parity(guard)

    expected = "guard_rules force_push 'git push -f origin main' matches no Claude deny pattern"
    assert f"guard-parity: {expected}" in findings


def test_guard_refuses_a_credential_read_from_the_claude_powershell_tool(tmp_path: Path) -> None:
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "PowerShell",
        "tool_input": {"command": "Get-Content ~/.codex/auth.json", "description": "read"},
        "cwd": str(tmp_path),
    }

    run = subprocess.run(
        [sys.executable, str(GUARD), "claude", "pre"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )

    assert run.returncode == 2
    assert "credential-read-guard: refusing" in run.stderr


ADMITTED_LANE_LINES = [
    "git -C ../repo.worktrees/x-falsify-clean log -1 --format=%s",
    "git -C ../repo.worktrees/x-clean merge --ff-only origin/main",
    "git show 'abc:.basicly/core/clean-room/falsify-first.json'",
    "git log --oneline harness/x-falsify-clean --diff-filter=A",
]
REFUSED_CLEAN_LINES = [
    "git clean -fd",
    "git -C x clean -f",
    "git -C x clean -d --force",
    "git clean --force",
    "git clean -xdf",
    "git -C x clean -df",
]


def _claude_globs() -> list[str]:
    rules = sys.modules["guard_shell"].RULES
    return [
        pattern[5:-1]
        for family in rules.values()
        if isinstance(family, dict)
        for pattern in family.get("claude", [])
        if pattern.startswith("Bash(")
    ]


@pytest.mark.parametrize("command", ADMITTED_LANE_LINES)
def test_a_git_line_that_holds_the_word_only_in_a_path_matches_no_claude_deny_pattern(
    gate: ModuleType, command: str
) -> None:
    gate.load_guard()

    matched = [glob for glob in _claude_globs() if fnmatch.fnmatchcase(command, glob)]

    assert matched == []


@pytest.mark.parametrize("command", REFUSED_CLEAN_LINES)
def test_a_git_clean_with_a_force_flag_is_refused_by_a_claude_deny_pattern_and_the_hook(
    gate: ModuleType, command: str
) -> None:
    guard = gate.load_guard()

    matched = [glob for glob in _claude_globs() if fnmatch.fnmatchcase(command, glob)]

    assert matched != []
    assert gate.claude_blocks(guard, gate.bash(command))
