from __future__ import annotations

import importlib.util
import json
import os
import subprocess  # nosec B603
import sys
from pathlib import Path
from typing import Any

import pytest

HOOKS = Path(__file__).resolve().parents[2] / ".basicly" / "core" / "hooks"
GUARD = HOOKS / "guard.py"
REDACTION = HOOKS / "token-redaction.py"
HOME = "/home/agent"
STORES = [
    ".copilot/config.json",
    ".config/gh/hosts.yml",
    ".claude/.credentials.json",
    ".codex/auth.json",
]
FORMS = ["~/", "$HOME/", "${HOME}/", HOME + "/"]
TOKEN = "gho_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _paths() -> Any:
    sys.path.insert(0, str(HOOKS))
    return _load(HOOKS / "guard_paths.py", "guard_paths")


def _run(
    script: Path, payload: object, home: str = HOME, agent: str = "claude"
) -> subprocess.CompletedProcess[str]:
    shown = [str(script), agent, "pre"] if script == GUARD else [str(script)]
    return subprocess.run(  # nosec B603
        [sys.executable, *shown],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env={**os.environ, "HOME": home},
        check=False,
    )


@pytest.mark.parametrize("store", STORES)
@pytest.mark.parametrize("form", FORMS)
def test_a_shell_read_of_a_credential_store_is_refused_in_every_home_form(
    store: str, form: str
) -> None:
    path = form + store
    for command in (f"cat {path}", f"jq . < {path}", f"cd /tmp && head -5 {path} | tail -1"):
        found = _paths().cr_reading(command, HOME)
        assert [entry[1] for entry in found] == [store], command


@pytest.mark.parametrize(
    "command",
    [
        "ls -l ~/.copilot/config.json",
        "stat ~/.codex/auth.json",
        "test -f ~/.config/gh/hosts.yml",
        "[ -f ~/.claude/.credentials.json ]",
        "gh auth status",
        "cat ~/.copilot/settings.json",
    ],
)
def test_a_command_that_only_names_a_store_or_reads_another_file_passes(command: str) -> None:
    assert _paths().cr_reading(command, HOME) == []


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Bash", {"command": "cat ~/.copilot/config.json"}),
        ("Read", {"file_path": HOME + "/.copilot/config.json"}),
        ("Grep", {"pattern": "Token", "path": "~/.copilot/config.json"}),
    ],
)
def test_each_claude_tool_is_refused_with_exit_2_and_the_store_named(
    tool: str, tool_input: dict[str, str]
) -> None:
    done = _run(GUARD, {"tool_name": tool, "tool_input": tool_input})
    assert done.returncode == 2
    assert "~/.copilot/config.json" in done.stderr
    assert "gh auth status" in done.stderr
    assert "jq" not in done.stderr
    assert HOME not in done.stderr


@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Read", {"file_path": HOME + "/project/README.md"}),
        ("Grep", {"pattern": "def", "path": "src"}),
        ("Bash", {"command": "ls ~/.codex"}),
    ],
)
def test_other_paths_pass_each_tool(tool: str, tool_input: dict[str, str]) -> None:
    done = _run(GUARD, {"tool_name": tool, "tool_input": tool_input})
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize(
    ("path", "store"),
    [
        ("~/.copilot", ".copilot/config.json"),
        (HOME + "/.config/gh/", ".config/gh/hosts.yml"),
        ("$HOME/.claude", ".claude/.credentials.json"),
        (HOME, ".copilot/config.json"),
    ],
)
def test_a_grep_of_a_folder_that_holds_a_store_is_refused(path: str, store: str) -> None:
    tool_input = {"pattern": "gho_", "path": path, "glob": "*.json"}
    done = _run(GUARD, {"tool_name": "Grep", "tool_input": tool_input})
    assert done.returncode == 2
    assert f"~/{store}" in done.stderr


def test_a_grep_of_a_folder_beside_the_stores_passes() -> None:
    tool_input = {"pattern": "name", "path": "~/.claude/skills"}
    done = _run(GUARD, {"tool_name": "Grep", "tool_input": tool_input})
    assert done.returncode == 0, done.stderr


def test_a_copilot_shell_read_is_denied_in_its_own_protocol() -> None:
    payload = {"toolName": "bash", "toolArgs": json.dumps({"command": "cat ~/.codex/auth.json"})}
    done = _run(GUARD, payload, agent="copilot")
    assert done.returncode == 0
    assert json.loads(done.stdout)["permissionDecision"] == "deny"


def test_bash_output_with_a_github_token_is_redacted_and_keeps_its_shape() -> None:
    response = {
        "stdout": f'{{"copilotTokens": "{TOKEN}"}}',
        "stderr": f"token {TOKEN}",
        "interrupted": False,
        "isImage": False,
    }
    done = _run(REDACTION, {"tool_name": "Bash", "tool_response": response})
    assert done.returncode == 0
    output = json.loads(done.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PostToolUse"
    shown = output["updatedToolOutput"]
    assert set(shown) == set(response)
    assert TOKEN not in shown["stdout"] + shown["stderr"]
    assert shown["stdout"] == '{"copilotTokens": "[redacted:github-token]"}'
    assert shown["interrupted"] is False


def test_bash_output_without_a_token_passes_unchanged() -> None:
    response = {"stdout": "ok", "stderr": "", "interrupted": False, "isImage": False}
    done = _run(REDACTION, {"tool_name": "Bash", "tool_response": response})
    assert done.returncode == 0
    assert done.stdout == ""
