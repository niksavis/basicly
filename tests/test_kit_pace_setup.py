from __future__ import annotations

import json
import os
import shutil
import subprocess  # nosec B404
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from tests.pace_machine import KIT

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the commands need a POSIX shell")

OWN_HOOK = {"hooks": [{"type": "command", "command": "echo mine"}]}
SETTINGS: dict[str, Any] = {
    "model": "x",
    "statusLine": {"type": "command", "command": "bash ~/line.sh | cat", "padding": 1},
    "hooks": {"UserPromptSubmit": [OWN_HOOK]},
    "name": "é",
}
BOM = chr(0xFEFF)


class Home:
    def __init__(self, root: Path, host: str) -> None:
        self.root, self.host = root, host
        self.folder = root / (".claude" if host == "claude" else ".codex")
        self.folder.mkdir(parents=True)
        self.settings = self.folder / ("settings.json" if host == "claude" else "hooks.json")
        (root / "line.sh").write_text("cat | wc -c\necho second; exit 3\n", encoding="utf-8")
        self.env = {"PATH": os.environ["PATH"], "HOME": str(root)}

    def run(self, *args: str, stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(  # nosec B603
            [sys.executable, "-B", "-I", str(KIT / "cli.py"), *args],
            input=stdin,
            capture_output=True,
            env=self.env,
            timeout=30,
            check=False,
        )

    def verb(self, name: str, *more: str) -> subprocess.CompletedProcess[bytes]:
        return self.run(name, "--host", self.host, *more)

    def put(self, value: object, **style: Any) -> None:
        text = json.dumps(value, **{"indent": 2, "ensure_ascii": False, **style}) + "\n"
        self.settings.write_bytes(text.encode())

    def value(self) -> dict[str, Any]:
        return json.loads(self.settings.read_bytes())

    def files(self) -> dict[str, object]:
        found: dict[str, object] = {}
        for path in self.root.rglob("*"):
            name = str(path.relative_to(self.root))
            if path.is_symlink():
                found[name] = path.readlink()
            else:
                found[name] = path.read_bytes() if path.is_file() else "folder"
        return found

    def shell(self, command: str, stdin: bytes) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(  # nosec B603 B607
            ["sh", "-c", command],
            input=stdin,
            capture_output=True,
            env=self.env,
            timeout=30,
            check=False,
        )


@pytest.fixture(params=["claude", "codex"])
def home(tmp_path: Path, request: pytest.FixtureRequest) -> Home:
    return Home(tmp_path / "home with space", request.param)


@pytest.fixture
def claude(tmp_path: Path) -> Home:
    return Home(tmp_path / "home", "claude")


def test_init_shows_every_change_and_writes_nothing_without_yes(home: Home) -> None:
    home.put(SETTINGS)
    before = home.files()

    done = home.verb("init")

    shown = done.stdout.decode()
    assert done.returncode == 3
    assert "hooks.UserPromptSubmit" in shown and "hooks.PostToolUse" in shown
    assert ("from: bash ~/line.sh | cat" in shown) == (home.host == "claude")
    assert "SKILL.md" in shown and "--yes" in shown
    assert home.files() == before


@pytest.mark.parametrize(
    "style",
    [
        {},
        {"indent": 4},
        {"indent": "\t"},
        {"indent": None},
        {"ensure_ascii": True},
        {"separators": (" , ", " : ")},
    ],
)
def test_init_and_uninstall_leave_every_file_byte_for_byte(
    home: Home, style: dict[str, Any]
) -> None:
    home.put(SETTINGS, **style)
    before = home.files()

    assert home.verb("init", "--yes").returncode == 0
    assert home.verb("status").returncode == 0
    value = home.value()
    assert value["model"] == "x" and value["statusLine"]["padding"] == 1
    assert value["hooks"]["UserPromptSubmit"][0] == OWN_HOOK
    assert home.verb("uninstall", "--yes").returncode == 0

    assert home.files() == before
    assert home.verb("status").returncode == 1


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "{}\n",
        "{}",
        '{"hooks": {}}\n',
        '{\n  "hooks": {\n    "PostToolUse": []\n  }\n}\n',
        '{\r\n  "a": 1\r\n}\r\n',
        '{ "a": 1e3,\n "b": [ ] }',
        BOM + "{}",
    ],
)
def test_an_odd_or_missing_file_is_the_same_after_uninstall(home: Home, text: str | None) -> None:
    if text is not None:
        home.settings.write_bytes(text.encode())
    before = home.files()

    assert home.verb("init", "--yes").returncode == 0
    assert home.verb("uninstall", "--yes").returncode == 0

    assert home.files() == before


def test_the_skill_names_a_command_that_runs(home: Home) -> None:
    home.verb("init", "--yes")
    (skill,) = home.root.rglob("SKILL.md")
    text = skill.read_text(encoding="utf-8")

    (command,) = {line.split("  #")[0].strip() for line in text.splitlines() if "--json" in line}

    assert "/kit/pace/cli.py" not in text
    shown = home.shell(command, b"")
    assert (shown.returncode, shown.stderr) == (0, b"") and b"basicly.pace.v1" in shown.stdout


