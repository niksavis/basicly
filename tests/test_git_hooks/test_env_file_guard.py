from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

HOOKS = Path(__file__).resolve().parents[2] / ".basicly" / "core" / "hooks"


def _paths() -> Any:
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location("guard_paths", HOOKS / "guard_paths.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _refusal(command: str, tool: str = "Bash") -> str | None:
    payload = {"tool_name": tool, "tool_input": {"command": command}}
    return _paths().cr_refusal(payload)


DENY_RULE_FORMS = [
    ("Read(.env)", "cat .env"),
    ("Read(.env.*)", "head -3 .env.local"),
    ("Read(**/.env)", "cat sub/.env"),
    ("Read(**/.env.*)", "cat sub/.env.production"),
    ("Read(**/.env.local)", "grep KEY a/b/.env.local"),
    ("Edit(.env)", "echo KEY=1 > .env"),
    ("Edit(.env.*)", "sed -i s/a/b/ .env.local"),
    ("Edit(**/.env)", "printf x | tee sub/.env"),
    ("Edit(**/.env.*)", "cp template sub/.env.test"),
]


@pytest.mark.parametrize(("rule", "command"), DENY_RULE_FORMS)
def test_a_shell_command_on_a_file_a_deny_rule_protects_is_refused(rule: str, command: str) -> None:
    reason = _refusal(command)
    assert reason is not None, rule
    assert ".env" in reason


@pytest.mark.parametrize(
    "command",
    ["echo x >.env", "cd app && cat ./.env | wc -l", "KEY=1 source .env", "cat <.env.local"],
)
def test_a_redirect_a_chain_or_a_prefix_still_reaches_the_env_refusal(command: str) -> None:
    assert _refusal(command) is not None


@pytest.mark.parametrize("command", ["cat .env*", "cat .e?v", "head sub/.env.[lp]*"])
def test_a_glob_that_matches_an_env_file_is_refused(command: str) -> None:
    assert _refusal(command) is not None


@pytest.mark.parametrize("command", ["git show HEAD:.env", "git show main:sub/.env.local"])
def test_a_git_revision_path_to_an_env_file_is_refused(command: str) -> None:
    assert _refusal(command) is not None


@pytest.mark.parametrize("command", ["cat .ENV", "cat sub/.Env.Local"])
def test_an_env_file_name_in_any_case_is_refused(command: str) -> None:
    assert _refusal(command) is not None


@pytest.mark.parametrize("command", ["cat *", "rm *.pyc", "ls .env*", "git show HEAD:README.md"])
def test_a_glob_or_revision_path_that_cannot_reach_an_env_file_is_allowed(command: str) -> None:
    assert _refusal(command) is None


def test_powershell_reading_an_env_file_is_refused() -> None:
    assert _refusal("Get-Content .env", tool="PowerShell") is not None


@pytest.mark.parametrize(
    "command",
    [
        "cat .envrc",
        "cat app.env",
        "ls .env",
        "test -f .env",
        'git commit -m "keep .env files out"',
        "rg -n dotenv src",
    ],
)
def test_a_command_that_only_names_or_resembles_an_env_file_is_allowed(command: str) -> None:
    assert _refusal(command) is None


def test_the_read_tool_is_left_to_its_deny_rules() -> None:
    payload = {"tool_name": "Read", "tool_input": {"file_path": ".env"}}
    assert _paths().cr_refusal(payload) is None
