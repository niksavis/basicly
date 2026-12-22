from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ROOT / ".basicly" / "core" / "hooks"
LISTED = json.loads((ROOT / "tests/fixtures/local-test-guard-refused.json").read_text("utf-8"))
NEW = "tests/test_new1.py"
OLD = "tests/test_old1.py"
UNITS = [f"unit{letter}" for letter in "abcdef"]
HELD = ("test_old1", "test_old2", *(f"test_{name}" for name in UNITS))

ONE_FILE_READ_WRONG_BEFORE = [
    "uv run pytest {file} &",
    "uv run pytest {file} & wait",
    "x=$(uv run pytest {file})",
    'echo "$(uv run pytest {file})"',
    'x="$(uv run pytest {file} )"',
    "echo $(ls; uv run pytest {file})",
    "uv run pytest {file} # note",
    "uv run pytest {file} \\\n -q",
    "uv run pytest {file}::test_a[a=1]",
]
FILE_WRITTEN_IN_THE_SAME_CALL = [
    f"sed -i s/a/b/ {OLD} && uv run pytest {OLD}",
    f"cp a.py {OLD}; uv run pytest {OLD}",
    f"cat > {OLD} <<EOF\na\nEOF\nuv run pytest {OLD}",
    f"echo x > {OLD}; uv run pytest {OLD}",
    f"printf x | tee {OLD}; uv run pytest {OLD}",
]
HELP_THAT_RUNS_NO_TEST = [
    f"pytest --version {OLD}",
    f"pytest -V {OLD}",
    f"pytest --help {OLD}",
    f"pytest -h {OLD}",
    f"pytest -q --help {OLD}",
    f"pytest --collect-only -h {OLD}",
]
ONE_FILE_JUDGED_IN_THE_FOLDER_OF_THE_CD = [
    f"cd && uv run pytest {OLD}",
    f"(cd {{NOGIT}}; uv run pytest {OLD})",
    f"(cd {{NOGIT}}; uv run pytest {NEW})",
]
CHANGED_FILE_BY_ABSOLUTE_PATH = [f"uv run pytest {{ROOT}}/{NEW}"]
MORE_THAN_FIVE_TESTS_NAMED_AFTER_CHANGED_MODULES = [
    "pytest " + " ".join(f"tests/test_{name}.py" for name in UNITS)
]
TEXT_THAT_POWERSHELL_PRINTS = [
    text
    for run in (
        "uv run pytest",
        f"uv run pytest {OLD}",
        'uv run pytest "$@"',
        "npm test",
        "basicly verify --mode full",
    )
    for text in (f"echo `{run}`", f'echo \\"; {run}', f"echo \\' ; {run}")
]
CHECKOUT = [
    *(text.replace("{file}", NEW) for text in ONE_FILE_READ_WRONG_BEFORE),
    *FILE_WRITTEN_IN_THE_SAME_CALL,
    *HELP_THAT_RUNS_NO_TEST,
    *ONE_FILE_JUDGED_IN_THE_FOLDER_OF_THE_CD,
    *CHANGED_FILE_BY_ABSOLUTE_PATH,
    *MORE_THAN_FIVE_TESTS_NAMED_AFTER_CHANGED_MODULES,
]
OUTSIDE_GIT = [
    *(text.replace("{file}", path) for text in ONE_FILE_READ_WRONG_BEFORE for path in (OLD, NEW)),
    *ONE_FILE_JUDGED_IN_THE_FOLDER_OF_THE_CD[1:],
]


