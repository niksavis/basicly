from __future__ import annotations

import io
import json
import time
from pathlib import Path

import pytest

from tests.pace_machine import DAY, HOUR, NOW, ROOT, Machine, cli, load, window

orch_snapshot = load(
    ROOT / ".basicly" / "core" / "kit" / "orch" / "orch_pace" / "snapshot.py",
    "orch_snapshot_for_pace",
)


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return Machine(tmp_path)


def test_record_keeps_the_readings_and_show_measures_the_burn(machine: Machine) -> None:
    for at, used in ((NOW - 1800, 40.0), (NOW - 600, 46.0), (NOW, 50.0)):
        reading = {"five_hour": {"used_percentage": used, "resets_at": NOW + 2 * HOUR}}
        assert machine.record(reading, now=at) == 0

    (five,) = machine.host("claude")["windows"]

    assert five["burn_percent_per_hour"] == pytest.approx(20.0)
    assert [p.name for p in machine.state.iterdir()] == ["pace-claude.json"]


def test_an_idle_session_cannot_lower_the_recorded_percent(machine: Machine) -> None:
    for at, used in ((NOW - 300, 60.0), (NOW, 20.0)):
        machine.record({"seven_day": {"used_percentage": used, "resets_at": NOW + DAY}}, now=at)

    (weekly,) = machine.host("claude")["windows"]

    assert (weekly["used_percent"], weekly["read_at"]) == (60.0, NOW - 300)


def test_the_window_of_another_account_counts_after_ten_minutes(machine: Machine) -> None:
    machine.record({"seven_day": {"used_percentage": 20.0, "resets_at": NOW + 6 * DAY}})
    new = {"seven_day": {"used_percentage": 97.0, "resets_at": NOW + 2 * DAY}}

    machine.record(new, now=NOW + 300)
    assert machine.host("claude", now=NOW + 300)["windows"][0]["used_percent"] == 20.0

    machine.record(new, now=NOW + 660)
    assert machine.host("claude", now=NOW + 660)["windows"][0]["used_percent"] == 97.0


def test_a_percent_that_fell_inside_a_window_is_unknown(machine: Machine) -> None:
    for ago, used in ((20, 60.0), (5, 10.0), (0, 11.0)):
        limits = {"five_hour": {"used_percentage": used, "resets_at": NOW + 2 * HOUR}}
        machine.record(limits, now=NOW - ago * 60)

    assert machine.host("claude")["state"] == "unknown"


def test_one_idle_reading_between_two_higher_ones_makes_no_burn(machine: Machine) -> None:
    steps = [(40, 60.0), (25, 40.0), (20, 60.5), (10, 60.5), (0, 61.0)]
    for ago, used in steps:
        limits = {"five_hour": {"used_percentage": used, "resets_at": NOW + 2 * HOUR}}
        machine.record(limits, now=NOW - ago * 60)

    (five,) = machine.host("claude")["windows"]

    assert five["used_percent"] == 61.0
    assert five["burn_percent_per_hour"] == pytest.approx(1.5)


def test_a_future_reading_of_another_writer_hides_no_fresh_one(machine: Machine) -> None:
    ahead = window(30.0, NOW + 2 * DAY, read=NOW + HOUR)
    machine.document("statusline", windows={"seven_day": ahead})
    machine.record({"seven_day": {"used_percentage": 97.0, "resets_at": NOW + 2 * DAY}})

    found = machine.host("claude")

    assert (found["advice"], found["windows"][0]["used_percent"]) == ("finish", 97.0)


def test_a_reading_from_a_clock_that_ran_ahead_is_replaced(machine: Machine) -> None:
    limits = {"seven_day": {"used_percentage": 20.0, "resets_at": NOW + 6 * DAY}}
    machine.record(limits, now=NOW + DAY)

    machine.record(limits, now=NOW)

    assert machine.host("claude")["state"] == "known"


def test_a_stored_impossible_reset_time_is_replaced_by_the_next_reading(machine: Machine) -> None:
    machine.document("pace-claude", host="claude", windows={"five_hour": window(20.0, NOW * 1000)})

    machine.record({"five_hour": {"used_percentage": 30.0, "resets_at": NOW + HOUR}})

    assert machine.host("claude")["windows"][0]["used_percent"] == 30.0


def test_the_old_reader_accepts_the_new_file_and_ignores_other_windows(machine: Machine) -> None:
    machine.record({"seven_day": {"used_percentage": 20.0, "resets_at": NOW + DAY}})
    path = machine.state / "pace-claude.json"
    written = json.loads(path.read_text(encoding="utf-8"))
    written["other_windows"] = [{"minutes": 90, **window(7.0, NOW + HOUR)}]
    path.write_text(json.dumps(written), encoding="utf-8")

    ((found, document),) = orch_snapshot.documents(machine.state)

    assert orch_snapshot.written_by(document, found.stem)
    assert list(orch_snapshot.windows(document)) == ["seven_day"]
    assert [w["window"] for w in machine.host("claude")["windows"]] == ["90-minute", "weekly"]


