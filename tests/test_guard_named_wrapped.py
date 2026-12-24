from __future__ import annotations

import importlib.util
import json
import os
import shlex
import sys
from pathlib import Path
from types import ModuleType

import pytest

HOOKS = Path(__file__).resolve().parents[1] / ".basicly" / "core" / "hooks"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("basicly_guard_wrapped_test", HOOKS / "guard.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load()
CHECKS = tuple(one for one in guard.PRE_CHECKS if one.check_id == "local-test-guard")


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    sys.modules["guard_named"].named_tests.cache_clear()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "docs").mkdir()
    _marked(tmp_path, "make", "e2e")
    return tmp_path


def _ask(command: str, folder: str | None) -> tuple[int, str]:
    payload: dict[str, object] = {"tool_name": "Bash", "tool_input": {"command": command}}
    found = guard.evaluate(CHECKS, payload | ({"cwd": folder} if folder else {}))
    return found.code, found.err


def _answer(command: str, cwd: Path) -> str:
    code, text = _ask(command, str(cwd))
    assert "local-test-guard failed" not in text
    return text if code == 2 else ""


def _marked(project: Path, *command: str) -> None:
    text = f"[[verify.checks]]\nname = 'one'\ncommand = {json.dumps(command)}\n"
    (project / "basicly.toml").write_text(
        text + "modes = ['full']\ntest_run = true\n", encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("check", "commands"),
    [
        ("timeout 600 tox", ["timeout 600 tox", "tox", "timeout 300 tox", "uv run tox"]),
        ("env CI=1 tox", ["env CI=1 tox", "tox", "CI=1 tox"]),
        ("taskset -c 0-3 make e2e", ["make e2e", "taskset -c 0-7 make e2e -j8"]),
        ("env -C docs make sub", ["env -C docs make sub", "cd docs && make sub"]),
        ("nice -n 5 uv run --directory docs nox", ["cd docs && nox"]),
        ("sudo CI=1 make e2e", ["sudo CI=1 make e2e", "sudo make e2e", "make e2e"]),
        ("timeout 60 bash -c 'make a; make b'", ["bash -c 'make a; make b'"]),
        ("xargs -n 1 make", ["xargs -n 1 make"]),
    ],
)
def test_a_program_before_the_command_of_the_check_does_not_change_the_answer(
    project: Path, check: str, commands: list[str]
) -> None:
    _marked(project, *shlex.split(check))

    assert [text for text in commands if "'one'" not in _answer(text, project)] == []


@pytest.mark.parametrize(
    ("check", "command"),
    [
        ("env -C docs make sub", "make sub"),
        ("timeout 600 tox", "timeout 600 tox -e lint"),
        ("timeout 60 bash -c 'make a; make b'", "make a"),
        ("xargs -n 1 make", "make"),
    ],
)
def test_a_part_of_a_wrapped_check_passes(project: Path, check: str, command: str) -> None:
    _marked(project, *shlex.split(check))

    assert _answer(command, project) == ""


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the folder of a process")
@pytest.mark.parametrize("folder", [None, "docs"])
def test_a_deleted_process_folder_keeps_every_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str | None
) -> None:
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()

    for command in ("uv run pytest", "python -m unittest", "cd docs && python3 -m unittest; ls"):
        assert _ask(command, folder)[0] == 2
    assert _ask("ls", folder) == (0, "")


def test_a_script_that_nests_too_deep_hides_no_later_run(project: Path) -> None:
    (project / "weird.sh").write_text("(" * 3000 + "\n", encoding="utf-8")

    assert "whole suite" in _answer("bash weird.sh; python -m unittest", project)


@pytest.mark.parametrize("name", ["named_case", "named_tests"])
def test_a_fault_in_the_named_checks_keeps_the_other_refusals(
    project: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    def fault(*_: object) -> str:
        raise RuntimeError

    monkeypatch.setattr(sys.modules["guard_runs"], "named_case", fault)
    if name == "named_tests":
        monkeypatch.setattr(sys.modules["guard_tests"], name, fault)

    assert "whole suite" in _answer("uv run pytest", project)
    assert "whole suite" in _answer("python -m unittest", project)
