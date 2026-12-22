from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
GUARD = HOOKS / "guard.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_copilot_under_test", GUARD)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()


def _run(argv: list[str], payload: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", *argv],
        input=payload if isinstance(payload, str) else json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=HOOKS.parents[2],
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        check=False,
    )


def _copilot(tool: str, args: dict, *, as_text: bool = True) -> dict:
    held = json.dumps(args) if as_text else args
    return {"sessionId": "s", "timestamp": 0, "cwd": ".", "toolName": tool, "toolArgs": held}


def test_copilot_table_runs_powershell_only_through_the_checks_that_read_it() -> None:
    tools = {check.check_id: check.tools for check in guard.COPILOT_PRE_CHECKS}

    assert tools["credential-read-guard"] == ("Bash", "PowerShell", "Read", "Grep")
    assert tools["local-test-guard"] == ("Bash", "PowerShell")
    assert tools["pipe-status-guard"] == ("Bash",)
    assert tools["protect-generated"] == ("Edit", "Write")
    assert "tier-injection" not in tools


def test_a_copilot_payload_becomes_the_shape_the_checks_read() -> None:
    edit = guard.guard_copilot.claude_payload(_copilot("edit", {"path": "AGENTS.md"}))
    view = guard.guard_copilot.claude_payload(
        _copilot("str_replace_editor", {"command": "view", "path": "x"}, as_text=False)
    )

    assert edit["tool_name"] == "Edit"
    assert edit["tool_input"]["file_path"] == "AGENTS.md"
    assert view["tool_name"] == "Read"
    assert "command" not in view["tool_input"]


def test_copilot_pre_denies_with_one_decision_object_and_exit_0(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    result = _run([str(GUARD), "copilot", "pre"], _copilot("bash", {"command": "uv run pytest"}))

    assert result.returncode == 0
    decision = json.loads(result.stdout)
    assert decision["permissionDecision"] == "deny"
    assert "local-test-guard" in decision["permissionDecisionReason"]


def test_two_refusals_on_one_call_share_one_decision_object() -> None:
    command = 'make check | tail -5; echo $?; X="a b"; for f in $X; do echo $f; done'
    result = _run([str(GUARD), "copilot", "pre"], _copilot("bash", {"command": command}))

    reason = json.loads(result.stdout)["permissionDecisionReason"]
    assert "pipe-status-guard" in reason
    assert "unsplit-loop-guard" in reason


def test_copilot_pre_prints_nothing_for_an_allowed_call_or_a_broken_payload() -> None:
    allowed = _run([str(GUARD), "copilot", "pre"], _copilot("bash", {"command": "ls -la"}))
    broken = _run([str(GUARD), "copilot", "pre"], "not json")

    assert (allowed.returncode, allowed.stdout) == (0, "")
    assert (broken.returncode, broken.stdout) == (0, "")


def test_copilot_fixtures_replay_every_refusal_in_the_copilot_format() -> None:
    result = _run([str(GUARD), "--fixtures", "copilot"], "")

    assert result.returncode == 0, result.stdout
    assert "one permissionDecision deny object" in result.stdout
    assert "replays no Copilot fixture" not in result.stdout


def test_copilot_fixtures_fail_when_a_refusal_is_let_through(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(guard, "copilot_pre", lambda _payload: guard.Outcome(0, "", ""))

    assert guard.replay_copilot() == 1
    assert "expected block" in capsys.readouterr().out


def test_copilot_fixtures_fail_when_a_check_has_no_copilot_fixture(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = guard.load_fixtures
    monkeypatch.setattr(
        guard,
        "load_fixtures",
        lambda check_id: [] if check_id in {"copilot", "rg-replace-guard"} else real(check_id),
    )

    assert guard.replay_copilot() == 1
    assert "rg-replace-guard replays no Copilot fixture" in capsys.readouterr().out
