from __future__ import annotations

import importlib.util
import os
import sys
import time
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
name = "shell"
command = ["bash", "scripts/test.sh", "-j", "{workers}"]
modes = ["full", "full"]
test_run = true

[[verify.checks]]
name = "chain"
command = ["bash", "-c", "make lint && echo done"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "odd"
command = ["CI=1"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "browser"
command = ["npx", "playwright", "test"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "matrix"
command = ["tox"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "nested"
command = ["make", "-C", "docs", "site"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "package"
command = ["npm", "run", "spec", "--", "--workers={workers}"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "outside"
command = ["ninja", "-C", "../build", "test"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "verbose"
command = ["ctest", "-V"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "host"
command = ["docker", "run", "-h", "box", "image"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "folder"
command = ["uv", "run", "--directory", "docs", "nox"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "env-folder"
command = ["env", "-C", "docs", "make", "sub"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "gradle"
command = ["./gradlew", "test"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "plain-ctest"
command = ["ctest"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "dotnet"
command = ["dotnet", "test"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "java"
command = ["mvn", "-B", "-V", "verify"]
modes = ["full"]
test_run = true

[[verify.checks]]
name = "middle"
command = ["pytest-shard", "--count", "{workers}", "all"]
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
    sys.modules["guard_named"].named_tests.cache_clear()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for name in ("run_tests.py", "check_types.py", "smoke_tests.py"):
        (tmp_path / "scripts").mkdir(exist_ok=True)
        (tmp_path / "scripts" / name).write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "scripts" / "test.sh").write_text("true\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "playwright.config.ts").write_text("x\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "login.spec.ts").write_text("x\n", encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("", encoding="utf-8")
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
        ("python3 -B scripts/run_tests.py -j 8", "unit-suite"),
        ("uv run python3 -B scripts/run_tests.py", "unit-suite"),
        ("taskset -c 0-3 python3 -B scripts/run_tests.py | tail -5", "unit-suite"),
        ("CI=1 python3 -B scripts/run_tests.py", "unit-suite"),
        ("bash -c 'python3 -B scripts/run_tests.py'", "unit-suite"),
        ("git status; make e2e JOBS=4", "e2e"),
        ("make e2e", "e2e"),
        ("make e2e -j", "e2e"),
        ("make e2e -j8", "e2e"),
        ("make e2e -j=8", "e2e"),
        ("make e2e --jobs 8", "e2e"),
        ("make e2e --jobs=8 --", "e2e"),
        ("for i in 1; do make e2e; done", "e2e"),
        ("cd docs && cd .. && make e2e", "e2e"),
        ("(cd docs; ls); make e2e", "e2e"),
        ("pushd docs; popd; make e2e", "e2e"),
        ("make e2e -j$(nproc)", "e2e"),
        ("make e2e -j $(nproc)", "e2e"),
        ("make e2e --jobs=$(nproc)", "e2e"),
        ("make e2e JOBS=$(nproc)", "e2e"),
        ("make e2e -j$JOBS", "e2e"),
        ('make e2e -j "${JOBS:-8}"', "e2e"),
        ("make e2e -j$((4 * 2))", "e2e"),
        ("tox", "matrix"),
        ("tox -p 4", "matrix"),
        ("tox -p auto", "matrix"),
        ("uvx tox", "matrix"),
        ("bash scripts/test.sh", "shell"),
        ("bash scripts/test.sh -j4", "shell"),
        ("bash -c 'make lint && echo done'", "chain"),
        ("npx playwright test", "browser"),
        ("npx -y playwright test --workers=50%", "browser"),
        ("playwright test --workers 4", "browser"),
        ("make -C docs site", "nested"),
        ("npm run spec", "package"),
        ("npm run spec -- --workers=2", "package"),
        ("npm run spec -- --workers 2", "package"),
        ("ninja -C ../build test", "outside"),
        ("ctest -V", "verbose"),
        ("ctest --parallel 8", "plain-ctest"),
        ("docker run -h box image", "host"),
        ("uv run --directory docs nox", "folder"),
        ("cd docs && nox", "folder"),
        ("env -C docs make sub", "env-folder"),
        ("mvn -B -V verify", "java"),
        ("pytest-shard --count 8 all", "middle"),
    ],
)
def test_the_exact_command_of_a_marked_check_is_refused(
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
        "python3 scripts/run_tests.py",
        "python3 -B scripts/run_tests.py -v",
        "python3 -B scripts/run_tests.py tests/test_one.py",
        "python3 -B scripts/run_tests.py --help",
        "python3 -B scripts/run_tests.py -n",
        "cat scripts/run_tests.py",
        "make build",
        "make site",
        "make",
        "make -n e2e",
        "make -nB e2e",
        "make e2e -n",
        "make e2e JOBS=",
        "make e2e JOBS=all",
        "make lint e2e",
        "make e2e $(cat targets)",
        "bash suite.sh",
        "cd docs && make e2e",
        "cd docs & make e2e",
        "cd docs | make e2e",
        "cd docs || make e2e",
        'cd "$FOLDER/.." && make e2e',
        "make -C docs e2e",
        "make -C other site",
        "uv run --directory docs tox",
        "env -C docs tox",
        "make sub",
        "nox",
        "tox -e lint",
        "tox -elint",
        "tox -e=lint",
        "tox run -e lint",
        "tox --notest",
        "tox --listenvs",
        "cargo test --no-run",
        "ctest -N",
        "bash -n scripts/test.sh",
        "bash -nv scripts/test.sh",
        "npx playwright test --list",
        "npx playwright test tests/login.spec.ts",
        "npx playwright test tests/app.config.spec.ts",
        "npm run -w spec lint",
        "npm run -w e2e lint",
        "./gradlew -x test build",
        "python3 manage.py --settings test migrate",
        "pytest-shard --count all",
        "echo done with the review",
        "echo 'make e2e'",
        "cd ~nosuchuser && ls",
        "cd ~- && ls",
    ],
)
def test_another_command_passes(project: Path, command: str) -> None:
    assert _answer(command, project) == ""


def test_a_session_outside_the_project_gets_no_refusal(
    project: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    outside = tmp_path_factory.mktemp("outside")

    assert _answer(f"cd {project} && make e2e", outside) == ""
    assert "whole suite" in _answer(f"cd {project} && uv run pytest", outside)


def test_a_session_in_the_project_follows_the_first_cd_to_a_worktree(
    project: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    other = tmp_path_factory.mktemp("worktree")
    (other / "docs").mkdir()
    (other / "basicly.toml").write_text(CHECKS, encoding="utf-8")

    assert "'e2e'" in _answer(f"cd {other} && make e2e", project)
    assert "'e2e'" in _answer(f'cd "{other}" && cd docs && cd .. && make e2e', project)
    assert "'folder'" in _answer(f"cd {other} && cd docs && nox", project)
    assert _answer(f"cd {other}/docs && make e2e", project) == ""


@pytest.mark.parametrize("marked", [True, False])
@pytest.mark.parametrize(
    "command",
    [
        "cat > notes.md <<'E'\n" + "cd sub\n" * 600 + "E",
        "cd a; " * 900 + "ls",
        "cd a; " * 5000 + "ls",
        "cd a && " * 5000 + "ls",
    ],
    ids=["document", "short", "long", "chain"],
)
def test_many_folder_changes_do_not_stall_the_guard(
    project: Path, command: str, marked: bool
) -> None:
    if not marked:
        (project / "basicly.toml").unlink()
    before = time.monotonic()

    assert _answer(command, project) == ""
    assert time.monotonic() - before < 5


def test_without_a_marked_check_no_folder_of_the_command_is_searched(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (project / "basicly.toml").write_text("", encoding="utf-8")
    searched: list[Path] = []
    module = sys.modules["guard_named"]
    monkeypatch.setattr(module, "config_root", searched.append)

    _answer("cd docs && cd .. && uv run pytest tests/test_one.py; cd docs; ls", project)

    assert searched == [project]


def test_a_folder_with_a_config_of_its_own_does_not_hide_the_check(project: Path) -> None:
    (project / "docs" / "basicly.toml").write_text("", encoding="utf-8")

    assert "'folder'" in _answer("uv run --directory docs nox", project)
    assert "'nested'" in _answer("make -C docs site", project)


def test_a_check_of_another_project_is_judged_in_its_folder(project: Path) -> None:
    other = project / "docs"
    (other / "basicly.toml").write_text(CHECKS, encoding="utf-8")

    assert "'e2e'" in _answer("cd docs && make e2e", project)
    assert "'folder'" in _answer("cd docs/docs && nox", project)


@pytest.mark.parametrize("move", ["Set-Location", "sl", "chdir", "Push-Location", "CD"])
def test_a_folder_change_that_the_guard_does_not_follow_lets_the_run_pass(
    project: Path, move: str
) -> None:
    assert _answer(f"{move} docs; make e2e", project, "PowerShell") == ""
    assert "'e2e'" in _answer("cd docs; cd ..; make e2e", project, "PowerShell")


@pytest.mark.parametrize("part", ["--a1 ", "-n4 ", "-- ", "4 "])
def test_many_options_take_little_time(project: Path, part: str) -> None:
    before = time.monotonic()

    assert _answer(f"tox x {part * 4000}", project) == ""
    assert time.monotonic() - before < 10


@pytest.mark.parametrize("modes", ["7", "[[1]]", "[{a = 1}]"])
def test_a_check_with_wrong_modes_hides_no_later_check(project: Path, modes: str) -> None:
    wrong = f'[[verify.checks]]\nname = "w"\ncommand = ["w"]\nmodes = {modes}\ntest_run = true\n'
    (project / "basicly.toml").write_text(wrong + CHECKS, encoding="utf-8")

    assert "'e2e'" in _answer("make e2e", project)


@pytest.mark.parametrize("command", ['"make"', "[]", '["make", 5]', "[5]", "7"])
def test_a_check_with_a_wrong_command_hides_no_later_check(project: Path, command: str) -> None:
    wrong = (
        f'[[verify.checks]]\nname = "w"\ncommand = {command}\nmodes = ["full"]\ntest_run = true\n'
    )
    (project / "basicly.toml").write_text(wrong + CHECKS, encoding="utf-8")

    assert "'e2e'" in _answer("make e2e", project)
    assert "whole suite" in _answer("uv run pytest", project)


def test_the_checks_of_the_local_config_replace_the_others(project: Path) -> None:
    local = '[[verify.checks]]\nname = "quick"\ncommand = ["make", "e2e"]\nmodes = ["fast"]\n'
    (project / "basicly.local.toml").write_text(local, encoding="utf-8")

    assert _answer("make e2e", project) == ""


def test_a_config_that_nests_too_deep_keeps_the_other_refusals(project: Path) -> None:
    deep = "test_run = " + "[" * 5000 + "]" * 5000
    (project / "basicly.toml").write_text(deep, encoding="utf-8")

    assert "whole suite" in _answer("uv run python -m unittest", project)


def test_powershell_and_a_github_runner_get_the_same_answer(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    assert "'unit-suite'" in _answer("python3 -B scripts/run_tests.py", project, "PowerShell")


def test_a_check_of_a_config_fragment_counts(project: Path) -> None:
    (project / "basicly.toml").write_text("", encoding="utf-8")
    (project / "basicly.d").mkdir()
    (project / "basicly.d" / "one.toml").write_text(CHECKS, encoding="utf-8")

    assert "'unit-suite'" in _answer("python3 -B scripts/run_tests.py", project)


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
