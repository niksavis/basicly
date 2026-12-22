from __future__ import annotations

import contextlib
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

HOOKS = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "hooks"
OLD = "tests/test_old.py"
NEW = "tests/test_new.py"
UNITS = [f"unit{letter}" for letter in "abcdef"]
SIX = " ".join(f"tests/test_{name}.py" for name in UNITS)

LIFTED = {
    "help": "uv run pytest --help",
    "a changed file by its absolute path": f"uv run pytest {{ROOT}}/{NEW} -q",
    "six files named after changed modules": f"uv run pytest {SIX} -q -n 4",
}
ALSO_LIFTED = [
    "python -m pytest -h | head -5",
    "pytest --version 2>&1 | tail -n 3",
    "cd {ROOT} && uv run pytest -V",
    f"cd {{ROOT}}/ && python3 -m pytest {{ROOT}}/{NEW}::test_one {NEW} -k one 2>&1",
]
DOUBTS = {
    "a file that the call writes": f"cat > {OLD} <<'EOF'\nx = 1\nEOF\nuv run pytest {OLD}",
    "a new file that the call writes": "echo x > tests/test_brand.py; pytest tests/test_brand.py",
    "a file that a condition writes": f"ls &&\necho x > {OLD}\npytest {OLD}",
    "a redirect that fails": f"cat < missing.txt > {OLD}; pytest {OLD}",
    "a heredoc with a joined end word": ("pytest --help; cat <<'EOF'x\nEOFx\npytest tests\nEOF"),
    "a program that starts the tests": "pytest --help; rg --pre pytest x tests",
    "help and another command": "pytest --help; ls",
    "help on two lines": "pytest --help\npytest",
    "help in a quote": "pytest '--help'",
    "help into a program": "pytest --help | sh",
    "a file with the name of a module": "pytest tests/unita.py",
    "six files with the names of modules": "pytest " + SIX.replace("test_", ""),
    "a folder above a link": f"cd ./link/.. && pytest {SIX}",
    "a word with an equals sign": f"pytest {{ROOT}}/{NEW} x=y",
    "words after two dashes": f"pytest {{ROOT}}/{NEW} -- -k tests",
    "six files for one module": "pytest " + " ".join(f"tests/{n}/test_unita.py" for n in range(6)),
    "six files of another folder": "pytest " + " ".join(f"{{OTHER}}/{one}" for one in SIX.split()),
    "a link by its absolute path": "pytest {ROOT}/tests/test_link.py",
    "a folder behind a link": f"cd {{ROOT}}/../linked && pytest {SIX}",
    "a folder that is a link": f"cd {{LINKED}} && pytest {SIX}",
    "an option that reads a configuration": f"pytest {{ROOT}}/{NEW} -c x.ini",
    "an option that adds arguments": f"pytest {{ROOT}}/{NEW} -oaddopts=tests",
    "a path that looks like an option": "pytest {ROOT}/-k tests",
    "a very long call": f"pytest {{ROOT}}/{NEW}" + f" {NEW}" * 400,
    "the home folder": f"cd && uv run pytest {OLD}",
    "a changed absolute path and an unchanged file": f"uv run pytest {{ROOT}}/{NEW} {OLD}",
    "help with a folder": "uv run pytest --help tests",
    "help after a file": f"uv run pytest {OLD} --help",
    "help as the value of a flag": "uv run pytest -k --help",
    "help of another runner": "npm test --help",
    "help and then a suite": "uv run pytest --help; uv run pytest",
    "a variable": f"F={OLD}; echo x > $F; uv run pytest {OLD}",
    "a stale variable": f'F={NEW}; F+=" tests"; uv run pytest $F',
    "a variable of another shell": f"F={NEW}; bash -c 'uv run pytest $F'",
    "a positional parameter": 'uv run pytest "$@"',
    "a substitution": f"echo x > {OLD}; echo $(date); uv run pytest {OLD}",
    "backticks": f"echo x > {OLD}; echo `date`; uv run pytest {OLD}",
    "a function": 't() {\nuv run pytest "$@"\n}\nt',
    "a loop": f"echo x > {OLD}; for t in a; do\nuv run pytest {OLD}\ndone",
    "a condition": f"if ls; then echo x > {OLD}; fi; uv run pytest {OLD}",
    "a wrapper": f"echo x > {OLD}; timeout 60 pytest {OLD}",
    "an empty environment": "env - pytest --help",
    "an assignment": f"echo x > {OLD}; A=1 pytest {OLD}",
    "a folder that is missing": f"cd nowhere; uv run pytest {OLD}",
    "a folder that is computed": f'cd "$(git rev-parse --show-toplevel)"; uv run pytest {OLD}',
    "a later change of the folder": f"echo x > {OLD}; cd tests; uv run pytest {OLD}",
    "the folder before": f"cd tests && ls; cd - && uv run pytest {NEW}",
    "a write that may not run": f"ls && echo x > {OLD}; uv run pytest {OLD}",
    "a write after a failure": f"ls || echo x > {OLD}; uv run pytest {OLD}",
    "a write in a pipe": f"echo x | cat > {OLD}; uv run pytest {OLD}",
    "an added line": f"echo x >> {OLD}; uv run pytest {OLD}",
    "a write after the run": f"uv run pytest {OLD} > {OLD}",
    "a quoted arrow": f"echo '>' {OLD}; uv run pytest {OLD}",
    "an arrow in a text": f"echo 'a > {OLD}'; uv run pytest {OLD}",
    "a heredoc that the shell reads": f"cat > {OLD} <<EOF\nx\nEOF\nuv run pytest {OLD}",
    "a heredoc text with an arrow": f"cat <<'EOF'\n EOF\necho x > {OLD}\nEOF\npytest {OLD}",
    "a file taken back": f"echo x > {OLD}; git checkout {OLD}; uv run pytest {OLD}",
    "an editor": f"sed -i s/a/b/ {OLD} && uv run pytest {OLD}",
    "a copy": f"cp a.py {OLD}; uv run pytest {OLD}",
    "a written file and a folder": f"echo x > {OLD}; uv run pytest {OLD} tests",
    "a written file and an unchanged one": f"echo x > {OLD}; pytest {OLD} tests/test_held.py",
    "a list of files": "echo x > tests/test_*.py; uv run pytest tests/test_*.py",
    "an unchanged file by its absolute path": f"uv run pytest {{ROOT}}/{OLD}",
    "an absolute path from another folder": f"cd /; uv run pytest {{ROOT}}/{OLD}",
    "a computed absolute path": f"uv run pytest $PWD/{NEW}",
    "six files and an unchanged one": f"uv run pytest {SIX} {OLD}",
    "six files and a missing one": f"uv run pytest {SIX} tests/test_gone.py",
    "a job in the background": f"uv run pytest {NEW} &",
    "a comment": f"uv run pytest {NEW} # note",
    "a square bracket": f"uv run pytest '{NEW}::test_one[a=1]'",
}


