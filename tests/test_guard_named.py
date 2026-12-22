from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from types import ModuleType

import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"
CHECKS = """
[[verify.checks]]
name = "unit-suite"
command = ["python3", "-B", "scripts/run_tests.py"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "e2e"
command = ["make", "e2e", "JOBS={workers}"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "matrix"
command = ["tox"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "types"
command = ["python3", "scripts/check_types.py"]
modes = ["full"]

[[verify.checks]]
name = "smoke"
command = ["python3", "scripts/smoke_tests.py"]
modes = ["staged", "full"]
test_run = true
"""


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_named_test", HOOKS / "guard.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for name in ("run_tests.py", "check_types.py", "smoke_tests.py"):
        (tmp_path / "scripts").mkdir(exist_ok=True)
        (tmp_path / "scripts" / name).write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_one.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "suite.sh").write_text("set -e\nmake e2e JOBS=8\n", encoding="utf-8")
    (tmp_path / "basicly.toml").write_text(CHECKS, encoding="utf-8")
    return tmp_path


def _answer(command: str, cwd: Path, tool: str = "Bash") -> str:
    payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(cwd)}
    checks = tuple(one for one in guard.PRE_CHECKS if one.check_id == "local-test-guard")
    outcome = guard.evaluate(checks, payload)
    assert "local-test-guard failed" not in outcome.err
    return outcome.err if outcome.code == 2 else ""


@pytest.mark.parametrize(
    ("command", "check"),
    [
        ("python3 -B scripts/run_tests.py", "unit-suite"),
        ("python scripts/run_tests.py -j 8", "unit-suite"),
        ("uv run python -u ./scripts/run_tests.py", "unit-suite"),
        ("taskset -c 0-3 python3 -B scripts/run_tests.py | tail -5", "unit-suite"),
        ("CI=1 ./scripts/run_tests.py", "unit-suite"),
        ("cd scripts && python3 run_tests.py", "unit-suite"),
        ("python3 scripts/run_tests.py tests", "unit-suite"),
        ("git status; make e2e JOBS=4", "e2e"),
        ("bash suite.sh", "e2e"),
        ("python3 -m scripts.run_tests", "unit-suite"),
        ("tox", "matrix"),
        ("tox -p 4", "matrix"),
        ("tox tests", "matrix"),
    ],
)
def test_a_full_mode_test_run_of_the_config_is_refused(
    project: Path, command: str, check: str
) -> None:
    text = _answer(command, project)

    assert text.startswith("local-test-guard: refusing ")
    assert f"the check '{check}'" in text
    assert "run each test file that you changed once" in text
    assert "belong to GitHub" in text


@pytest.mark.parametrize(
    "command",
    [
        "python3 scripts/check_types.py",
        "python3 scripts/smoke_tests.py",
        "python3 -B scripts/run_tests.py tests/test_one.py",
        "python3 -B scripts/run_tests.py tests/test_one.py::test_x",
        "python3 scripts/run_tests.py --help",
        "cat scripts/run_tests.py",
        "make build",
        "tox -e lint",
        "tox --version",
    ],
)
def test_another_command_passes(project: Path, command: str) -> None:
    assert _answer(command, project) == ""


def test_powershell_and_a_github_runner_get_the_same_answer(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    assert "'unit-suite'" in _answer("python scripts/run_tests.py", project, "PowerShell")


def test_a_check_of_a_config_fragment_counts(project: Path) -> None:
    (project / "basicly.toml").write_text("", encoding="utf-8")
    (project / "basicly.d").mkdir()
    (project / "basicly.d" / "one.toml").write_text(CHECKS, encoding="utf-8")

    assert "'unit-suite'" in _answer("./scripts/run_tests.py", project)


@pytest.mark.parametrize("text", [None, "", "test_run = [", "[verify]\nchecks = ['test_run']\n"])
def test_without_a_readable_check_the_guard_answers_as_before(
    project: Path, text: str | None
) -> None:
    config = project / "basicly.toml"
    config.unlink()
    if text is not None:
        config.write_text(text, encoding="utf-8")

    assert _answer("python3 -B scripts/run_tests.py", project) == ""
    assert "whole suite" in _answer("uv run pytest", project)
