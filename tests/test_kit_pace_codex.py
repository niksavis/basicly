from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.pace_machine import DAY, HOUR, NOW, Machine, cli, event, limit


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return Machine(tmp_path)


def test_the_codex_burn_comes_from_the_events_of_several_files(machine: Machine) -> None:
    reset = NOW + 2 * HOUR
    machine.rollout(event(NOW - 1800, limit(40.0, 300, reset)), name="a", at=NOW - 1800)
    machine.rollout(
        event(NOW - 1200, limit(44.0, 300, reset + 3)),
        event(NOW - 5 * HOUR, limit(99.0, 300, reset - 5 * HOUR)),
        event(NOW, limit(50.0, 300, reset + 5)),
        name="b",
    )

    (five,) = machine.host("codex")["windows"]

    assert five["burn_percent_per_hour"] == pytest.approx(20.0)
    assert five["projected_percent"] == pytest.approx(90.0, abs=0.1)


def test_an_empty_newest_codex_event_falls_back_to_the_usable_one_before_it(
    machine: Machine,
) -> None:
    machine.rollout(event(NOW - 900, limit(30.0, 10080, NOW + 3 * DAY)), name="a", at=NOW - 900)
    machine.rollout(event(NOW - 60, None, None), name="b")

    (weekly,) = machine.host("codex")["windows"]

    assert (weekly["used_percent"], weekly["read_at"]) == (30.0, NOW - 900)


def test_a_codex_window_that_the_newest_event_dropped_is_not_shown(machine: Machine) -> None:
    weekly = limit(30.0, 10080, NOW + 3 * DAY)
    machine.rollout(event(NOW - 600, limit(80.0, 300, NOW + HOUR), weekly), event(NOW - 60, weekly))

    assert [w["window"] for w in machine.host("codex")["windows"]] == ["weekly"]


def test_a_codex_window_is_named_by_its_length_and_never_by_its_place(machine: Machine) -> None:
    machine.rollout(event(NOW, limit(30.0, 10080, NOW + 3 * DAY), limit(5.0, 90, NOW + HOUR)))
    assert [w["window"] for w in machine.host("codex")["windows"]] == ["90-minute", "weekly"]

    machine.rollout(event(NOW, limit(30.0), limit(96.0)))
    (nameless,) = machine.host("codex")["windows"]

    assert (nameless["window"], nameless["minutes"]) == ("window of unknown length", None)
    assert (nameless["used_percent"], nameless["advice"]) == (96.0, "finish")


def test_codex_lines_that_are_not_usage_events_change_nothing(machine: Machine) -> None:
    good = event(NOW - 60, limit(30.0, 10080, NOW + 3 * DAY))
    bad = limit(99.0, 10080, NOW + 3 * DAY)
    machine.rollout(
        '{"rate_limits": broken',
        good,
        {"type": "response_item", "timestamp": good["timestamp"], "rate_limits": {"primary": bad}},
        {"type": "event_msg", "payload": {"type": "agent_message", "rate_limits": "x"}},
        event(NOW - 30, limit(True, 10080, NOW + 3 * DAY)),
        event(NOW - 30, limit(-4, 10080, NOW + 3 * DAY)),
        {**event(NOW - 30, bad), "timestamp": "yesterday"},
    )

    assert machine.host("codex")["windows"][0]["used_percent"] == 30.0


def test_the_codex_reader_reads_only_the_end_of_a_long_file(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    last = event(NOW - 60, limit(30.0, 10080, NOW + 3 * DAY))
    monkeypatch.setattr(cli.pace_codex, "TAIL_BYTES", len(json.dumps(last)) + 50)
    machine.rollout(event(NOW - 30, limit(99.0, 10080, NOW + 3 * DAY)), {"x": "y" * 5000}, last)

    assert machine.host("codex")["windows"][0]["used_percent"] == 30.0


def test_the_account_fields_of_codex_are_never_printed(machine: Machine) -> None:
    private = {
        "plan_type": "SECRET-A",
        "limit_name": "SECRET-B",
        "credits": {"balance": "SECRET-C"},
    }
    machine.rollout(event(NOW, limit(30.0, 10080, NOW + 3 * DAY), None, **private))

    assert "SECRET" not in machine.show() + machine.show("--json")


def test_codex_readings_have_their_own_age_limit(machine: Machine) -> None:
    machine.rollout(event(NOW - 5 * HOUR, limit(30.0, 10080, NOW + 3 * DAY)))
    assert machine.host("codex")["state"] == "known"
    assert machine.host("codex", now=NOW + 2 * HOUR)["state"] == "unknown"


def test_a_lower_codex_percent_counts_after_ten_minutes(machine: Machine) -> None:
    weekly = [(30, 60.0), (25, 20.0), (0, 21.0)]
    lines = [event(NOW - ago * 60, limit(used, 10080, NOW + 3 * DAY)) for ago, used in weekly]

    machine.rollout(*lines[:2])
    assert machine.host("codex")["windows"][0]["used_percent"] == 60.0

    machine.rollout(*lines)
    assert machine.host("codex")["windows"][0]["used_percent"] == 21.0


def test_a_codex_reading_inside_the_age_limit_is_unknown_after_its_reset(machine: Machine) -> None:
    machine.rollout(event(NOW - HOUR, limit(30.0, 10080, NOW - 60)))

    found = machine.host("codex")

    assert (found["state"], found["advice"]) == ("unknown", None)
    assert "30" not in machine.show("--host", "codex")


def test_the_codex_folder_is_codex_home_or_the_home_folder(tmp_path: Path) -> None:
    sessions = cli.pace_codex.sessions

    assert sessions({}, tmp_path) == tmp_path / ".codex" / "sessions"
    assert sessions({"CODEX_HOME": " "}, tmp_path) == tmp_path / ".codex" / "sessions"
    assert sessions({"CODEX_HOME": str(tmp_path / "c")}) == tmp_path / "c" / "sessions"
