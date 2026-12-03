from __future__ import annotations

import json
import subprocess  # nosec B404
import sys
from pathlib import Path

import pytest

from tests.orch_overseer_fake import hook

PACKAGE = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "kit" / "orch"
BOOM = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "from orch_state import overseer_hook as h\n"
    "def boom(*_a, **_k):\n    raise RuntimeError('unexpected')\n"
    "h.decide = boom\n"
    "raise SystemExit(h.main())"
)


def _run(agent: str, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    event = {
        "hook_event_name": "PreToolUse",
        "agent_type": agent,
        "session_id": "s",
        "cwd": str(tmp_path),
    }
    return subprocess.run(  # nosec B603
        [sys.executable, "-I", "-c", BOOM, str(PACKAGE)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )


def test_an_unexpected_error_refuses_an_overseer_call(tmp_path: Path) -> None:
    done = _run("overseer", tmp_path)

    assert done.returncode == 2
    assert "seat check failed (RuntimeError)" in done.stderr
    assert "orch overseer check" in done.stderr


@pytest.mark.parametrize("agent", ["orchestrator", ""])
def test_an_unexpected_error_outside_an_overseer_call_does_not_block(
    tmp_path: Path, agent: str
) -> None:
    assert _run(agent, tmp_path).returncode != 2


@pytest.mark.parametrize(
    "raw",
    [
        '{"agent_type": "overseer", "hook_event_name": "PreToolUse", "tool_input": "'
        + "x" * 1_000_001,
        '{"agent_type": "overseer", "hook_event_name": "PreToolUse",',
    ],
    ids=["too-large", "not-json"],
)
def test_an_unreadable_overseer_event_is_refused(raw: str) -> None:
    code, text = hook.run(raw, {})

    assert code == hook.BLOCK
    assert "too large or not JSON" in text


def test_an_unreadable_event_of_another_agent_passes() -> None:
    assert hook.run('{"agent_type": "orchestrator",', {}) == (0, "")
