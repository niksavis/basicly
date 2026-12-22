from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from basicly import codex_hooks
from basicly.hooks import HookSpec


def test_native_guard_matcher_leaves_shell_tools_available_for_runtime_repair() -> None:
    specs = [
        HookSpec("guard", "guard.py", "pretooluse", manager="codex", matcher="apply_patch"),
        HookSpec("orientation", "session.py", "sessionstart", manager="codex", matcher="*"),
    ]
    settings = codex_hooks.merge_hooks({}, specs, ".basicly/core/hooks")
    matcher = settings["hooks"]["PreToolUse"][0]["matcher"]
    assert matcher != "*"
    assert re.fullmatch(matcher, "apply_patch")
    for tool in ("exec_command", "write_stdin", "Bash"):
        assert re.fullmatch(matcher, tool) is None
    assert settings["hooks"]["SessionStart"][0]["matcher"] == "*"


@pytest.mark.parametrize("unrestricted", ["", "*"])
def test_unrestricted_handler_keeps_the_native_event_unrestricted(unrestricted: str) -> None:
    specs = [
        HookSpec("guard", "guard.py", "pretooluse", manager="codex", matcher="apply_patch"),
        HookSpec("all", "all.py", "pretooluse", manager="codex", matcher=unrestricted),
    ]
    settings = codex_hooks.merge_hooks({}, specs, ".basicly/core/hooks")
    assert settings["hooks"]["PreToolUse"][0]["matcher"] == "*"


def test_native_event_runs_each_declared_tool_matcher() -> None:
    specs = [
        HookSpec("guard", "guard.py", "pretooluse", manager="codex", matcher="apply_patch"),
        HookSpec("shell", "shell.py", "pretooluse", manager="codex", matcher="exec_command|Bash"),
        HookSpec("again", "again.py", "pretooluse", manager="codex", matcher="apply_patch"),
    ]
    settings = codex_hooks.merge_hooks({}, specs, ".basicly/core/hooks")
    matcher = settings["hooks"]["PreToolUse"][0]["matcher"]
    assert matcher == "apply_patch|exec_command|Bash"
    for tool in ("apply_patch", "exec_command", "Bash"):
        assert re.fullmatch(matcher, tool)
    assert re.fullmatch(matcher, "write_stdin") is None


def test_windows_command_carries_paths_and_event_without_cmd_shell_metacharacters() -> None:
    spec = HookSpec("guard", "guard.py", "pretooluse", manager="codex")
    settings = codex_hooks.merge_hooks({}, [spec], "agent's config/hooks")
    command = settings["hooks"]["PreToolUse"][0]["hooks"][0]["commandWindows"]
    prefix = "powershell.exe -NoLogo -NoProfile -NonInteractive -EncodedCommand "
    assert command.startswith(prefix)
    payload = command.removeprefix(prefix)
    assert all(character.isalnum() or character in "+/=" for character in payload)
    script = base64.b64decode(payload).decode("utf-16-le")
    assert "agent''s config/hooks/lefthook-runtime.py" in script
    assert '" codex pretooluse' in script
    assert "$start.UseShellExecute = $false" in script
    assert "RedirectStandard" not in script
    assert "$process.WaitForExit(); exit $process.ExitCode" in script


