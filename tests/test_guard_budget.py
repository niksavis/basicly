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
QUADRATIC = "((" + "a" * 400_000 + "; "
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
@pytest.mark.parametrize(
    "grow", [LONG, MANY, SPLIT, QUADRATIC], ids=["long", "many", "split", "one"]
)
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


LATE = """
import contextlib, io, json, sys, time
sys.path.insert(0, sys.argv[1])
import guard, guard_budget
agent, way = sys.argv[2:]
guard_budget.SECONDS = 0.3

def say(payload):
    return guard.Outcome(2, "", "first: refused\\n")

def forever(payload):
    while True:
        try:
            time.sleep(5)
        except Exception:
            continue

def quiet(payload):
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        forever(payload)

first, *others = [check for check in guard.PRE_CHECKS if "Bash" in check.tools]
table = [first._replace(run=say, could_fire=None)] if way != "alone" else []
table += [check._replace(run=quiet, could_fire=None) for check in others]
if way == "watchdog":
    sys.platform = "win32"
guard.note_refusal = lambda payload: open(payload["cwd"] + "/noted", "w").close()
for name in ("PRE_CHECKS", "CODEX_PRE_CHECKS", "COPILOT_PRE_CHECKS"):
    setattr(guard, name, tuple(table))
sys.exit(guard.main([agent, "pre"]))
"""


LOG = Path(".basicly") / "usage" / "guard-failures.log"


def _late(agent: str, way: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    payload = {**_bash("ls"), "toolName": "bash", "toolArgs": {"command": "ls"}, "cwd": str(cwd)}
    return subprocess.run(
        [sys.executable, "-B", "-c", LATE, str(HOOKS), agent, way],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


@pytest.mark.parametrize("way", ["timer", "watchdog", "alone"])
@pytest.mark.parametrize("agent", ["claude", "codex", "copilot"])
def test_at_the_end_of_the_time_each_agent_gets_all_refusals_found(
    agent: str, way: str, tmp_path: Path
) -> None:
    (tmp_path / ".basicly").mkdir()
    done = _late(agent, way, tmp_path)

    if agent == "copilot":
        decision = json.loads(done.stdout)
        assert (done.returncode, decision["permissionDecision"]) == (0, "deny")
        said = decision["permissionDecisionReason"]
    else:
        assert (done.returncode, done.stdout) == (2, "")
        said = done.stderr
    assert "stopped: the checks need more than 0.3 seconds" in said
    assert ("first: refused" in said) == (way != "alone")
    assert ("Split the command" in said) == (way == "alone")
    _stamp, check_id, kind = (tmp_path / LOG).read_text(encoding="utf-8").split()
    assert (check_id, kind) == ("pipe-status-guard", "TimeoutError")
    assert (tmp_path / "noted").exists() == (agent == "claude")


@pytest.mark.skipif(sys.platform == "win32", reason="no named pipe that blocks on open")
@pytest.mark.parametrize("way", ["timer", "watchdog"])
def test_a_log_that_hangs_cannot_hold_the_refusal_back(way: str, tmp_path: Path) -> None:
    (tmp_path / LOG).parent.mkdir(parents=True)
    os.mkfifo(tmp_path / LOG)
    begin = time.monotonic()

    done = _late("claude", way, tmp_path)

    assert (done.returncode, "first: refused" in done.stderr) == (2, True)
    assert time.monotonic() - begin < 10


@needs_limits
def test_a_refusal_that_cannot_be_written_still_ends_with_2(tmp_path: Path) -> None:
    read, write = os.pipe()
    os.close(read)
    with os.fdopen(write, "w") as closed:
        done = subprocess.run(
            [sys.executable, "-B", "-c", LATE, str(HOOKS), "copilot", "timer"],
            input=json.dumps({
                "toolName": "bash",
                "toolArgs": {"command": "ls"},
                "cwd": str(tmp_path),
            }),
            stdout=closed,
            stderr=closed,
            text=True,
            timeout=30,
            check=False,
        )

    assert done.returncode == 2


def test_the_budget_ends_with_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(guard_budget, "LETTERS", 100)
    longer = "echo " + "a" * 200
    with guard_budget.limited(lambda: None):
        guard_budget.BUDGET.refill()
        with pytest.raises(guard_budget.BudgetError):
            guard_words.simple_commands(longer)

    assert guard_words.simple_commands(longer)[0][0] == "echo"


def test_an_ordinary_long_command_passes() -> None:
    body = "a line of a long pull request text with words\n" * 1_000
    command = f"cat > notes.md <<'EOF'\n{body}EOF\n"

    assert guard.evaluate(guard.PRE_CHECKS, _bash(command)).code == 0
