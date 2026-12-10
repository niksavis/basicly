from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from basicly import runner

SCRIPTS = Path(__file__).resolve().parents[1] / ".scripts"


def load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with pytest.MonkeyPatch.context() as paths:
        paths.syspath_prepend(str(SCRIPTS))
        spec.loader.exec_module(module)
    return module


value = load("harness_trial_value")
MODES = frozenset({"plain", "gates-only", "full-basicly"})


@pytest.mark.parametrize(
    "modes",
    [
        {"p": "plain", "o": "full-basicly", "n": "full-basicly", "b": "full-basicly"},
        {"p": "plain", "g": "gates-only", "f": "full-basicly"},
    ],
)
def test_a_value_comparison_takes_a_plain_arm_and_any_installed_arms(modes: dict[str, str]) -> None:
    value.check_value_modes(modes, MODES)


@pytest.mark.parametrize(
    "modes",
    [{"o": "full-basicly", "n": "full-basicly"}, {"p": "plain", "g": "guidance"}, {"p": "plain"}],
)
def test_a_value_comparison_refuses_no_plain_arm_or_a_guidance_arm(modes: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="requires a plain arm, an installed arm"):
        value.check_value_modes(modes, MODES)


@pytest.mark.parametrize(
    "arguments",
    [
        ["--permission-mode", "default"],
        ["--allowed-tools", "Bash"],
        ["--settings", "{}"],
        ["--dangerously-skip-permissions"],
    ],
)
def test_value_arms_refuse_permission_flags_and_settings(arguments: list[str]) -> None:
    with pytest.raises(ValueError, match="evaluator sets them"):
        value.value_controls({"mode": "full-basicly"}, arguments)


def test_value_arm_settings_accept_only_plugin_switches() -> None:
    with pytest.raises(ValueError, match="enabledPlugins"):
        value.value_controls({"mode": "plain", "settings": {"permissions": {}}}, [])
    controls = value.value_controls(
        {"mode": "plain", "settings": {"enabledPlugins": {"x@y": False}}}, ["--strict-mcp-config"]
    )
    assert controls == {"settings": {"enabledPlugins": {"x@y": False}}, "skill_tool": True}


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ([], True),
        (["--tools", "default"], True),
        (["--tools", "Bash"], False),
        (["--tools=Bash,Skill"], True),
    ],
)
def test_the_skill_tool_follows_the_tools_flag(arguments: list[str], expected: bool) -> None:
    assert value.skill_tool(arguments) is expected


def test_a_wheel_is_recorded_by_digest_and_refused_for_plain(tmp_path: Path) -> None:
    wheel = tmp_path / "basicly-0-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    controls = value.value_controls({"mode": "full-basicly", "wheel": str(wheel)}, [])
    assert controls["wheel"] == str(wheel.resolve())
    assert controls["wheel_sha256"] == hashlib.sha256(b"wheel").hexdigest()
    with pytest.raises(ValueError, match="plain arm cannot install"):
        value.value_controls({"mode": "plain", "wheel": str(wheel)}, [])
    with pytest.raises(ValueError, match="existing wheel"):
        value.value_controls({"mode": "full-basicly", "wheel": str(tmp_path / "x.whl")}, [])
    with pytest.raises(ValueError, match="guidance arms"):
        value.value_controls({"wheel": str(wheel)}, [])


def test_each_installed_arm_binds_its_own_wheel() -> None:
    case = {"id": "c", "harness_setup": [["uvx", "--from", "{arm_wheel}", "basicly"]]}
    modes = {"p": "plain", "o": "full-basicly", "n": "full-basicly"}
    controls: dict[str, dict[str, Any]] = {"p": {}, "o": {"wheel": "/o.whl"}, "n": {}}
    with pytest.raises(ValueError, match="needs an arm wheel for: n"):
        value.require_arm_wheels([case], modes, controls)
    controls["n"] = {"wheel": "/n.whl"}
    value.require_arm_wheels([case], modes, controls)
    assert value.bind_arm_wheel(case, controls["o"])["harness_setup"][0][2] == "/o.whl"
    assert value.bind_arm_wheel(case, controls["p"]) is case


def test_an_arm_bound_case_binds_the_wheel_in_its_task_and_checks() -> None:
    case = {
        "id": "c",
        "modes": ["full-basicly"],
        "prompt": "use {arm_wheel}",
        "harness_setup": [["uvx", "--from", "{arm_wheel}", "basicly"]],
        "check": ["uvx", "--from", "{arm_wheel}", "basicly", "check"],
        "hidden_checks": [["probe", "{arm_wheel}"]],
    }
    bound = value.bind_arm_wheel(case, {"wheel": "/o.whl"})
    assert bound["prompt"] == "use /o.whl"
    assert bound["check"][2] == "/o.whl"
    assert bound["hidden_checks"][0][1] == "/o.whl"
    assert not value.case_runs(case, "plain")
    assert value.case_runs(case, "full-basicly")
    modes = {"p": "plain", "o": "full-basicly"}
    controls: dict[str, dict[str, Any]] = {"p": {}, "o": {"wheel": "/o.whl"}}
    value.require_arm_wheels([case], modes, controls)
    unbounded = {name: field for name, field in case.items() if name != "modes"}
    with pytest.raises(ValueError, match="binds the arm wheel outside its harness setup"):
        value.require_arm_wheels([unbounded], modes, controls)


def test_hidden_checks_score_apart_from_the_outcome(tmp_path: Path) -> None:
    runner_module = load("harness_trial_runner")
    commands = [
        [sys.executable, "-c", "pass"],
        [sys.executable, "-c", "raise AssertionError('hidden')"],
    ]
    score = value.hidden_score(runner_module.grade, tmp_path, commands, 60)
    assert (score["passed"], score["total"], score["outcomes"]) == (1, 2, ["passed", "failed"])
    assert "hidden" in score["stderr"][1]


@pytest.mark.parametrize("mode", ["plain", "full-basicly"])
def test_claude_settings_merge_plugins_and_exclude_user_instructions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    claude = load("harness_trial_claude")
    configured = claude.configure(
        runner.RunnerSpec("claude", command=("claude",)), mode, {"enabledPlugins": {"x@y": False}}
    )
    settings = json.loads(configured.command[configured.command.index("--settings") + 1])
    assert settings["enabledPlugins"] == {"x@y": False}
    assert settings["autoMemoryEnabled"] is False
    expected = (
        ["**"]
        if mode == "plain"
        else [str(tmp_path / "config/CLAUDE.md"), str(tmp_path / "config/rules/**")]
    )
    assert settings["claudeMdExcludes"] == expected
