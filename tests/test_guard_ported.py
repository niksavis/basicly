from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from basicly import claude_settings
from basicly.hooks import claude_hook_specs, load_hook_specs
from basicly.lefthook_config import enabled_hook_specs

REPO = Path(__file__).resolve().parents[1]
CORE = Path(".basicly") / "core"
HOOKS = CORE / "hooks"
TOKEN = "gh" + "p_" + "0" * 36


def _env(**extra: str) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(extra)
    return env


def _old(root: Path, script: str, payload: dict, env: dict[str, str]) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, str(root / HOOKS / script)],
        input=json.dumps(payload),
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    return done.returncode, done.stdout


def _new(root: Path, event: str, payload: dict, env: dict[str, str]) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, str(root / HOOKS / "guard.py"), "claude", event],
        input=json.dumps(payload),
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    return done.returncode, done.stdout


def _copy(tmp_path: Path, name: str) -> Path:
    root = tmp_path / name
    shutil.copytree(REPO / CORE, root / CORE)
    subprocess.run(["git", "init", "-q", str(root)], check=True, env=_env())
    return root


def _tight_module() -> str:
    spec = importlib.util.spec_from_file_location("headroom_probe", REPO / ".scripts/headroom.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return next(item.path for item in module.measure(REPO) if module.is_tight(item))


def _consumer_agent_with_a_tier_and_no_model(root: Path) -> str:
    models = CORE / "models" / "model-map.json"
    (root / models).parent.mkdir(parents=True)
    shutil.copyfile(REPO / models, root / models)
    agent = root / ".claude" / "agents" / "scribe.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("---\nname: scribe\ntier: low\n---\n", encoding="utf-8")
    return str(root)


@pytest.mark.parametrize(
    "tool_input",
    [
        {"subagent_type": "scribe", "prompt": "p", "description": "d"},
        {"subagent_type": "tester", "prompt": "p", "description": "d"},
        {"subagent_type": "reviewer", "prompt": "p", "description": "d", "model": "sonnet"},
        {"subagent_type": "tester", "prompt": "p", "description": "d", "model": "opus"},
    ],
)
def test_tier_injection_answers_the_same_through_guard(tmp_path: Path, tool_input: dict) -> None:
    consumer = _consumer_agent_with_a_tier_and_no_model(tmp_path)
    cwd = consumer if tool_input["subagent_type"] == "scribe" else str(REPO)
    payload = {"tool_name": "Agent", "tool_input": tool_input, "cwd": cwd}

    old = _old(REPO, "../kit/tier/claude_tier_hook.py", payload, _env())

    assert _new(REPO, "pre", payload, _env()) == old


def test_tier_injection_refusal_comes_through_guard(tmp_path: Path) -> None:
    consumer = _consumer_agent_with_a_tier_and_no_model(tmp_path)
    payload = {"tool_name": "Agent", "tool_input": {"subagent_type": "scribe"}, "cwd": consumer}

    code, out = _new(REPO, "pre", payload, _env())

    assert code == 0
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize("target", ["tight", "README.md"])
def test_headroom_guard_answers_the_same_through_guard_project(target: str) -> None:
    path = _tight_module() if target == "tight" else target
    payload = {"tool_name": "Edit", "tool_input": {"file_path": str(REPO / path)}}
    env = _env(CLAUDE_PROJECT_DIR=str(REPO))

    old = _old(REPO, "headroom-guard.py", payload, env)

    assert _new(REPO, "project", payload, env) == old
    assert bool(old[1]) == (target == "tight")


def test_tool_usage_counts_the_same_through_guard_post(tmp_path: Path) -> None:
    payloads = [
        {"tool_name": "Bash", "tool_input": {"command": "git status && rg x"}},
        {"tool_name": "Skill", "tool_input": {"skill": "cli-tools"}},
    ]
    old_root, new_root = _copy(tmp_path, "old"), _copy(tmp_path, "new")
    for payload in payloads:
        assert _old(old_root, "tool-usage.py", payload, _env()) == (0, "")
        assert _new(new_root, "post", payload, _env()) == (0, "")

    usage = Path(".basicly/usage/tool-usage.json")
    counted = json.loads((new_root / usage).read_text(encoding="utf-8"))
    assert counted == json.loads((old_root / usage).read_text(encoding="utf-8"))
    assert counted["skill:cli-tools"]["count"] == 1


def test_token_redaction_answers_the_same_through_guard_post() -> None:
    response = {"stdout": f"token {TOKEN}\n", "stderr": "", "interrupted": False}
    payload = {"tool_name": "Bash", "tool_input": {"command": "x"}, "tool_response": response}
    env = _env()

    old = _old(REPO, "token-redaction.py", payload, env)

    assert _new(REPO, "post", payload, env) == old
    assert "[redacted:github-token]" in old[1]


def test_session_brief_saves_the_same_through_guard_prompt(tmp_path: Path) -> None:
    held: list[list[str]] = []
    for name, run in (("old", _old), ("new", _new)):
        root = _copy(tmp_path, name)
        (root / ".basicly-tracker-settings.json").write_text('{"session_brief": true}')
        state = tmp_path / f"state-{name}"
        payload = {"session_id": "s-1", "prompt": "an earlier prompt", "cwd": str(root)}
        env = _env(XDG_STATE_HOME=str(state), BASICLY_SESSION_BRIEF="1")
        where = "session-brief.py" if name == "old" else "prompt"
        assert run(root, where, payload, env) == (0, "")
        held.append(sorted(path.name for path in state.rglob("*") if path.is_file()))

    assert held[0] == held[1]
    assert held[0]


@pytest.mark.parametrize("on", [True, False])
def test_the_prompt_group_runs_session_brief_only_when_it_is_on(tmp_path: Path, on: bool) -> None:
    if on:
        (tmp_path / ".basicly-tracker-settings.json").write_text('{"session_brief": true}')
    specs = enabled_hook_specs(tmp_path, claude_hook_specs(load_hook_specs()))

    hooks = claude_settings.merge_agent_hooks({}, specs, HOOKS.as_posix())["hooks"]

    commands = " ".join(
        hook["command"] for group in hooks.get("UserPromptSubmit", []) for hook in group["hooks"]
    )
    assert '"$g" claude prompt' in commands
    assert ("session-brief" in {spec.id for spec in specs}) is on
    assert "lefthook-runtime.py" not in json.dumps(hooks)
