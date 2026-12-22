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
    return guard_tests.added_refusal(command, False, Path(), guard_tests.lt_facts())[0]


@pytest.mark.parametrize(
    "command",
    [
        "python -m unittest",
        "python -X utf8 -m unittest -v",
        "cargo test",
        "cargo test -p core --release",
        "cargo +nightly test",
        "go test ./...",
        "node --test",
        "npx vitest",
        "npx vitest run",
        "pnpm test",
    ],
)
def test_a_whole_suite_of_a_runner_is_refused(command: str) -> None:
    assert "whole suite" in _case(command)


@pytest.mark.parametrize(
    "options",
    [
        ("--junitxml=r1.xml", "--junitxml=r2.xml", "--junitxml=r3.xml"),
        ("--basetemp /tmp/t1", "--basetemp /tmp/t2", "--basetemp /tmp/t3"),
        ("-n 1", "-n 2", "-n 4"),
        ("--tb=short", "", "-xq"),
    ],
)
def test_a_third_run_with_another_report_option_is_refused(options: tuple[str, ...]) -> None:
    runs = "; ".join(f"pytest tests/test_one.py {option}" for option in options)

    assert "more than 2 times" in _case(f"printf x > tests/test_one.py; {runs}")


@pytest.mark.parametrize(
    "command",
    [
        "cargo test --no-run",
        "cargo test -- --list",
        "go test -c ./...",
        "go test -list . ./...",
        "cargo test --help",
        "cargo test parses_one",
        "cargo test --test api",
        "go test ./pkg/one",
        "go test ./... -run TestOne",
        "node --test src/a.test.js",
        "npx vitest run src/a.test.ts",
        "cargo test one two three four five six",
        "npm run build",
        "; ".join(f"npx vitest run src/a.test.ts -t {name}" for name in ("one", "two", "three")),
        "; ".join(f"go test ./pkg -run=Test{name}" for name in ("A", "B", "C")),
        "; ".join(f"cargo test -p {name} parses" for name in ("core", "util", "cli")),
        "go test -run TestX -count 1 -timeout 30s -coverprofile c.out -tags integration ./pkg",
    ],
)
def test_a_named_test_or_a_listing_is_allowed(command: str) -> None:
    assert _case(command) == ""
