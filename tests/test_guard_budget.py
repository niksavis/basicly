from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".basicly" / "core" / "hooks"
sys.path.insert(0, str(HOOKS))
guard = importlib.import_module("guard")
guard_budget = importlib.import_module("guard_budget")
guard_words = importlib.import_module("guard_words")

resource: ModuleType | None
try:
    import resource
except ImportError:
    resource = None

MEMORY = 6_000_000_000
TOTAL_SECONDS = 10
WORDS = (
    "python x.py; ",
    "test a; ",
    "gh api -X DELETE x; ",
    "sh a; ",
    "for i in 1; do ls; done; ",
    "",
)
ENDS = {
    "discard": "git reset --hard",
    "force push": "git push --force",
    "credential": "cat ~/.codex/auth.json",
}
LONG = "v0=aaaaaaaa; " + "".join(f'v{n + 1}="$v{n}$v{n}"; ' for n in range(28))
MANY = "a=(x); " + "a=(${a[@]} ${a[@]}); " * 28
SPLIT = 'v0="a a"; ' + "".join(f'v{n + 1}="$v{n} $v{n}"; ' for n in range(28)) + "echo $v28; "
needs_limits = pytest.mark.skipif(resource is None, reason="no memory limit on this platform")


def _limit() -> None:
    if resource is not None:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))


def _ask(agent: str, command: str) -> tuple[subprocess.CompletedProcess[str], float]:
    if agent == "copilot":
        payload = {"toolName": "bash", "toolArgs": json.dumps({"command": command})}
    else:
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    begin = time.monotonic()
    done = subprocess.run(
        [sys.executable, "-B", str(HOOKS / "guard.py"), agent, "pre"],
        input=json.dumps({**payload, "cwd": str(ROOT)}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        preexec_fn=_limit if resource else None,
        timeout=TOTAL_SECONDS * 4,
        check=False,
    )
    return done, time.monotonic() - begin


def _bash(command: str) -> dict:
    return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(ROOT)}


@needs_limits
@pytest.mark.parametrize("end", ENDS.values(), ids=ENDS)
@pytest.mark.parametrize("word", WORDS)
def test_a_long_variable_value_cannot_take_a_refusal_away(word: str, end: str) -> None:
    done, took = _ask("claude", word + LONG + end)

    assert done.returncode == 2, done.stderr[-300:]
    assert took < TOTAL_SECONDS


@needs_limits
@pytest.mark.parametrize("agent", ["claude", "codex", "copilot"])
@pytest.mark.parametrize("grow", [LONG, MANY, SPLIT], ids=["long", "many", "split"])
def test_each_agent_gets_the_refusal_in_time(agent: str, grow: str) -> None:
    done, took = _ask(agent, "test a; " + grow + ENDS["discard"])

    refused = done.returncode == 2 or '"deny"' in done.stdout
    assert refused, (done.returncode, done.stderr[-300:])
    assert took < TOTAL_SECONDS


@needs_limits
def test_a_growing_text_without_a_refused_command_is_refused_with_the_reason() -> None:
    done, _took = _ask("claude", "test a; " + LONG + "ls")

    assert done.returncode == 2
    assert "more than" in done.stderr
    assert "Split the command" in done.stderr
    assert "Traceback" not in done.stderr


def _table(check_id: str, error: type[BaseException]) -> tuple:
    def explode(_payload: dict) -> None:
        raise error

    return tuple(
        check._replace(run=explode, could_fire=None) if check.check_id == check_id else check
        for check in guard.PRE_CHECKS
    )


