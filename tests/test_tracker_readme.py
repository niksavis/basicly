from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.printed_commands import shell_commands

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
    return [shlex.split(command) for _at, command in shell_commands(block)]


def _states() -> dict[str, tuple[list[str], int, str]]:
    rows = [line.split("|")[1:-1] for line in _section("Local states").splitlines() if "|" in line]
    return {
        state.strip(): (shlex.split(command.strip(" `")), int(code), message.strip(" `"))
        for state, command, code, message, _next in rows[2:]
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


def _life_cycle(repository: Path, environment: dict[str, str]) -> str:
    _repository(repository, environment)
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
    return record


def test_the_local_life_cycle_runs_and_prints_what_the_readme_shows(
    tmp_path: Path, environment: dict[str, str]
) -> None:
    _life_cycle(tmp_path / "clock", environment)


def test_the_agent_prompt_installs_configures_and_uses_the_tracker(
    tmp_path: Path, environment: dict[str, str]
) -> None:
    prompt = FENCE.findall(_section("Install with a coding agent"))[0][1]
    install = _commands(FENCE.findall(_section("Install"))[0][1])[0]
    lines = [line.strip() for line in prompt.splitlines()]
    commands = [shlex.split(line) for line in lines if line.startswith(("uv ", "basicly-tracker "))]

    assert (
        "https://github.com/niksavis/basicly/blob/main/packages/basicly-tracker/README.md" in lines
    )
    assert [line.split(".")[1].strip() for line in lines if re.match(r"\d\. ", line)] == [
        "Install",
        "Configure",
        "Use",
        "See",
    ]
    assert commands == [
        install,
        ["basicly-tracker", "init", "--scope", "project"],
        ["basicly-tracker", "config", ".basicly/ledger", "set", "prefix", "PREFIX"],
        ["basicly-tracker", "ready", ".basicly/ledger"],
        ["basicly-tracker", "serve", ".basicly/ledger"],
    ]
    assert "import" not in prompt

    repository = _repository(tmp_path / "clock", environment)
    for argv in commands[1:-1]:
        code, output = _run(
            [part.replace("PREFIX", "demo") for part in argv], cwd=repository, env=environment
        )
        assert code == 0, (argv, output)
    code, output = _run(
        ["basicly-tracker", "config", ".basicly/ledger"], cwd=repository, env=environment
    )
    assert code == 0 and '"demo"' in output, output


def test_each_local_state_prints_its_message(tmp_path: Path, environment: dict[str, str]) -> None:
    states = _states()
    bounded = {**environment, "GIT_CEILING_DIRECTORIES": str(tmp_path)}
    fresh = _repository(tmp_path / "fresh", bounded)
    plain = tmp_path / "plain"
    plain.mkdir()

    def check(state: str, cwd: Path) -> str:
        argv, expected, message = states.pop(state)
        code, output = _run(argv, cwd=cwd, env=bounded)
        assert code == expected and message in output, (state, code, output)
        return output

    check("No ledger yet", fresh)
    assert "git init" in check("No git repository", plain)
    assert not list(plain.iterdir())
    code, output = _run(["basicly-tracker", "init", "--sandbox"], cwd=plain, env=bounded)
    assert code == 1 and "git init" in output, (code, output)
    assert not list(plain.iterdir())
    _run(["git", "init", "-q"], cwd=plain, env=bounded)
    code, output = _run(["basicly-tracker", "init", "--scope", "project"], cwd=plain, env=bounded)
    assert code == 0, output
    assert "created the ledger" in check("First run", fresh)
    assert "created the ledger" not in check("Second run", fresh)
    record = _life_cycle(tmp_path / "clock", bounded)
    code, output = _run(["git", "clone", "-q", "clock", "clone"], cwd=tmp_path, env=bounded)
    assert code == 0, output
    cloned = check("Clone of a repository with a ledger", tmp_path / "clone")
    assert "created the ledger" not in cloned
    code, output = _run(
        ["basicly-tracker", "show", ".basicly/ledger", record], cwd=tmp_path / "clone", env=bounded
    )
    assert code == 0 and '"status": "closed"' in output, output
    assert not states, f"README states with no check: {sorted(states)}"
