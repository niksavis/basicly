from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages/basicly-tracker"
README = (PACKAGE / "README.md").read_text(encoding="utf-8")
EXAMPLE_ID = "clock-9r6z"
FENCE = re.compile(r"^```(sh|text)\n(.*?)^```$", re.MULTILINE | re.DOTALL)
SESSION_VARIABLES = ("BASICLY_", "CLAUDE", "CODEX", "COPILOT", "AI_AGENT", "GIT_")
pytestmark = pytest.mark.fresh_runtime


def _section(title: str) -> str:
    return README.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0]


def _commands(block: str) -> list[list[str]]:
    commands, pending = [], ""
    for line in block.replace("\\\n", " ").splitlines():
        pending = f"{pending}\n{line}" if pending else line
        try:
            commands.append(shlex.split(pending))
        except ValueError:
            continue
        pending = ""
    assert not pending, f"unclosed quote in the README: {pending}"
    return commands


def _states() -> dict[str, tuple[list[str], str]]:
    rows = [line.split("|")[1:-1] for line in _section("Local states").splitlines() if "|" in line]
    return {
        state.strip(): (shlex.split(command.strip(" `")), message.strip(" `"))
        for state, command, message, _next in rows[2:]
    }


@pytest.fixture(scope="module")
def environment(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    base = tmp_path_factory.mktemp("tracker-readme")
    subprocess.run(
        ["uv", "build", "--wheel", str(PACKAGE), "--out-dir", str(base / "dist")],
        capture_output=True,
        check=True,
    )
    env = {
        name: value for name, value in os.environ.items() if not name.startswith(SESSION_VARIABLES)
    }
    home = base / "home"
    home.mkdir()
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        GIT_CONFIG_GLOBAL=str(home / ".gitconfig"),
        GIT_CEILING_DIRECTORIES=str(base),
        UV_TOOL_DIR=str(base / "tools"),
        UV_TOOL_BIN_DIR=str(base / "bin"),
        PATH=f"{base / 'bin'}{os.pathsep}{os.environ['PATH']}",
    )
    wheel = next((base / "dist").glob("*.whl"))
    subprocess.run(
        ["uv", "tool", "install", "--python", sys.executable, str(wheel)],
        env=env,
        capture_output=True,
        check=True,
    )
    for key, value in (("user.name", "Reader"), ("user.email", "reader@example.com")):
        subprocess.run(["git", "config", "--global", key, value], env=env, check=True)
    return env


def _run(argv: list[str], *, cwd: Path, env: dict[str, str]) -> tuple[int, str]:
    program = shutil.which(argv[0], path=env["PATH"])
    assert program, argv[0]
    done = subprocess.run(
        [program, *argv[1:]],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    return done.returncode, done.stdout + done.stderr


def _repository(path: Path, env: dict[str, str]) -> Path:
    path.mkdir(parents=True)
    _run(["git", "init", "-q"], cwd=path, env=env)
    _run(["git", "commit", "-q", "--allow-empty", "-m", "initial"], cwd=path, env=env)
    return path


def test_the_local_life_cycle_runs_and_prints_what_the_readme_shows(
    tmp_path: Path, environment: dict[str, str]
) -> None:
    repository = _repository(tmp_path / "clock", environment)
    record, printed, shown = "", "", 0
    for kind, block in FENCE.findall(_section("Local mode from start to close")):
        if kind == "text":
            for line in block.replace(EXAMPLE_ID, record).splitlines():
                assert line.strip() in printed, (line, printed)
                shown += 1
            continue
        printed = ""
        for argv in _commands(block):
            code, output = _run(
                [part.replace(EXAMPLE_ID, record) for part in argv], cwd=repository, env=environment
            )
            assert code == 0, (argv, output)
            printed += output
            if argv[1] == "create":
                found = re.search(r'"record": "([^"]+)"', output)
                assert found, output
                record = found[1]
    assert record and shown
    code, output = _run(
        ["basicly-tracker", "show", ".basicly/ledger", record], cwd=repository, env=environment
    )
    assert code == 0 and '"status": "closed"' in output, output


def test_each_local_state_prints_its_message(tmp_path: Path, environment: dict[str, str]) -> None:
    states = _states()
    fresh = _repository(tmp_path / "fresh", environment)
    plain = tmp_path / "plain"
    plain.mkdir()

    def check(state: str, cwd: Path, expected: int) -> None:
        argv, message = states.pop(state)
        code, output = _run(argv, cwd=cwd, env=environment)
        assert code == expected and message in output, (state, code, output)

    check("No ledger yet", fresh, 1)
    check("No git repository", plain, 1)
    assert {path.name for path in plain.iterdir()} >= {".gitattributes", ".gitignore"}
    check("First run", fresh, 0)
    check("Second run", fresh, 0)
    _run(["git", "add", "-A"], cwd=fresh, env=environment)
    _run(["git", "commit", "-q", "-m", "tracker"], cwd=fresh, env=environment)
    _run(["git", "clone", "-q", str(fresh), str(tmp_path / "clone")], cwd=tmp_path, env=environment)
    check("Clone of a repository with a ledger", tmp_path / "clone", 0)
    assert not states, f"README states with no check: {sorted(states)}"
