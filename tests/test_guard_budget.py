from __future__ import annotations

import importlib
import re
import shlex
import sys
import time
from pathlib import Path
from typing import Any

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
sys.path.insert(0, str(HOOKS))
guard = importlib.import_module("guard")

OTHERS = {
    "credential-read-guard": "cat ~/.codex/auth.json",
    "local-test-guard": "uv run pytest",
    "github-delete-guard": "gh api -X DELETE repos/o/r/git/refs/heads/x",
}


def _judge(check_id: str, command: str, tool: str = "Bash"):
    checks = tuple(check for check in guard.PRE_CHECKS if check.check_id == check_id)
    payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": "/nowhere"}
    return guard.evaluate(checks, payload)


@pytest.fixture(autouse=True)
def _no_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guard, "failure_log", lambda _payload: tmp_path / "log")


def _nested_loops(depth: int, text: str) -> str:
    for name in "abcdefgh"[:depth]:
        items = " ".join(f"w{number}" for number in range(32))
        text = f"for {name} in {items}; do acme ${name} bash -c {shlex.quote(text)}; done"
    return text


SLOW = {
    "shells": "bash -c " * 300 + "x",
    "substitutions": "echo " + "$(" * 200 + ")" * 200,
    "prefixes": "sudo env timeout 5 nice " * 200,
    "runners": "acme " + "bash sudo env xargs " * 200,
    "loops": f"for a in {'x ' * 200}; do for b in {'y ' * 200}; do git $a $b; done; done",
    "words": "echo " + "'a b' " * 5000,
    "nested loops": _nested_loops(5, "git status"),
    "doubled array": "a=(${a[@]} ${a[@]} x); " * 32,
    "doubled variables": "a0=xx; " + "".join(f"a{n + 1}=$a{n}$a{n}; " for n in range(40)),
    "open braces": "${" * 40000,
    "open arithmetic": "((" + "a" * 60000,
    "open quote": "echo '" + "git -C " * 5000,
    "open loops": "".join(f"for a{n} in b; do git status; " for n in range(1500)),
    "git words": "acme " + "git " * 20000,
    "pipes": "echo a|" * 20000 + "cat",
    "open cases": "echo $(case a in b) c;; " * 5000,
    "open brackets": ("(" * 400 + "a" * 1500 + "''" + ")" * 400 + "; ") * 12,
}


@pytest.mark.parametrize("text", SLOW.values(), ids=SLOW)
@pytest.mark.parametrize("check_id", ["discard-guard", *OTHERS])
def test_a_slow_text_is_judged_in_bounded_time(check_id: str, text: str) -> None:
    start = time.process_time()

    _judge(check_id, f"git status; {text}")

    assert time.process_time() - start < 5


@pytest.mark.parametrize("text", SLOW.values(), ids=SLOW)
def test_a_discard_before_a_slow_text_is_refused(text: str) -> None:
    assert _judge("discard-guard", f"git reset --hard; {text}").code == 2


def test_a_text_that_is_too_long_to_read_is_refused_only_with_a_discard_in_it() -> None:
    refused = _judge("discard-guard", _nested_loops(5, "git clean -fd"))

    assert refused.code == 2
    assert "too long or too deeply nested" in refused.err
    assert _judge("discard-guard", _nested_loops(5, "git status")).code == 0


def test_each_step_through_open_brackets_counts_in_the_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cursor, memory, words = map(
        importlib.import_module, ("guard_cursor", "guard_memory", "guard_words")
    )
    text = "git reset --hard; " + SLOW["open brackets"]
    steps = []

    class Counted:
        def match(self, *place: Any) -> re.Match[str] | None:
            steps.append(1)
            return numbers.match(*place)

    numbers = cursor.NUMBERS
    monkeypatch.setattr(cursor, "NUMBERS", Counted())

    assert len(text) == 27_666
    assert words.read_within.__wrapped__(text)[1]
    assert 0 < len(steps) <= memory.STEPS


@pytest.mark.parametrize("depth", [1000, 5000])
@pytest.mark.parametrize(
    ("check_id", "command", "reason"),
    [
        ("discard-guard", "git reset --hard", "discard-guard: refusing a command that holds"),
        ("credential-read-guard", OTHERS["credential-read-guard"], "it reads ~/.codex/auth.json"),
        ("github-delete-guard", OTHERS["github-delete-guard"], "nested too deep or too long"),
    ],
)
def test_a_command_behind_very_many_brackets_is_refused_with_the_reason_of_its_check(
    depth: int, check_id: str, command: str, reason: str
) -> None:
    outcome = _judge(check_id, "(" * depth + command)

    assert outcome.code == 2
    assert reason in outcome.err
    assert "failed" not in outcome.err


@pytest.mark.parametrize("check_id", ["local-test-guard", "github-delete-guard"])
def test_a_refusal_of_a_long_text_names_its_length_and_the_way_out(check_id: str) -> None:
    words = "a gh api test may delete the branch\n" * 14_000

    outcome = _judge(check_id, f"cat > notes.md <<E\n{words}E")

    assert outcome.code == 2
    assert "too long" in outcome.err
    assert "Split it into several commands, or give a long text from a file" in outcome.err
    assert "failed" not in outcome.err
    assert "defect" not in outcome.err


def test_very_many_brackets_in_a_text_behind_an_unknown_program_are_no_crash() -> None:
    held = "acme bash -c " + shlex.quote("(" * 1000 + "git reset --hard")
    plain = "acme bash -c " + shlex.quote("(" * 1000 + "git status")

    refused, passed = _judge("discard-guard", held), _judge("discard-guard", plain)

    assert refused.code == 2
    assert "too long or too deeply nested" in refused.err
    assert (passed.code, passed.err) == (0, "")


@pytest.mark.parametrize("depth", [1000, 5000])
@pytest.mark.parametrize("check_id", ["discard-guard", *OTHERS])
def test_a_harmless_command_behind_very_many_brackets_passes(check_id: str, depth: int) -> None:
    outcome = _judge(check_id, "(" * depth + "git status" + ")" * depth)

    assert (outcome.code, outcome.err) == (0, "")


def test_a_store_at_the_end_of_a_text_that_is_too_long_is_refused() -> None:
    command = f"{SLOW['doubled array']} cat ~/.codex/auth.json"

    assert _judge("credential-read-guard", command).code == 2