@pytest.fixture(scope="module")
def guard() -> ModuleType:
    sys.path.insert(0, str(HOOKS))
    try:
        return importlib.import_module("guard")
    finally:
        sys.path.remove(str(HOOKS))


@pytest.fixture(scope="module")
def root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    top = tmp_path_factory.mktemp("places")
    folder = top / "lane"
    copies = [f"tests/{number}/test_unita.py" for number in range(6)]
    held = [OLD, "tests/test_held.py", *SIX.split(), *copies]
    for path in SIX.split():
        (top / "other" / path).parent.mkdir(parents=True, exist_ok=True)
        (top / "other" / path).write_text("x = 1\n", encoding="utf-8")
    for path in (*held, *(f"{part}/{name}.py" for name in UNITS for part in ("src", "tests"))):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text("x = 1\n", encoding="utf-8")
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for step in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
        subprocess.run(["git", *who, *step], cwd=folder, check=True, capture_output=True, env=env)
    for path in (NEW, *(f"src/{name}.py" for name in UNITS)):
        (folder / path).write_text("x = 2\n", encoding="utf-8")
    with contextlib.suppress(OSError):
        (folder / "link").symlink_to(top / "other/tests")
        (top / "linked").symlink_to(folder)
        (folder / "tests/test_link.py").symlink_to(folder / OLD)
    return folder


def _said(guard: ModuleType, root: Path, command: str, tool: str = "Bash") -> str:
    text = command.replace("{ROOT}", root.as_posix())
    for name in ("other", "linked"):
        text = text.replace(f"{{{name.upper()}}}", (root.parent / name).as_posix())
    payload = {"tool_name": tool, "tool_input": {"command": text}, "cwd": str(root)}
    checks = tuple(one for one in guard.PRE_CHECKS if one.check_id == "local-test-guard")
    return guard.evaluate(checks, payload).err


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.delenv("BASICLY_HOLDER", raising=False)


@pytest.mark.parametrize("command", [*LIFTED.values(), *ALSO_LIFTED])
def test_a_named_exception_passes(guard: ModuleType, root: Path, command: str) -> None:
    assert _said(guard, root, command) == ""


@pytest.mark.parametrize("command", LIFTED.values(), ids=LIFTED)
def test_the_first_check_refuses_an_exception_when_nothing_lifts_it(
    guard: ModuleType, root: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    monkeypatch.setattr(sys.modules["guard_tests"], "lifted", lambda *_: False)

    assert "refusing pytest" in _said(guard, root, command)


def test_an_error_while_an_exception_is_judged_keeps_the_refusal(
    guard: ModuleType, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> bool:
        raise UnicodeDecodeError("utf-8", b"x", 0, 1, "bad")

    monkeypatch.setattr(sys.modules["guard_tests"], "lifted", broken)

    assert [text for text in LIFTED.values() if not _said(guard, root, text)] == []


@pytest.mark.parametrize("command", LIFTED.values(), ids=LIFTED)
def test_powershell_has_no_exception(guard: ModuleType, root: Path, command: str) -> None:
    assert "refusing pytest" in _said(guard, root, command, "PowerShell")


@pytest.mark.parametrize("command", DOUBTS.values(), ids=DOUBTS)
def test_in_doubt_the_refusal_stays(guard: ModuleType, root: Path, command: str) -> None:
    assert "local-test-guard: refusing" in _said(guard, root, command)


def test_a_refusal_of_the_first_check_stays_when_the_reader_finds_nothing(
    guard: ModuleType, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys.modules["guard_tests"], "added_refusal", lambda *_: ("", ""))
    cases = json.loads((HOOKS / "fixtures/local-test-guard.json").read_text("utf-8"))
    named = [case for case in cases if case["name"].startswith("script test: a local test set")]
    refused = [case["payload"]["tool_input"]["command"] for case in named]

    assert len(refused) > 15
    assert [text for text in [*refused, *DOUBTS.values()] if not _said(guard, root, text)] == []