@pytest.mark.parametrize("error", [MemoryError, ZeroDivisionError, RecursionError, OSError])
def test_a_check_that_fails_refuses_a_command_and_the_others_still_run(
    error: type[BaseException], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(guard, "failure_log", lambda _payload: tmp_path / "log")
    checks = _table("pipe-status-guard", error)

    quiet = guard.evaluate(checks, _bash("ls"))
    both = guard.evaluate(checks, _bash(ENDS["discard"]))

    assert (quiet.code, both.code) == (2, 2)
    assert f"pipe-status-guard failed: {error.__name__}" in quiet.err
    assert "discard-guard: refusing" in both.err


@pytest.mark.parametrize(
    ("error", "code"),
    [(MemoryError, 2), (ZeroDivisionError, 2), (OSError, 0), (RecursionError, 0)],
)
@pytest.mark.parametrize(
    "case",
    [("credential-read-guard", "Read"), ("protect-generated", "Edit"), ("tier-injection", "Agent")],
    ids=lambda case: case[1],
)
def test_a_failed_check_of_another_tool_is_not_weaker_than_before(
    case: tuple[str, str],
    error: type[BaseException],
    code: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(guard, "failure_log", lambda _payload: tmp_path / "log")
    check_id, tool = case
    payload = {"tool_name": tool, "tool_input": {"file_path": "a.txt"}, "cwd": str(tmp_path)}

    assert guard.evaluate(_table(check_id, error), payload).code == code


def test_a_check_that_fails_after_the_tool_ran_refuses_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(_payload: dict) -> None:
        raise MemoryError

    monkeypatch.setattr(guard, "failure_log", lambda _payload: tmp_path / "log")
    table = tuple(check._replace(run=explode, could_fire=None) for check in guard.POST_CHECKS)
    monkeypatch.setattr(guard, "POST_CHECKS", table)

    assert guard.evaluate(guard.POST_CHECKS, _bash("ls")).code == 0


def _at_the_stack_limit(signs: int, calls: int) -> str:
    held = "x=" + "[" * 14 + "0," * 6000 + "]" * 14
    loops = "- " * signs + "f(" * calls + "[0 " + "for a in x " * 3000 + "]" + ")" * calls
    run = "import subprocess\nsubprocess.run(['pytest'])"
    return f"python3 - <<'EOF'\n{held}\n{loops}\n{run}\nEOF\n"


@needs_limits
@pytest.mark.parametrize("nesting", [(320, 0), (318, 2)])
@pytest.mark.parametrize("agent", ["claude", "codex", "copilot"])
def test_a_check_at_the_stack_limit_cannot_take_the_refusal_away(
    agent: str, nesting: tuple[int, int]
) -> None:
    done, _took = _ask(agent, _at_the_stack_limit(*nesting))

    assert done.returncode == 2 or '"deny"' in done.stdout, done.stderr[-300:]
    assert "guard" in done.stderr + done.stdout


def test_a_program_is_read_326_levels_deep() -> None:
    program = "- " * 326 + "1\nimport subprocess\nsubprocess.run(['pytest'])"
    done, _took = _ask("claude", f"python3 - <<'EOF'\n{program}\nEOF\n")

    assert (done.returncode, "whole suite" in done.stderr) == (2, True)


@pytest.mark.parametrize("agent", ["claude", "codex", "copilot"])
@pytest.mark.parametrize(
    "text", ["(" * 490 + "{}" + ")" * 490, "$(" * 328 + "{}" + ")" * 328], ids=["brackets", "runs"]
)
def test_a_text_that_is_nested_too_deep_to_read_stays_refused(agent: str, text: str) -> None:
    done, _took = _ask(agent, text.format("echo gh api delete"))

    assert "nested too deep to read" in done.stderr + done.stdout


def test_the_budget_ends_with_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guard_budget, "LETTERS", 100)
    longer = "echo " + "a" * 200
    failed = guard.evaluate(guard.PRE_CHECKS, _bash("test a; " + longer))
    assert "more than 100 letters" in failed.err

    assert guard_words.simple_commands(longer)[0][0] == "echo"


def test_an_ordinary_long_command_passes() -> None:
    body = "a line of a long pull request text with words\n" * 1_000
    command = f"cat > notes.md <<'EOF'\n{body}EOF\n"

    assert guard.evaluate(guard.PRE_CHECKS, _bash(command)).code == 0
