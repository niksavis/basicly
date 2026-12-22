from __future__ import annotations

import contextlib
import importlib.util
import shlex
from collections.abc import Callable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / ".basicly" / "core" / "hooks" / "guard.py"


def _load_guard():
    spec = importlib.util.spec_from_file_location("basicly_guard_wrappers_under_test", GUARD)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load_guard()

FAMILIES = {
    "credential-read": (
        "credential-read-guard",
        "cat ~/.codex/auth.json",
        "ls ~/.copilot/config.json",
    ),
    "local-test": ("local-test-guard", "pytest -q -x -n auto", "npm test tests/x.test.js"),
    "discard": ("discard-guard", "git reset --hard HEAD~1", "git stash list"),
    "force-push": ("discard-guard", "git push --force origin lane", "git push origin main"),
}

WRAPPERS: dict[str, Callable[[str], str]] = {
    "trun": lambda command: f"trun -d run -a 590 -- {shlex.quote(command)}",
    "bash -c": lambda command: f"bash -c {shlex.quote(command)}",
    "sh -c": lambda command: f"sh -c {shlex.quote(command)}",
    "env": lambda command: f"env -u OLD A=1 {command}",
    "timeout": lambda command: f"timeout -s KILL 5 {command}",
    "nice": lambda command: f"nice -n 10 {command}",
    "taskset": lambda command: f"taskset -c 0-3 {command}",
    "nohup": lambda command: f"nohup {command}",
    "exec": lambda command: f"exec -a name {command}",
    "command": lambda command: f"command {command}",
    "stdbuf": lambda command: f"stdbuf -oL -e 0 {command}",
    "xargs": lambda command: f"xargs -n 1 {command}",
}

WRAPPER_TEXT_REFUSED = frozenset({"credential-read"})
WRAPPER_REPEATS = frozenset({("local-test", "xargs")})

CASES = [
    pytest.param(family, wrapper, id=f"{family} in {wrapper}")
    for family in FAMILIES
    for wrapper in WRAPPERS
]


def _refuses(check_id: str, command: str) -> bool:
    check = next(check for check in guard.PRE_CHECKS if check.check_id == check_id)
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": "."}
    with contextlib.chdir(ROOT):
        return guard.evaluate((check,), payload).code == 2


@pytest.mark.parametrize(("family", "wrapper"), CASES)
def test_a_wrapped_command_is_refused_as_the_bare_command_is(family: str, wrapper: str) -> None:
    check_id, refused, _ = FAMILIES[family]

    assert _refuses(check_id, refused)
    assert _refuses(check_id, WRAPPERS[wrapper](refused))


@pytest.mark.parametrize(("family", "wrapper"), CASES)
def test_a_wrapped_command_keeps_the_answer_of_the_wrapper_text(family: str, wrapper: str) -> None:
    check_id, _, allowed = FAMILIES[family]

    assert not _refuses(check_id, allowed)
    refused = family in WRAPPER_TEXT_REFUSED or (family, wrapper) in WRAPPER_REPEATS
    assert _refuses(check_id, WRAPPERS[wrapper](allowed)) is refused


@pytest.mark.parametrize("family", list(FAMILIES))
def test_unwrapping_is_recursive(family: str) -> None:
    check_id, refused, _ = FAMILIES[family]
    inner = f"timeout 5 trun -- {shlex.quote(refused)}"

    assert _refuses(check_id, f"bash -c {shlex.quote(inner)}")


@pytest.mark.parametrize("family", list(FAMILIES))
def test_a_command_in_env_split_string_is_refused(family: str) -> None:
    check_id, refused, _ = FAMILIES[family]

    assert _refuses(check_id, f"env -S {shlex.quote(refused)}")
    assert _refuses(check_id, f"env --split-string={shlex.quote(refused)}")


@pytest.mark.parametrize("family", list(FAMILIES))
def test_a_command_in_a_nested_quote_is_refused(family: str) -> None:
    check_id, refused, _ = FAMILIES[family]
    inner = f"sh -c {shlex.quote(refused)}"

    assert _refuses(check_id, f'bash -c "{inner}"')


@pytest.mark.parametrize("family", list(FAMILIES))
def test_a_command_nested_past_the_limit_is_refused(family: str) -> None:
    check_id, _, allowed = FAMILIES[family]
    command = allowed
    for _ in range(9):
        command = f"bash -c {shlex.quote(command)}"

    assert _refuses(check_id, command)
    assert _refuses(check_id, " ".join(["env"] * 1000 + [allowed]))
