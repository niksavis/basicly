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
import json, os, resource, signal, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import guard, guard_budget, guard_limit
agent, way = sys.argv[2:]
guard_budget.SECONDS = 0.5 if way != "alive" else 20

def say(payload):
    return guard.Outcome(2, "", "first: refused\\n")

def wait(payload):
    while True:
        try:
            time.sleep(5)
        except BaseException:
            continue

def deep(payload):
    try:
        return deep(payload)
    except RecursionError:
        time.sleep(0.01)
        return deep(payload)

def killed(payload):
    os.kill(os.getpid(), signal.SIGKILL)

def quits(payload):
    os._exit(0)

def leaves(payload):
    raise SystemExit(0)

def cut(payload):
    whole = guard_limit.put

    def short(stream, text):
        whole(stream, text[:-1] if "end" in text else text)

    guard_limit.put = short

def memory(payload):
    resource.setrlimit(resource.RLIMIT_AS, (300_000_000, 300_000_000))
    held = []
    while True:
        held.append(bytearray(10_000_000))

def alive(payload):
    with open(payload["cwd"] + "/child", "w") as file:
        file.write(f"{os.getpid()} {subprocess.Popen(['sleep', '15']).pid}")
    os.replace(payload["cwd"] + "/child", payload["cwd"] + "/pid")
    wait(payload)

if way in {"real", "real-thread"}:
    sys.platform = "win32" if way == "real-thread" else sys.platform
    sys.exit(guard.main([agent, "pre"]))
if way == "thread":
    sys.platform = "win32"
if way == "fork":
    def refused():
        raise BlockingIOError
    os.fork = refused
does = {"thread": wait, "alone": wait, "time": wait, "fork": wait}.get(way) or globals()[way]
first, second, *_ = [check for check in guard.PRE_CHECKS if "Bash" in check.tools]
table = [] if way == "alone" else [first._replace(run=say, could_fire=None)]
table += [second._replace(run=does, could_fire=None)]
guard.note_refusal = lambda payload: open(payload["cwd"] + "/noted", "w").close()
for name in ("PRE_CHECKS", "CODEX_PRE_CHECKS", "COPILOT_PRE_CHECKS"):
    setattr(guard, name, tuple(table))
sys.exit(guard.main([agent, "pre"]))
"""
LOG = Path(".basicly") / "usage" / "guard-failures.log"
TIME = "the checks need more than 0.5 seconds"
ENDED = "a check ended the guard"


def _late(agent: str, way: str, cwd: Path, command: str = "ls") -> subprocess.CompletedProcess[str]:
    held = {"command": command}
    payload = {**_bash(command), "toolName": "bash", "toolArgs": held, "cwd": str(cwd)}
    return subprocess.run(
        [sys.executable, "-B", "-c", LATE, str(HOOKS), agent, way],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


@needs_limits
@pytest.mark.parametrize(
    ("way", "reason"),
    [
        *(("time", TIME), ("alone", TIME), ("deep", TIME), ("thread", TIME)),
        *(("killed", ENDED), ("quits", ENDED), ("leaves", ENDED), ("cut", ENDED)),
        *(("fork", ENDED), ("memory", "failed: MemoryError")),
    ],
)
@pytest.mark.parametrize("agent", ["claude", "codex", "copilot"])
def test_every_end_without_the_last_word_is_a_refusal_with_all_that_was_found(
    agent: str, way: str, reason: str, tmp_path: Path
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
    nothing = way in {"alone", "fork"}
    assert reason in said
    assert ("first: refused" in said) == (not nothing)
    assert ("Split the command" in said) == nothing
    assert "Traceback" not in done.stderr
    kind = (tmp_path / LOG).read_text(encoding="utf-8").split()[-1]
    assert kind == {TIME: "TimeoutError", ENDED: "ChildProcessError"}.get(reason, "MemoryError")
    assert (tmp_path / "noted").exists() == (agent == "claude")


def _at_the_stack_limit(signs: int, calls: int) -> str:
    held = "x=" + "[" * 14 + "0," * 6000 + "]" * 14
    loops = "- " * signs + "f(" * calls + "[0 " + "for a in x " * 3000 + "]" + ")" * calls
    run = "import subprocess\nsubprocess.run(['pytest'])"
    return f"python3 - <<'EOF'\n{held}\n{loops}\n{run}\nEOF\n"


@needs_limits
@pytest.mark.parametrize("nesting", [(320, 0), (319, 1), (318, 2), (321, 0), (320, 1)])
@pytest.mark.parametrize("way", ["real", "real-thread"])
@pytest.mark.parametrize("agent", ["claude", "codex", "copilot"])
def test_a_check_at_the_stack_limit_cannot_take_the_refusal_away(
    agent: str, way: str, nesting: tuple[int, int], tmp_path: Path
) -> None:
    done = _late(agent, way, tmp_path, _at_the_stack_limit(*nesting))

    assert done.returncode == 2 or '"deny"' in done.stdout, done.stderr[-300:]
    assert "guard" in done.stderr + done.stdout


def test_the_child_reads_a_program_as_deep_as_the_guard_did_without_it() -> None:
    program = "- " * 326 + "1\nimport subprocess\nsubprocess.run(['pytest'])"
    done, _took = _ask("claude", f"python3 - <<'EOF'\n{program}\nEOF\n")

    assert (done.returncode, "whole suite" in done.stderr) == (2, True)


def _runs(pid: int) -> bool:
    shown = subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False
    )
    return shown.stdout.strip() not in {"", "Z"} and not shown.stdout.startswith("Z")


@needs_limits
def test_the_child_ends_when_the_host_ends_the_guard(tmp_path: Path) -> None:
    payload = {**_bash("ls"), "cwd": str(tmp_path)}
    host = subprocess.Popen(
        [sys.executable, "-B", "-c", LATE, str(HOOKS), "claude", "alive"],
        stdin=subprocess.PIPE,
        text=True,
    )
    assert host.stdin is not None
    host.stdin.write(json.dumps(payload))
    host.stdin.close()
    end = time.monotonic() + 20
    while not (tmp_path / "pid").exists() and time.monotonic() < end:
        time.sleep(0.02)
    children = [int(pid) for pid in (tmp_path / "pid").read_text(encoding="utf-8").split()]
    assert all(map(_runs, children))

    host.kill()
    host.wait()

    while any(map(_runs, children)) and time.monotonic() < end - 10:
        time.sleep(0.02)
    assert not any(map(_runs, children))


@pytest.mark.parametrize("way", ["time", "thread"])
def test_a_log_that_hangs_cannot_hold_the_refusal_back(way: str, tmp_path: Path) -> None:
    if sys.platform == "win32":
        pytest.skip("no named pipe that blocks on open")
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
            [sys.executable, "-B", "-c", LATE, str(HOOKS), "copilot", "time"],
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
    failed = guard.evaluate(guard.PRE_CHECKS, _bash("test a; " + longer))
    assert "more than 100 letters" in failed.err

    assert guard_words.simple_commands(longer)[0][0] == "echo"


def test_an_ordinary_long_command_passes() -> None:
    body = "a line of a long pull request text with words\n" * 1_000
    command = f"cat > notes.md <<'EOF'\n{body}EOF\n"

    assert guard.evaluate(guard.PRE_CHECKS, _bash(command)).code == 0
