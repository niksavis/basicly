from __future__ import annotations

import json
import shutil
import subprocess  # nosec B404
import sys
import time
from pathlib import Path

import pytest

from tests.pace_home import SETTINGS, Home
from tests.pace_machine import cli

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the commands need a POSIX shell")


@pytest.fixture(params=["claude", "codex"])
def home(tmp_path: Path, request: pytest.FixtureRequest) -> Home:
    return Home(tmp_path / "home with space", request.param)


@pytest.fixture
def claude(tmp_path: Path) -> Home:
    return Home(tmp_path / "home", "claude")


def test_the_skill_names_a_command_that_runs(home: Home) -> None:
    home.verb("init", "--yes")
    (skill,) = home.root.rglob("SKILL.md")
    text = skill.read_text(encoding="utf-8")

    (command,) = {line.split("  #")[0].strip() for line in text.splitlines() if "--json" in line}

    assert "/kit/pace/cli.py" not in text
    shown = home.shell(command, b"")
    assert (shown.returncode, shown.stderr) == (0, b"") and b"basicly.pace.v1" in shown.stdout


def test_the_wrapped_status_line_prints_the_same_and_records(claude: Home) -> None:
    five = {"used_percentage": 40, "resets_at": int(time.time()) + 3600}
    status = json.dumps({"cost": "é", "rate_limits": {"five_hour": five}}).encode()
    before = claude.shell("bash ~/line.sh", status)
    claude.put({"statusLine": {"type": "command", "command": "bash ~/line.sh"}})

    claude.verb("init", "--yes")
    after = claude.shell(claude.value()["statusLine"]["command"], status)

    assert (after.returncode, after.stdout, after.stderr) == (3, before.stdout, before.stderr)
    assert after.stdout.endswith(b"second\n")
    assert b"5-hour: 40.0% used" in claude.run("show", "--host", "claude").stdout


def test_a_status_line_without_an_own_one_shows_the_pace(claude: Home) -> None:
    claude.verb("init", "--yes")

    shown = claude.shell(claude.value()["statusLine"]["command"], b"{}")

    assert (shown.returncode, shown.stdout) == (0, b"pace: unknown\n")


def test_the_hook_command_runs_and_never_blocks_when_the_kit_is_gone(home: Home) -> None:
    home.verb("init", "--yes")
    (hook,) = home.value()["hooks"]["UserPromptSubmit"][-1]["hooks"]
    asked = json.dumps({"session_id": "s", "hook_event_name": "UserPromptSubmit"}).encode()

    first = home.shell(hook["command"], asked)
    assert (first.returncode, first.stderr) == (0, b"")
    shutil.rmtree(home.root / ".local" / "share" / "basicly")

    assert home.shell(hook["command"], asked).returncode == 0


@pytest.mark.parametrize("own", [None, "bash ~/line.sh"])
@pytest.mark.parametrize("edit", ["~/bar.sh; {}", "{} | tr a-z A-Z"])
@pytest.mark.parametrize("both", [False, True])
def test_an_edited_status_line_is_never_lost(
    claude: Home, own: str | None, edit: str, both: bool
) -> None:
    if both:
        (claude.root / ".codex").mkdir()
        claude.run("init", "--host", "codex", "--yes")
    claude.put({} if own is None else {"statusLine": {"type": "command", "command": own}})
    claude.verb("init", "--yes")
    value = claude.value()
    value["statusLine"]["command"] = edit.format(value["statusLine"]["command"])
    claude.put(value)
    before = claude.files()

    assert claude.verb("init", "--yes").returncode == 0
    done = claude.verb("uninstall", "--yes")

    assert done.returncode == 1 and b"take that call out" in done.stderr
    assert claude.files() == before


def test_an_own_hook_that_calls_the_kit_stops_the_uninstall(home: Home) -> None:
    home.verb("init", "--yes")
    kit = home.root / ".local" / "share" / "basicly" / "pace" / "kit" / "cli.py"
    own = {"type": "command", "command": f"python3 '{kit}' show"}
    value = home.value()
    value["hooks"]["PostToolUse"][-1]["hooks"].append(own)
    home.put(value)

    assert home.verb("uninstall", "--yes").returncode == 1
    assert own in home.value()["hooks"]["PostToolUse"][-1]["hooks"]

    value["hooks"]["PostToolUse"][-1]["hooks"][-1] = {"type": "command", "command": "echo x"}
    home.put(value)
    assert home.verb("uninstall", "--yes").returncode == 0
    left = {"PostToolUse": [{"hooks": [{"type": "command", "command": "echo x"}]}]}
    assert home.value()["hooks"] == left


@pytest.mark.parametrize("name", ["o'brien", 'x"y', "a$b"])
@pytest.mark.parametrize("host", ["claude", "codex"])
def test_a_home_with_a_quote_works_and_comes_back(tmp_path: Path, host: str, name: str) -> None:
    home = Home(tmp_path / name, host)
    home.put(SETTINGS)
    before = home.files()

    home.verb("init", "--yes")
    (hook,) = home.value()["hooks"]["PostToolUse"][-1]["hooks"]
    assert home.shell(hook["command"], b"{}").stderr == b""
    assert b"nothing to change" in home.verb("init").stdout
    home.verb("uninstall", "--yes")

    assert home.files() == before


@pytest.mark.parametrize(
    "command",
    [
        "",
        "# off",
        "cat <<X\nhi\n",
        "read -r l; echo $l",
        "cat; exit 4",
        "echo '| ('",
        "echo $((1+1)",
        "[[ 1 == 1 ]] && echo yes",
    ],
)
@pytest.mark.parametrize("stdin", [b'{"a": 1}', b'{"a": 1}\n'])
@pytest.mark.parametrize("shell", ["sh", "bash"])
def test_any_status_line_command_gives_the_same_result(
    claude: Home, command: str, stdin: bytes, shell: str
) -> None:
    claude.put({"statusLine": {"type": "command", "command": command}})
    before = claude.shell(command, stdin, shell)

    claude.verb("init", "--yes")
    after = claude.shell(claude.value()["statusLine"]["command"], stdin, shell)

    assert (after.returncode, after.stdout) == (before.returncode, before.stdout)


def test_a_status_line_without_a_value_comes_back(claude: Home) -> None:
    claude.put({"statusLine": None, "b": 1})
    before = claude.files()

    claude.verb("init", "--yes")
    claude.verb("uninstall", "--yes")

    assert claude.files() == before


def test_the_windows_commands_check_that_the_kit_is_there(tmp_path: Path) -> None:
    for host in ("claude", "codex"):
        where = cli.pace_hosts.place(host, {}, "win32", Path("C:/Users/x"))
        found = cli.pace_hosts.handler(where, "C:/py/python.exe", "win32")

        assert "os.path.isfile" in " ".join([found["command"], *found.get("args", [])])
    gone = [sys.executable, "-c", cli.pace_hosts.GUARDED, str(tmp_path / "gone.py"), "hook"]
    assert subprocess.run(gone, check=False).returncode == 0  # nosec B603