@pytest.fixture(scope="module")
def guard() -> Iterator[ModuleType]:
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location("guard", HOOKS / "guard.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module
    sys.path.remove(str(HOOKS))


@pytest.fixture
def folders(tmp_path: Path) -> dict[str, Path]:
    lane, other, outside = (tmp_path / name for name in ("lane", "other", "outside"))
    for folder in (lane, other, outside):
        (folder / "tests").mkdir(parents=True)
        for name in (*HELD, "test_new1", "test_new2"):
            (folder / f"tests/{name}.py").write_text("", encoding="utf-8")
    (lane / "tests/test_new1.py").unlink()
    (lane / "tests/test_new2.py").unlink()
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    for folder in (lane, other):
        for step in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
            git = ["git", "-C", str(folder), *who, *step]
            subprocess.run(git, check=True, capture_output=True, env=env)
    (lane / "src").mkdir()
    for path in [NEW, "tests/test_new2.py", *(f"src/{name}.py" for name in UNITS)]:
        (lane / path).write_text("x = 1\n", encoding="utf-8")
    return {"checkout": lane, "other": other, "outside_git": outside}


Answer = Callable[[str, str, str], str]


@pytest.fixture
def answer(guard: ModuleType, folders: dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> Answer:
    module = sys.modules["guard_tests"]
    asked = module.lt_run
    held: dict[tuple[str, ...], str | None] = {}

    def once(cwd: Path, argv: list[str], timeout: int = 5) -> str | None:
        key = (str(cwd), *argv)
        if key not in held:
            held[key] = asked(cwd, argv, timeout)
        return held[key]

    monkeypatch.setattr(module, "lt_run", once)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.delenv("BASICLY_HOLDER", raising=False)
    checks = tuple(check for check in guard.PRE_CHECKS if check.check_id == "local-test-guard")

    def said(text: str, place: str, tool: str) -> str:
        command = text.replace("{ROOT}", folders["checkout"].as_posix())
        command = command.replace("{NOGIT}", folders["outside_git"].as_posix())
        command = command.replace("{OTHER}", folders["other"].as_posix())
        payload = {
            "session_id": "s-1",
            "tool_name": tool,
            "tool_input": {"command": command},
            "cwd": str(folders[place]),
        }
        return guard.evaluate(checks, payload).err

    return said


@pytest.mark.parametrize(
    ("tool", "place", "loosened"),
    [
        ("Bash", "checkout", CHECKOUT),
        ("Bash", "outside_git", OUTSIDE_GIT),
        (
            "PowerShell",
            "checkout",
            [*(text for text in CHECKOUT if "\\\n" not in text), *TEXT_THAT_POWERSHELL_PRINTS],
        ),
    ],
)
def test_each_text_that_the_guard_refused_before_is_still_refused_but_for_the_named_ones(
    answer: Answer, tool: str, place: str, loosened: list[str]
) -> None:
    passed = [text for text in LISTED[place] if not answer(text, place, tool)]

    assert len(LISTED[place]) > 1000
    assert sorted(passed) == sorted(loosened)


@pytest.mark.parametrize(
    ("command", "reason"),
    [
        ('uv run pytest "$@"', "whole suite"),
        ('uv run pytest -q "$*"', "whole suite"),
        ('uv run pytest "$1" -q', "does not show"),
        ('uv run pytest "${@:1}" -q', "whole suite"),
        ('t() { ls "$@"; }; t x; uv run pytest "$@"', "whole suite"),
        ("cat > run.sh <<'EOF'\nuv run pytest \"$@\"\nEOF\nbash run.sh", "whole suite"),
        (f"python -m uv run pytest {OLD}", "unchanged test file"),
        (f"python -B uv run pytest {OLD}", "unchanged test file"),
        (f"uv run pytest {OLD} > {OLD}", "unchanged test file"),
        (f"touch {OLD}; uv run pytest {OLD}", "unchanged test file"),
        ('npm test "$(ls web)"', "npm test"),
    ],
)
def test_a_text_that_hides_what_it_runs_is_refused(
    answer: Answer, command: str, reason: str
) -> None:
    assert reason in answer(command, "checkout", "Bash")


@pytest.mark.parametrize(
    ("runner", "count", "reason"),
    [
        ("uv run pytest", 1, ""),
        ("uv run pytest", 2, "2 test files"),
        ("python -m unittest", 5, ""),
        ("python -m unittest", 6, "6 test files"),
    ],
)
def test_files_that_git_does_not_hold_are_counted(
    answer: Answer, runner: str, count: int, reason: str
) -> None:
    command = " ".join([runner, *(f"tests/{name}.py" for name in HELD[:count])])

    found = answer(command, "outside_git", "Bash")

    assert reason in found
    assert bool(found) == bool(reason)
