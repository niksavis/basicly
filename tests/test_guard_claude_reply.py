from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / ".basicly" / "core" / "hooks" / "guard.py"
CONTEXT = json.dumps({"hookSpecificOutput": {"additionalContext": "room"}})
TABLES = {"pre": "PRE_CHECKS", "project": "PROJECT_CHECKS"}


@pytest.fixture(scope="module")
def guard() -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_claude_reply", GUARD)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _denied(stdout: str) -> str:
    answer = json.loads(stdout)
    assert set(answer) == {"hookSpecificOutput"}
    decision = answer["hookSpecificOutput"]
    assert decision["hookEventName"] == "PreToolUse"
    assert decision["permissionDecision"] == "deny"
    return decision["permissionDecisionReason"]


def _answer(
    command: str, stdout: int = subprocess.PIPE, stderr: int = subprocess.PIPE
) -> subprocess.CompletedProcess[str]:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "."}
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(GUARD), "claude", "pre"],
        input=json.dumps(payload),
        stdout=stdout,
        stderr=stderr,
        text=True,
        encoding="utf-8",
        check=False,
        cwd=ROOT,
    )


def test_a_refused_command_keeps_exit_2_and_gives_the_reason_in_both_places() -> None:
    done = _answer("rg -rn 'größe' src | head -3 && echo ok")

    assert done.returncode == 2
    assert done.stderr.startswith("pipe-status-guard: refusing")
    assert "rg-replace-guard: refusing" in done.stderr
    assert _denied(done.stdout) == done.stderr


def test_the_script_fix_of_a_masked_status_stands_in_the_first_500_characters() -> None:
    reason = _denied(_answer("make gate | tail -5 && echo ok").stdout)

    assert "r.stdout.split(" in reason[:470]


@pytest.mark.parametrize("lost", [("stdout",), ("stderr",), ("stdout", "stderr")])
def test_a_refusal_keeps_exit_2_when_nobody_reads_its_output(lost: tuple[str, ...]) -> None:
    reader, writer = os.pipe()
    os.close(reader)
    try:
        done = _answer("rg -rn 'x' src", **dict.fromkeys(lost, writer))
    finally:
        os.close(writer)

    assert done.returncode == 2
    if "stderr" not in lost:
        assert "rg-replace-guard: refusing" in done.stderr
    if "stdout" not in lost:
        assert "rg-replace-guard: refusing" in _denied(done.stdout)


def test_an_allowed_command_gets_no_answer() -> None:
    done = _answer("true")

    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


@pytest.mark.parametrize("event", ["pre", "project"])
@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(("", "why\n", "why\n"), id="a reason"),
        pytest.param((CONTEXT, "why\n", "why\n"), id="other output"),
        pytest.param(("not json", "why\n", "why\n"), id="broken output"),
        pytest.param(("", " \n", "guard: refused\n"), id="no reason"),
    ],
)
def test_each_refusal_of_a_call_is_one_deny_object(
    guard: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    event: str,
    answer: tuple[str, str, str],
) -> None:
    out, err, reason = answer
    check = guard.Check("a-guard", ("Edit",), lambda _payload: guard.Outcome(2, out, err))
    monkeypatch.setattr(guard, TABLES[event], (check,))
    monkeypatch.setattr(guard, "read_payload", lambda: {"tool_name": "Edit", "tool_input": {}})
    monkeypatch.setattr(guard, "note_refusal", lambda _payload: None)

    code = guard.main(["claude", event])

    shown = capsys.readouterr()
    assert code == 2
    assert shown.err == reason
    assert _denied(shown.out) == reason


@pytest.mark.parametrize("event", ["pre", "project"])
def test_a_crash_of_a_check_that_refuses_gives_its_reason_in_both_places(
    guard: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    event: str,
) -> None:
    def divide(_payload: dict) -> None:
        raise ZeroDivisionError

    monkeypatch.setattr(guard, TABLES[event], (guard.Check("a-guard", ("Edit",), divide),))
    monkeypatch.setattr(guard, "read_payload", lambda: {"tool_name": "Edit", "tool_input": {}})
    monkeypatch.setattr(guard, "note_refusal", lambda _payload: None)
    monkeypatch.setattr(guard, "record_failure", lambda *_args: None)

    code = guard.main(["claude", event])

    shown = capsys.readouterr()
    assert code == 2
    assert shown.err.startswith("guard: a-guard failed: ZeroDivisionError")
    assert _denied(shown.out) == shown.err
