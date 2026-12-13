from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from basicly import claude_settings
from basicly.hooks import claude_hook_specs, load_hook_specs
from basicly.lefthook_config import enabled_hook_specs

REPO = Path(__file__).resolve().parents[1]
CORE = Path(".basicly") / "core"
HOOKS = (CORE / "hooks").as_posix()
BASH = shutil.which("bash")
ALLOWED = {
    "PreToolUse": [
        {"tool_name": "Bash", "tool_input": {"command": "ls"}},
        {"tool_name": "Edit", "tool_input": {"file_path": "notes.md"}},
        {"tool_name": "Agent", "tool_input": {"prompt": "p", "model": "sonnet"}},
    ],
    "PostToolUse": [
        {"tool_name": "Bash", "tool_input": {"command": "ls"}, "tool_response": {"stdout": ""}}
    ],
    "SessionStart": [{"source": "startup"}],
    "UserPromptSubmit": [{"session_id": "s-1", "prompt": "hello"}],
    "PostToolUseFailure": [
        {"session_id": "s-1", "tool_name": "Bash", "tool_input": {"command": "false"}}
    ],
    "Stop": [{"session_id": "s-1"}],
}


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    root = tmp_path / "clone"
    shutil.copytree(REPO / CORE, root / CORE)
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    subprocess.run(["git", "init", "-q", str(root)], check=True, env=env)
    (root / ".basicly-tracker-settings.json").write_text('{"session_brief": true}')
    assert not (root / ".basicly" / "bin").exists()
    return root


def _hooks(root: Path) -> dict:
    specs = enabled_hook_specs(root, claude_hook_specs(load_hook_specs()))
    return claude_settings.merge_agent_hooks({}, specs, HOOKS)["hooks"]


def _run(root: Path, command: str, payload: dict) -> subprocess.CompletedProcess[str]:
    assert BASH is not None
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update({"CLAUDE_PROJECT_DIR": root.as_posix(), "XDG_STATE_HOME": str(root / "state")})
    return subprocess.run(  # nosec B603 - the command comes from the projection under test
        [BASH, "-c", command],
        input=json.dumps({**payload, "cwd": str(root)}),
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


@pytest.mark.skipif(BASH is None, reason="the hook host runs the command with bash")
def test_every_projected_claude_hook_runs_in_a_clone_without_lefthook(clone: Path) -> None:
    hooks = _hooks(clone)
    assert set(hooks) == set(ALLOWED)
    assert "lefthook" not in json.dumps(hooks)

    for event, groups in hooks.items():
        for group in groups:
            for hook in group["hooks"]:
                for payload in ALLOWED[event]:
                    done = _run(clone, hook["command"], payload)
                    assert (event, done.returncode, done.stderr) == (event, 0, ""), payload


@pytest.mark.skipif(BASH is None, reason="the hook host runs the command with bash")
def test_the_first_refused_call_in_a_clone_is_refused_by_the_guard(clone: Path) -> None:
    (pre, *_rest) = _hooks(clone)["PreToolUse"]

    done = _run(
        clone,
        pre["hooks"][0]["command"],
        {"tool_name": "Bash", "tool_input": {"command": "git stash"}},
    )

    assert done.returncode == 2
    assert "discard-guard" in done.stderr
