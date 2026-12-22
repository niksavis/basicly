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
guard_runs = sys.modules["guard_runs"]
Memory = _load("guard_memory").Memory
read_program = _load("guard_programs").read_program
read_commands = _load("guard_words").read_commands

NEW, OLD = "tests/test_new1.py", "tests/test_old1.py"
CMD = 'cmd = ["uv", "run", "pytest"]'


@pytest.fixture(autouse=True)
def _checkout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    for name in (NEW, OLD):
        (tmp_path / name).write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)


def _case(*lines: str) -> str:
    memory = Memory()
    read_program("\n".join(["import subprocess", *lines]), memory)
    place = guard_runs.Place(Path(), guard_tests.lt_facts())
    place.changed, place.planned = frozenset({NEW}), frozenset()
    return guard_runs.refusal(memory, place)[0]


@pytest.mark.parametrize(
    "lines",
    [
        [f'for x in subprocess.run(["pytest", "{NEW}"]).stdout.split():', "    print(x)"],
        [f'[x for x in subprocess.run(["pytest", "{NEW}"]).stdout.split() if x]'],
        ["def t(path):", '    subprocess.run(["pytest", path])', f't("{NEW}")'],
        [f'subprocess.run(["pytest", str(ROOT / "{NEW}")])'],
        [f'T = Path("{NEW}")', 'subprocess.run(["pytest", str(T)])'],
        [CMD, f'cmd.append("{NEW}")', "subprocess.run(cmd)"],
        [CMD, f'cmd += ["{NEW}"]', "subprocess.run(cmd)"],
        ["import pytest, sys", "pytest.main(sys.argv[1:])"],
        [CMD, f'cmd.insert(3, "{NEW}")', "subprocess.run(cmd)"],
        [f'Path("{OLD}").write_text("x")', f'subprocess.run(["pytest", "{OLD}"])'],
        [f'open("{OLD}", "w").write("x")', f'subprocess.run(["pytest", "{OLD}"])'],
        ["import psutil", f'psutil.Process(); subprocess.run(["pytest", "{NEW}"])'],
    ],
)
def test_a_program_that_starts_one_test_once_is_allowed(lines: list[str]) -> None:
    assert _case(*lines) == ""


@pytest.mark.parametrize(
    ("lines", "case"),
    [
        ([CMD, f'cmd.append("{OLD}")', "subprocess.run(cmd)"], "unchanged"),
        ([CMD, 'cmd.append("-q")', "subprocess.run(cmd)"], "whole suite"),
        (['T = Path("tests") / "test_old1.py"', 'subprocess.run(["pytest", T])'], "unchanged"),
        (["for n in range(3):", f'    subprocess.run(["pytest", "{NEW}"])'], "in a loop"),
        ([f'[subprocess.run(["pytest", "{NEW}"]) for n in range(3)]'], "in a loop"),
        ([f'while subprocess.run(["pytest", "{NEW}"]).returncode:', "    pass"], "in a loop"),
    ],
)
def test_a_program_that_repeats_or_widens_a_run_is_refused(lines: list[str], case: str) -> None:
    assert case in _case(*lines)


@pytest.mark.parametrize(
    "command",
    [
        "printf 'x = 1' > {new}; pytest {new}",
        "echo 'x = 1' >> {old}; pytest {old}",
        "echo 'x = 1' | tee {new}; pytest {new}",
        "cat > {root}/{new} <<'EOF'\nx = 1\nEOF\ncd {root} && pytest {new}",
        "printf 'x = 1' > {new}; pytest {root}/{new}",
        "cd tests && printf 'x = 1' > test_brand.py; cd .. && pytest {new}",
        "cp /tmp/test_brand.py tests/ && pytest {new}",
        "bash -c 'printf x > {new}'; pytest {new}",
    ],
)
def test_a_file_that_the_same_call_writes_counts_as_changed(tmp_path: Path, command: str) -> None:
    text = command.format(new="tests/test_brand.py", old=OLD, root=tmp_path)
    found = []
    for words in (text, f"pytest {OLD} > out.txt"):
        place = guard_runs.Place(tmp_path, guard_tests.lt_facts())
        place.changed, place.planned = frozenset(), frozenset()
        found.append(guard_runs.refusal(read_commands(words), place)[0])

    assert found[0] == ""
    assert "unchanged test file" in found[1]


def test_a_program_that_nests_too_deep_is_no_reason_to_refuse() -> None:
    assert _case("x = " + " + ".join(["'a'"] * 3000)) == ""
