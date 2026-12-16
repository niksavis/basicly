from __future__ import annotations

import json
import time
import tomllib
from pathlib import Path

import pytest

from tests.pace_machine import DAY, Machine, cli

config = cli.pace_config


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return Machine(tmp_path)


def _file(machine: Machine, text: str) -> Path:
    target = config.place(machine.env)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def test_without_a_file_the_defaults_apply_and_settings_says_so(machine: Machine) -> None:
    done = machine.run("settings")

    shown = done.stdout.decode()
    assert done.returncode == 0
    assert shown.startswith("# defaults; no file at ")
    assert tomllib.loads(shown) == {
        "target": 100.0,
        "hold": 90.0,
        "wrap_up": 95.0,
        "weekly_guard": 50.0,
        "weekly_stop": 95.0,
        "save_s": 900,
        "max_age_s": 600,
        "codex_max_age_s": 21600,
    }


def test_the_file_changes_the_advice_of_show(machine: Machine) -> None:
    weekly = {"used_percentage": 96.0, "resets_at": int(time.time()) + DAY}
    status = json.dumps({"rate_limits": {"seven_day": weekly}}).encode()
    assert machine.run("record", "--host", "claude", stdin=status).returncode == 0
    assert b"advice: finish" in machine.run("show").stdout

    _file(machine, "weekly_stop = 98\n")

    assert b"advice: hold" in machine.run("show").stdout


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("target", "80"),
        ("hold", "70"),
        ("wrap_up", "98"),
        ("weekly_guard", "40"),
        ("weekly_stop", "99.8"),
        ("save_s", "600"),
        ("max_age_s", "300"),
        ("codex_max_age_s", "3600"),
    ],
)
def test_each_setting_can_be_set_alone(machine: Machine, name: str, value: str) -> None:
    extra = "hold = 80\n" if name == "target" else ""
    target = _file(machine, f"{name} = {value}\n{extra}")

    shown = machine.run("settings").stdout.decode()

    assert shown.startswith(f"# read from {target}")
    assert tomllib.loads(shown)[name] == float(value)


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("wrap_up = 120\n", ["wrap_up", "120", "at most 100"]),
        ('wrap_up = "95"\n', ["wrap_up", "'95'", "at most 100"]),
        ("save_s = 0\n", ["save_s", "0", "above 0"]),
        ("weekly_stopp = 98\n", ["weekly_stopp", "known: target, hold"]),
        ("target = 80\n", ["hold 90", "target 80"]),
        ("weekly_stop = 40\n", ["weekly_guard 50", "weekly_stop 40"]),
        ("weekly_guard = 96\n", ["weekly_guard 96", "weekly_stop 95"]),
        ("target = 40\nhold = 40\n", ["weekly_guard 50", "target 40"]),
        (f"save_s = 1{'0' * 309}\n", ["save_s", "at most 604800"]),
        (f"hold = {'[' * 5000}\n", ["not valid TOML"]),
        ("[claude]\nhold = 80\n", ["unknown setting claude"]),
        ("hold = \n", ["not valid TOML", "line 1"]),
    ],
)
def test_a_wrong_file_is_refused_by_name_and_gives_no_advice(
    machine: Machine, text: str, parts: list[str]
) -> None:
    target = _file(machine, text)

    for verb in ("show", "settings"):
        done = machine.run(verb)

        error = done.stderr.decode()
        assert (done.returncode, done.stdout) == (2, b"")
        assert str(target) in error and error.count("\n") == 1
        assert all(part in error for part in parts), error


def test_a_named_file_must_exist_and_wins_over_the_default_place(
    machine: Machine, tmp_path: Path
) -> None:
    _file(machine, "hold = 70\n")
    named = tmp_path / "other.toml"
    machine.env["BASICLY_PACE_CONFIG"] = str(named)

    missing = machine.run("show")
    assert missing.returncode == 2 and b"BASICLY_PACE_CONFIG" in missing.stderr

    named.write_text("hold = 60\n", encoding="utf-8")
    assert tomllib.loads(machine.run("settings").stdout.decode())["hold"] == 60


def test_record_works_with_a_wrong_settings_file(machine: Machine) -> None:
    _file(machine, "hold = \n")

    assert machine.run("record", "--host", "claude", stdin=b"{}").returncode == 0


@pytest.mark.parametrize(
    ("environ", "platform", "expected"),
    [
        ({"XDG_CONFIG_HOME": "/c"}, "linux", "/c/basicly/pace.toml"),
        ({"XDG_CONFIG_HOME": "relative"}, "linux", "/h/.config/basicly/pace.toml"),
        ({}, "darwin", "/h/.config/basicly/pace.toml"),
        ({"APPDATA": "/r"}, "win32", "/r/basicly/pace.toml"),
        ({}, "win32", "/h/AppData/Roaming/basicly/pace.toml"),
    ],
)
def test_the_default_place_follows_the_platform(
    environ: dict[str, str], platform: str, expected: str
) -> None:
    assert config.place(environ, platform, Path("/h")) == Path(expected)