def test_a_second_init_changes_nothing(home: Home) -> None:
    home.put(SETTINGS)
    home.verb("init", "--yes")
    before = home.files()

    done = home.verb("init")

    assert done.returncode == 0 and b"nothing to change" in done.stdout
    assert home.files() == before


def test_a_later_change_of_the_person_stays_after_uninstall(home: Home) -> None:
    home.put(SETTINGS)
    home.verb("init", "--yes")
    home.put({**home.value(), "later": True})

    assert home.verb("init", "--yes").returncode == 0
    assert home.verb("uninstall", "--yes").returncode == 0

    expected = json.dumps({**SETTINGS, "later": True}, indent=2, ensure_ascii=False) + "\n"
    assert home.settings.read_text(encoding="utf-8") == expected


@pytest.mark.parametrize(
    "data",
    [
        b"{",
        b"[]",
        b'{"a": 1, "a": 2}',
        b'{"hooks": []}',
        b'{"hooks": {"PostToolUse": {}}}',
        b"\xff",
    ],
)
def test_a_wrong_settings_file_is_refused_and_nothing_changes(home: Home, data: bytes) -> None:
    home.settings.write_bytes(data)
    before = home.files()

    done = home.verb("init", "--yes")

    assert done.returncode == 1 and done.stderr.count(b"\n") == 1
    assert str(home.settings).encode() in done.stderr
    assert home.files() == before


def test_a_linked_settings_file_stays_a_link(home: Home) -> None:
    kept = home.root / "dotfiles" / "kept.json"
    kept.parent.mkdir()
    home.put(SETTINGS)
    home.settings.rename(kept)
    home.settings.symlink_to(kept)
    before = home.files()

    assert home.verb("init", "--yes").returncode == 0
    assert home.settings.is_symlink() and b"hook --host" in kept.read_bytes()
    assert home.verb("uninstall", "--yes").returncode == 0

    assert home.files() == before


@pytest.mark.parametrize("mode", [0o400, 0o000])
def test_a_file_without_access_gives_one_line_and_no_change(home: Home, mode: int) -> None:
    home.put(SETTINGS)
    home.verb("init", "--yes")
    if os.access(home.settings, os.W_OK) and os.geteuid() == 0:
        pytest.skip("root can write each file")
    before = home.files()
    for verb in ("init", "uninstall"):
        home.settings.chmod(mode)

        done = home.verb(verb, "--yes")

        home.settings.chmod(0o600)
        assert done.returncode == 1 and done.stderr.count(b"\n") == 1
        assert str(home.settings).encode() in done.stderr
        assert home.files() == before


def test_the_mode_of_the_file_stays(home: Home) -> None:
    home.put(SETTINGS)
    home.settings.chmod(0o640)

    home.verb("init", "--yes")

    assert home.settings.stat().st_mode & 0o777 == 0o640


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


def test_uninstall_removes_the_session_files_of_the_host(home: Home) -> None:
    before = home.files()
    home.verb("init", "--yes")
    (hook,) = home.value()["hooks"]["UserPromptSubmit"][-1]["hooks"]
    asked = json.dumps({"session_id": "s", "hook_event_name": "UserPromptSubmit"}).encode()
    home.shell(hook["command"], asked)
    state = home.root / ".local" / "state" / "basicly" / "usage-snapshots"
    assert list((state / "sessions").iterdir())

    home.verb("uninstall", "--yes")

    left = {name: body for name, body in home.files().items() if not name.startswith(".local")}
    assert left == {name: body for name, body in before.items() if not name.startswith(".local")}
    assert not (state / "sessions").exists()


def test_both_hosts_share_the_kit_until_the_last_one_goes(claude: Home) -> None:
    (claude.root / ".codex").mkdir()
    before = claude.files()
    for host in ("claude", "codex"):
        assert claude.run("init", "--host", host, "--yes").returncode == 0
    kit = claude.root / ".local" / "share" / "basicly" / "pace" / "kit" / "cli.py"

    claude.run("uninstall", "--host", "claude", "--yes")
    assert kit.is_file()
    claude.run("uninstall", "--host", "codex", "--yes")

    assert claude.files() == before


def test_a_foreign_skill_of_the_same_name_is_kept(claude: Home) -> None:
    skill = claude.folder / "skills" / "usage-pace" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("mine\n", encoding="utf-8")
    before = claude.files()

    done = claude.verb("init", "--yes")

    assert done.returncode == 1 and b"SKILL.md" in done.stderr
    assert claude.files() == before


def test_a_host_that_is_not_there_is_named(claude: Home) -> None:
    done = claude.run("init", "--host", "codex", "--yes")

    assert done.returncode == 1 and b".codex" in done.stderr