def test_projection_retains_foreign_handlers_in_a_shared_event_group(tmp_path: Path) -> None:
    path = tmp_path / codex_hooks.CONFIG
    path.parent.mkdir()
    foreign = {"type": "command", "command": "consumer-check"}
    old = {"type": "command", "command": ".basicly/core/hooks/lefthook-runtime.py old"}
    current = {"hooks": {"PreToolUse": [{"matcher": "Edit", "hooks": [old, foreign]}]}}
    path.write_text(json.dumps(current), encoding="utf-8")
    specs = [HookSpec("guard", "guard.py", "pretooluse", manager="codex")]
    assert codex_hooks.sync_hooks(tmp_path, specs, ".basicly/core/hooks")
    groups = json.loads(path.read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    assert groups[0] == {"matcher": "Edit", "hooks": [foreign]}
    assert len(groups) == 2
    assert not codex_hooks.sync_hooks(tmp_path, specs, ".basicly/core/hooks")
    assert not codex_hooks.mismatches(tmp_path, specs, ".basicly/core/hooks")
    assert codex_hooks.sync_hooks(tmp_path, [], ".basicly/core/hooks")
    assert json.loads(path.read_text(encoding="utf-8"))["hooks"]["PreToolUse"] == [groups[0]]


def _guard_specs() -> list[HookSpec]:
    return [
        HookSpec(
            "a", "a.py", "pretooluse", manager="codex", matcher="apply_patch", dispatch="guard"
        ),
        HookSpec("b", "b.py", "pretooluse", manager="codex", matcher="Bash", dispatch="guard"),
        HookSpec("s", "s.py", "sessionstart", manager="codex", matcher="*", dispatch="guard"),
    ]


def test_guard_specs_call_guard_py_with_python3_and_py_3_14() -> None:
    settings = codex_hooks.merge_hooks({}, _guard_specs(), ".basicly/core/hooks")
    pre = settings["hooks"]["PreToolUse"][0]
    start = settings["hooks"]["SessionStart"][0]["hooks"][0]

    assert pre["matcher"] == "apply_patch|Bash"
    assert pre["hooks"][0]["command"].startswith('python3 -c "')
    assert pre["hooks"][0]["commandWindows"].startswith('py -3.14 -c "')
    assert pre["hooks"][0]["command"].endswith('".basicly/core/hooks/guard.py" codex pre')
    assert start["command"].endswith('/guard.py" codex start')
    assert "lefthook-runtime.py" not in json.dumps(settings)
    assert "EncodedCommand" not in json.dumps(settings)


def test_the_projected_codex_guard_blocks_a_call_that_it_cannot_check(tmp_path: Path) -> None:
    codex_hooks.sync_hooks(tmp_path, _guard_specs(), ".basicly/core/hooks")
    hooks = json.loads((tmp_path / codex_hooks.CONFIG).read_text(encoding="utf-8"))["hooks"]

    assert [hook.get("onFailure") for hook in hooks["PreToolUse"][0]["hooks"]] == ["block"]
    assert "onFailure" not in hooks["SessionStart"][0]["hooks"][0]


def _launch(cwd: Path, stage: str, prelude: str = "") -> subprocess.CompletedProcess[str]:
    argv = ["-c", prelude + codex_hooks.LAUNCHER, ".basicly/core/hooks/guard.py", "codex", stage]
    return subprocess.run(
        [sys.executable, *argv], cwd=cwd, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize(("stage", "code"), [("pre", 2), ("start", 1)])
@pytest.mark.parametrize(
    ("prelude", "remedy"),
    [
        ("", "run basicly install"),
        ("import sys;sys.version_info=(3,12,1);sys.version='3.12.1 x';", "Python 3.14 or later"),
    ],
)
def test_the_guard_launcher_names_the_remedy_when_it_cannot_start(
    tmp_path: Path, prelude: str, remedy: str, stage: str, code: int
) -> None:
    done = _launch(tmp_path, stage, prelude)

    assert done.returncode == code
    assert remedy in done.stderr
    assert "Traceback" not in done.stderr


def test_guard_launcher_has_no_shell_metacharacters_of_sh_or_cmd() -> None:
    assert not set(codex_hooks.LAUNCHER) & set('"$`\\!%&|<>^')


def test_projection_replaces_the_old_encoded_launcher_and_is_stable(tmp_path: Path) -> None:
    path = tmp_path / codex_hooks.CONFIG
    path.parent.mkdir()
    old = [HookSpec("g", "g.py", "pretooluse", manager="codex", matcher="apply_patch|Bash")]
    path.write_text(json.dumps(codex_hooks.merge_hooks({}, old, ".basicly/core/hooks")), "utf-8")

    assert codex_hooks.sync_hooks(tmp_path, _guard_specs(), ".basicly/core/hooks")
    groups = json.loads(path.read_text(encoding="utf-8"))["hooks"]
    assert [len(groups[event]) for event in ("PreToolUse", "SessionStart")] == [1, 1]
    assert "EncodedCommand" not in path.read_text(encoding="utf-8")
    assert not codex_hooks.sync_hooks(tmp_path, _guard_specs(), ".basicly/core/hooks")
    assert not codex_hooks.mismatches(tmp_path, _guard_specs(), ".basicly/core/hooks")
