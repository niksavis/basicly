from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"))
commands = importlib.import_module("guard_commands")


@pytest.mark.parametrize(
    ("command", "kills"),
    [
        ("sleep 1; pgrep -af server", False),
        ("pkill -f margin", True),
        ("pgrep -f margin; pkill -f margin", True),
    ],
)
def test_the_self_match_refusal_says_that_only_pkill_kills(command: str, kills: bool) -> None:
    outcome = commands.pkill_self_match({
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": ".",
    })

    assert outcome is not None
    assert outcome.code == 2
    assert ("kills it" in outcome.err) is kills
    assert ("can list that shell" in outcome.err) is not kills
    assert "'[m]argin'" in outcome.err
