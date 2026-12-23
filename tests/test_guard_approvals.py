from __future__ import annotations

import importlib
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
sys.path.insert(0, str(HOOKS))
guard = importlib.import_module("guard")


def _approved(stamp: str, folder: Path):
    command = f"BASICLY_APPROVAL=basicly-abc@{stamp}Z git reset --hard"
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(folder)}
    checks = tuple(check for check in guard.PRE_CHECKS if check.check_id == "discard-guard")
    return guard.evaluate(checks, payload)


@pytest.mark.parametrize(
    "stamp",
    ["2026-13-01T10:00", "2026-02-30T10:00", "2026-01-01T25:00", "2026-01-01T10:61"],
)
def test_an_approval_with_an_impossible_time_refuses(stamp: str, tmp_path: Path) -> None:
    (tmp_path / ".basicly").mkdir()

    outcome = _approved(stamp, tmp_path)

    assert outcome.code == 2
    assert "the check failed" not in outcome.err


def test_the_same_approval_with_a_fresh_time_passes(tmp_path: Path) -> None:
    (tmp_path / ".basicly").mkdir()

    assert _approved(datetime.now(UTC).strftime("%Y-%m-%dT%H:%M"), tmp_path).code == 0
