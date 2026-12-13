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
    spec = importlib.util.spec_from_file_location("basicly_guard_codex_under_test", GUARD)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()


def _fixtures(check_id: str) -> list[dict]:
    return json.loads((HOOKS / "fixtures" / f"{check_id}.json").read_text(encoding="utf-8"))


def _bash(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "."}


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


def _codex(command: str) -> dict:
    return {**_bash(command), **guard.CODEX_FIELDS}


def test_codex_table_maps_write_tools_to_apply_patch_and_drops_tools_codex_lacks() -> None:
    tools = {check.check_id: check.tools for check in guard.CODEX_PRE_CHECKS}

    assert tools["protect-generated"] == ("apply_patch",)
    assert tools["credential-read-guard"] == ("Bash",)
    assert "tier-injection" not in tools
    assert set(tools) == {
        check.check_id
        for check in guard.PRE_CHECKS
        if {"Bash", "Edit", "Write", "NotebookEdit"} & set(check.tools)
        and check.check_id not in guard.CLAUDE_ONLY
    }


def test_codex_pre_refuses_with_exit_2_and_the_reason_on_stderr() -> None:
    result = _run(
        [str(GUARD), "codex", "pre"],
        _codex(_fixtures("discard-guard")[0]["payload"]["tool_input"]["command"]),
    )

    assert result.returncode == 2
    assert "discard-guard" in result.stderr
    assert result.stdout == ""


def test_codex_pre_lets_a_plain_command_through() -> None:
    result = _run([str(GUARD), "codex", "pre"], _codex("ls -la"))

    assert result.returncode == 0
    assert result.stderr == ""


def test_codex_reply_always_gives_codex_a_reason() -> None:
    reply = guard.codex_reply(guard.Outcome(2, '{"decision": "x"}', ""))

    assert reply == guard.Outcome(2, "", guard.CODEX_REFUSED)


def test_codex_fixtures_replay_every_refusal_in_the_codex_format() -> None:
    result = _run([str(GUARD), "--fixtures", "codex"], "")

    assert result.returncode == 0, result.stdout
    assert "a refusal is exit 2 with the reason on stderr" in result.stdout
    assert "replays no Codex fixture" not in result.stdout


def test_codex_fixtures_fail_when_a_check_has_no_codex_fixture(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        guard,
        "load_fixtures",
        lambda check_id: [] if check_id in {"codex", "protect-generated"} else _fixtures(check_id),
    )

    assert guard.replay_codex() == 1
    assert "protect-generated replays no Codex fixture" in capsys.readouterr().out


def test_codex_fixtures_fail_when_a_refusal_is_let_through(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(guard, "codex_reply", lambda _outcome: guard.Outcome(0, "", ""))

    assert guard.replay_codex() == 1
    assert "expected block, got exit 0" in capsys.readouterr().out