def test_the_new_reader_reads_the_file_of_the_old_tap(machine: Machine) -> None:
    limits = {"rate_limits": {"five_hour": {"used_percentage": 40.0, "resets_at": NOW + HOUR}}}
    data = json.dumps(limits).encode()
    assert orch_snapshot.record(data, machine.env, NOW, "statusline")

    assert machine.host("claude")["windows"][0]["used_percent"] == 40.0


def test_two_writers_of_one_host_give_one_window_with_the_highest_percent(
    machine: Machine,
) -> None:
    reset = NOW + 2 * HOUR
    machine.document("a", windows={"five_hour": window(60.0, reset, read=NOW - 60)})
    machine.document("b", windows={"five_hour": window(40.0, reset + 30, read=NOW)})
    (five,) = machine.host("claude")["windows"]
    assert five["used_percent"] == 60.0

    machine.document("b", windows={"five_hour": window(59.5, reset + 30, read=NOW)})
    (five,) = machine.host("claude")["windows"]
    assert (five["used_percent"], five["read_at"]) == (60.0, NOW)


def test_a_document_of_another_host_never_reaches_claude(machine: Machine) -> None:
    wrong = {"seven_day": window(90.0, NOW + DAY)}
    other = [{"minutes": 10080, **window(80.0, NOW + DAY)}]
    machine.document("pace-codex", host="codex", windows=wrong, other_windows=other)

    assert machine.host("claude")["windows"] == []
    assert [w["used_percent"] for w in machine.host("codex")["windows"]] == [80.0]


def test_files_that_are_not_readings_are_skipped(machine: Machine) -> None:
    good = {"seven_day": window(20.0, NOW + DAY)}
    machine.document("good", windows=good)
    bad = {"seven_day": window(90.0, NOW + DAY)}
    machine.document("stranger", windows=bad, writer="someone-else")
    machine.document("later", windows=bad, version=2)
    (machine.state / "broken.json").write_text("{", encoding="utf-8")
    (machine.state / "sources").mkdir()

    assert [w["used_percent"] for w in machine.host("claude")["windows"]] == [20.0]


def test_a_window_that_claude_code_no_longer_reports_leaves_the_list(machine: Machine) -> None:
    weekly = window(20.0, NOW + 3 * DAY)
    machine.claude(window(50.0, NOW - 2 * HOUR, read=NOW - 3 * HOUR), weekly)
    found = machine.host("claude")
    assert [w["reason"] for w in found["windows"]] == ["past-reset", None]
    assert found["decided_by"] == "weekly"

    machine.claude(window(50.0, NOW - 2 * DAY, read=NOW - 3 * DAY), weekly)
    assert [w["window"] for w in machine.host("claude")["windows"]] == ["weekly"]


@pytest.mark.parametrize(
    "limits", [None, {}, {"five_hour": None}, {"five_hour": {"used_percentage": "x"}}]
)
def test_a_status_line_without_usage_writes_nothing(machine: Machine, limits: object) -> None:
    assert machine.record(limits) == 0
    assert not machine.state.exists()


def test_a_record_that_cannot_work_exits_1_with_one_line(tmp_path: Path) -> None:
    err = io.StringIO()
    env = {"BASICLY_USAGE_SNAPSHOT_DIR": str(tmp_path / "file" / "state")}
    assert cli.record(b"{broken", env, NOW, err) == 1
    assert err.getvalue() == "basicly-pace: stdin is not the status line JSON of Claude Code\n"

    (tmp_path / "file").write_text("", encoding="utf-8")
    err = io.StringIO()
    reading = {"rate_limits": {"five_hour": {"used_percentage": 1, "resets_at": NOW + HOUR}}}
    assert cli.record(json.dumps(reading).encode(), env, NOW, err) == 1
    assert "cannot write the usage reading" in err.getvalue()
    assert str(tmp_path) not in err.getvalue()


def test_the_record_command_prints_nothing_and_show_reads_it_back(machine: Machine) -> None:
    reading = {"seven_day": {"used_percentage": 12.5, "resets_at": int(time.time()) + DAY}}
    body = json.dumps({"rate_limits": reading}).encode()

    done = machine.run("record", "--host", "claude", stdin=body)

    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
    assert b"weekly: 12.5% used" in machine.run().stdout


@pytest.mark.parametrize("platform", ["linux", "darwin", "win32"])
@pytest.mark.parametrize("name", ["BASICLY_USAGE_SNAPSHOT_DIR", "XDG_STATE_HOME", "LOCALAPPDATA"])
@pytest.mark.parametrize("value", [None, "", "relative", "absolute"])
def test_the_state_folder_is_the_folder_of_the_old_tap(
    tmp_path: Path, platform: str, name: str, value: str | None
) -> None:
    given = {None: {}, "absolute": {name: str(tmp_path / "x")}}.get(value, {name: str(value)})

    found = cli.pace_state.folder(given, platform, tmp_path)

    assert found == orch_snapshot.folder(given, platform, tmp_path)
