from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import ModuleType

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"


def _load(name: str) -> ModuleType:
    sys.path.insert(0, str(HOOKS))
    try:
        return importlib.import_module(name)
    finally:
        sys.path.remove(str(HOOKS))


guard_tests = _load("guard_tests")
read_commands = _load("guard_words").read_commands


def _case(command: str) -> str:
    return guard_tests.lt_refusal(read_commands(command), guard_tests.Place(Path()))[0]


@pytest.mark.parametrize(
    "command",
    [
        "until false; do :; done",
        "stress-ng --cpu 8",
        "timeout 60 stress -c 4",
        "while :; do :; done",
        "while true; do true; done &",
        "for ((;;)); do :; done",
        "for i in 1 2; do (while :; do :; done) & done",
        "yes > /dev/null &",
        "timeout 60 bash -c 'yes > /dev/null' &",
        "for i in 1 2 3 4; do bash -c 'yes > /dev/null' & done",
        "python -c 'while True: pass'",
    ],
)
def test_a_command_that_only_makes_load_is_refused(command: str) -> None:
    assert "artificial load" in _case(command)


@pytest.mark.parametrize(
    "command", ["while sleep 5; do date; done", "yes | head -3", "yes 2>/dev/null"]
)
def test_a_loop_that_waits_or_a_piped_answer_is_allowed(command: str) -> None:
    assert _case(command) == ""
