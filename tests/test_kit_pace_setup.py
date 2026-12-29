from __future__ import annotations

import json
import os
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.pace_home import OWN_HOOK, SETTINGS, Home
from tests.pace_machine import KIT

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the commands need a POSIX shell")

BOM = chr(0xFEFF)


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


@pytest.mark.parametrize("held", ["0.81.7", None])
def test_status_names_an_older_copy_and_the_command(home: Home, held: str | None) -> None:
    home.put(SETTINGS)
    assert home.verb("init", "--yes").returncode == 0
    assert b"the same as this command" in home.verb("status").stdout
    copy = home.root / ".local/share/basicly/pace/kit/pin.py"
    if held is None:
        copy.unlink()
    else:
        copy.write_text(f'KIT_VERSION = "{held}"\n', encoding="utf-8")

    done = home.verb("status")

    assert done.returncode == 1
    shown = done.stdout.decode()
    assert (held or "a version before 0.81.9") in shown
    assert f"run 'basicly-pace init --host {home.host}'" in shown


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
    before = home.files()
    for verb in ("init", "uninstall"):
        home.settings.chmod(mode)
        if os.access(home.settings, os.W_OK):
            pytest.skip("this user can write each file")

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


@pytest.mark.parametrize("stop", ["init", "uninstall"])
def test_a_note_of_a_stopped_run_does_not_hide_the_original(home: Home, stop: str) -> None:
    home.put(SETTINGS, separators=(" , ", " : "))
    odd, before = home.settings.read_bytes(), home.files()
    home.verb("init", "--yes")
    home.settings.write_bytes(b'{ "other": [ 1,2 ] }' if stop == "init" else odd)
    if stop == "init":
        home.verb("init", "--yes")
        home.verb("uninstall", "--yes")
        assert home.settings.read_bytes() == b'{ "other": [ 1,2 ] }'
        home.settings.write_bytes(odd)
    home.verb("init", "--yes")

    assert home.verb("uninstall", "--yes").returncode == 0

    assert home.files() == before


def test_a_stopped_second_init_after_a_python_change_can_go_on(home: Home) -> None:
    home.put(SETTINGS, separators=(" , ", " : "))
    before = home.files()
    home.verb("init", "--yes")
    (skill,) = home.root.rglob("SKILL.md")
    code = (
        "import runpy, sys; sys.path.insert(0, sys.argv[1]); import pace_hosts; "
        "pace_hosts.interpreter = lambda: '/other/python3.14'; sys.argv = sys.argv[2:]; "
        "runpy.run_path(sys.argv[0], run_name='__main__')"
    )
    skill.parent.chmod(0o500)
    if os.access(skill.parent, os.W_OK):
        pytest.skip("this user can write each folder")
    asked = [str(KIT), str(KIT / "cli.py"), "init", "--host", home.host, "--yes"]
    stopped = subprocess.run(  # nosec B603
        [sys.executable, "-B", "-c", code, *asked], env=home.env, capture_output=True, check=False
    )
    assert stopped.returncode == 1
    skill.parent.chmod(0o755)

    assert home.verb("init", "--yes").returncode == 0
    assert b"/other/python3.14" not in home.settings.read_bytes()
    assert home.verb("uninstall", "--yes").returncode == 0

    assert home.files() == before


@pytest.mark.parametrize("text", ["{", "[]", "{}", '{"line": 3, "hooks": 1}'])
def test_a_damaged_note_is_refused_and_nothing_changes(home: Home, text: str) -> None:
    home.put(SETTINGS)
    home.verb("init", "--yes")
    (note,) = (home.root / ".local" / "share" / "basicly" / "pace").glob("*.json")
    note.write_text(text, encoding="utf-8")
    before = home.files()

    for verb in ("init", "uninstall", "status"):
        done = home.verb(verb, *([] if verb == "status" else ["--yes"]))

        assert done.returncode == 1 and done.stderr.count(b"\n") == 1
    assert home.files() == before

    note.unlink()
    assert b"note of init is gone" in home.verb("uninstall", "--yes").stderr


def test_two_settings_folders_do_not_mix(claude: Home) -> None:
    other = claude.root / "work"
    other.mkdir()
    (other / "settings.json").write_bytes(b"{ }")
    before = claude.files()
    first, second = dict(claude.env), {**claude.env, "CLAUDE_CONFIG_DIR": str(other)}
    for env in (first, second):
        claude.env = env
        assert claude.verb("init", "--yes").returncode == 0

    claude.env = first
    claude.verb("uninstall", "--yes")
    claude.env = second
    assert claude.verb("status").returncode == 0
    claude.verb("uninstall", "--yes")

    assert claude.files() == before


def test_a_failed_init_can_be_taken_back(claude: Home) -> None:
    claude.put(SETTINGS)
    before = claude.files()
    skills = claude.folder / "skills"
    skills.mkdir(mode=0o500)
    if os.access(skills, os.W_OK):
        pytest.skip("this user can write each folder")

    assert claude.verb("init", "--yes").returncode == 1
    assert claude.verb("uninstall", "--yes").returncode == 0

    skills.rmdir()
    assert claude.files() == before


LONE = b'{ "a":"' + bytes([0x5C]) + b'ud800" , "b": "' + "é".encode() + b'"}'


@pytest.mark.parametrize("data", [b'{"a": 1e400}', b'{"a": NaN}', LONE])
def test_a_value_that_cannot_be_written_back_is_refused(home: Home, data: bytes) -> None:
    home.settings.write_bytes(data)
    before = home.files()

    done = home.verb("init", "--yes")

    assert done.returncode == 1 and done.stderr.count(b"\n") == 1
    assert home.files() == before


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
