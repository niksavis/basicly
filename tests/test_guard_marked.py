from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"

resource: ModuleType | None
try:
    import resource
except ImportError:
    resource = None

MEMORY = 6_000_000_000
TOTAL_SECONDS = 20
AGENTS = ("claude", "codex", "copilot")
GROWS = {
    "value": "v0=aaaaaaaa; " + "".join(f'v{n + 1}="$v{n}$v{n}"; ' for n in range(28)),
    "folders": "cd a; ls; " * 12_000,
    "stack": "pushd /; ls; " * 12_000,
}
ENDS = {
    "discard": "git reset --hard",
    "force push": "git push --force",
    "credential": "cat ~/.codex/auth.json",
}


def _limit() -> None:
    if resource is not None:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "basicly.toml").write_text(
        '[[verify.checks]]\nname = "e2e"\ncommand = ["make", "e2e"]\n'
        'modes = ["full"]\ntest_run = true\n',
        encoding="utf-8",
    )
    return tmp_path


def _refusal(agent: str, command: str, folder: Path, tool: str = "Bash") -> str:
    if agent == "copilot":
        arguments = json.dumps({"command": command})
        payload = {"toolName": tool.lower(), "toolArgs": arguments}
    else:
        payload = {"tool_name": tool, "tool_input": {"command": command}}
    begin = time.monotonic()
    done = subprocess.run(
        [sys.executable, "-B", str(HOOKS / "guard.py"), agent, "pre"],
        input=json.dumps({**payload, "cwd": str(folder)}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        preexec_fn=_limit if resource else None,
        timeout=TOTAL_SECONDS * 3,
        check=False,
    )
    assert time.monotonic() - begin < TOTAL_SECONDS
    if agent == "copilot":
        assert done.returncode == 0, done.stderr[-300:]
        reply = json.loads(done.stdout) if done.stdout.strip() else {}
        return (
            reply["permissionDecisionReason"] if reply.get("permissionDecision") == "deny" else ""
        )
    assert done.returncode in {0, 2}, done.stderr[-300:]
    return done.stderr if done.returncode == 2 else ""


@pytest.mark.parametrize("agent", AGENTS)
def test_each_agent_gets_the_refusal_of_a_marked_check(agent: str, project: Path) -> None:
    text = _refusal(agent, "git status; make e2e -j8", project)

    assert "the check 'e2e' of basicly.toml" in text
    assert "belong to GitHub" in text
    assert _refusal(agent, "make build", project) == ""


@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("end", ENDS.values(), ids=ENDS)
@pytest.mark.parametrize("grow", GROWS.values(), ids=GROWS)
def test_a_marked_check_takes_no_refusal_of_another_check_away(
    agent: str, end: str, grow: str, project: Path
) -> None:
    assert _refusal(agent, grow + end, project) != ""


@pytest.mark.parametrize("grow", GROWS.values(), ids=GROWS)
def test_a_text_that_is_too_large_for_the_marked_checks_passes(grow: str, project: Path) -> None:
    assert _refusal("claude", grow + "make e2e", project) == ""


def test_a_function_that_holds_the_command_is_refused(project: Path) -> None:
    assert "'e2e'" in _refusal("claude", "f() { make e2e; }", project)
