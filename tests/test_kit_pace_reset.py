from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.pace_machine import DAY, HOUR, NOW, Machine, window

WEEK_END = NOW + 4 * DAY
RESET = NOW - 200


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return Machine(tmp_path)


def say(machine: Machine, session: str | None, used: float, at: int, **more: Any) -> None:
    weekly = {"used_percentage": used, "resets_at": WEEK_END}
    assert machine.record({"seven_day": weekly, **more}, now=at, session=session) == 0


def used(machine: Machine, now: int) -> float | None:
    (weekly,) = machine.host("claude", now=now)["windows"]
    return weekly["used_percent"]


def saw_reset(percent: float, read: int = NOW, reset: int = RESET) -> dict[str, object]:
    return {
        **window(percent, WEEK_END, (reset, 0.0), (read, percent), read=read),
        "reset_at": reset,
    }


def fall(machine: Machine, at: int) -> None:
    for ago, percent in ((90, 100.0), (30, 0.0), (0, 1.0)):
        say(machine, "a", percent, at - ago)


def test_a_session_that_falls_from_100_shows_its_next_low_percent(machine: Machine) -> None:
    say(machine, "a", 100.0, NOW - 60)
    say(machine, "a", 0.0, NOW)
    assert used(machine, NOW) == 100.0

    say(machine, "a", 1.0, NOW + 60)
    found = machine.host("claude", now=NOW + 60)

    assert (found["advice"], found["windows"][0]["used_percent"]) == ("start", 1.0)


def test_a_session_that_still_says_the_old_percent_does_not_bring_it_back(
    machine: Machine,
) -> None:
    say(machine, "idle", 100.0, NOW - 700)
    say(machine, "half", 40.0, NOW - 650)
    fall(machine, NOW)
    for minutes in (0, 5, 20):
        say(machine, "idle", 100.0, NOW + 60 * minutes + 16)
        say(machine, "half", 40.0, NOW + 60 * minutes + 17)
        assert used(machine, NOW + 60 * minutes + 20) in {1.0, None}
    say(machine, "a", 2.0, NOW + 1300)

    assert used(machine, NOW + 1300) == 2.0


def test_an_old_percent_without_a_session_name_does_not_come_back(machine: Machine) -> None:
    fall(machine, NOW)
    say(machine, None, 100.0, NOW + 16)

    assert used(machine, NOW + 20) == 1.0


@pytest.mark.parametrize("quiet", [60, 2 * HOUR])
def test_an_idle_session_with_an_old_low_percent_is_no_reset(machine: Machine, quiet: int) -> None:
    say(machine, "idle", 4.0, NOW - 2 * DAY)
    say(machine, "idle", 5.0, NOW - 2 * DAY + 60)
    say(machine, "busy", 60.0, NOW - 60)
    say(machine, "busy", 70.0, NOW)
    say(machine, "idle", 5.0, NOW + quiet)
    say(machine, "idle", 5.0, NOW + quiet + 1200)

    assert used(machine, NOW + 60) == 70.0
    stored = json.loads((machine.state / "pace-claude.json").read_text(encoding="utf-8"))
    assert stored["windows"]["seven_day"]["used_percentage"] == 70.0


@pytest.mark.parametrize("before", [(), (0.0, 1.0, 5.0)], ids=["new", "low"])
def test_a_session_that_did_not_fall_itself_proves_no_reset(
    machine: Machine, before: tuple[float, ...]
) -> None:
    for at, percent in enumerate(before):
        say(machine, "other", percent, NOW - DAY + at)
    say(machine, "busy", 100.0, NOW - 60)
    for at, percent in enumerate((0.0, 1.0, 2.0, 6.0)):
        say(machine, "other", percent, NOW + at)

    assert used(machine, NOW + 5) == 100.0
    say(machine, "busy", 6.0, NOW + 6)
    say(machine, "busy", 7.0, NOW + 7)
    assert used(machine, NOW + 7) == 7.0


@pytest.mark.parametrize(("before", "after"), [(100.0, 11.0), (59.0, 10.0)])
def test_a_smaller_fall_stays_refused(machine: Machine, before: float, after: float) -> None:
    say(machine, "a", before, NOW - 60)
    say(machine, "a", after, NOW)

    assert used(machine, NOW) == before


@pytest.mark.parametrize(("old", "new"), [(5.0, 72.0), (100.0, 72.0), (100.0, 100.0)])
def test_a_session_that_was_offline_for_days_brings_its_true_higher_percent(
    machine: Machine, old: float, new: float
) -> None:
    before = {"used_percentage": 50.0, "resets_at": NOW - DAY}
    say(machine, "away", old, NOW - 2 * DAY - 60, five_hour=before)
    fall(machine, NOW - 2 * DAY)
    say(machine, "a", 2.0, NOW - 30)

    now_used = {"used_percentage": 1.0, "resets_at": NOW + 4 * HOUR}
    say(machine, "away", new, NOW, five_hour=now_used)

    (_, weekly) = machine.host("claude")["windows"]
    assert weekly["used_percent"] == new


def test_a_new_session_brings_a_higher_percent_after_ten_minutes(machine: Machine) -> None:
    fall(machine, NOW)
    for minute in range(1, 13):
        say(machine, "a", 1.0, NOW + 60 * minute)
        say(machine, "new", 100.0, NOW + 60 * minute + 1)
        assert used(machine, NOW + 60 * minute + 2) == (100.0 if minute >= 10 else 1.0)


def test_two_writers_that_saw_the_reset_outvote_one_reading_from_16_seconds_after(
    machine: Machine,
) -> None:
    machine.document("statusline", windows={"seven_day": saw_reset(1.0)})
    machine.document("handily-board", windows={"seven_day": saw_reset(1.0, NOW - 5, RESET + 9)})
    old = window(100.0, WEEK_END, (RESET - 60, 100.0), (RESET + 16, 100.0), read=RESET + 16)
    machine.document("pace-claude", host="claude", windows={"seven_day": old})

    found = machine.host("claude")

    assert (found["advice"], found["windows"][0]["used_percent"]) == ("start", 1.0)


@pytest.mark.parametrize(
    ("writers", "gap", "shown"),
    [
        (1, 0, 90.0),
        (1, 599, 90.0),
        (1, 600, 3.0),
        (2, 0, 90.0),
        (2, 119, 90.0),
        (2, 120, 3.0),
    ],
)
def test_the_old_percent_counts_until_the_low_readings_are_clearly_newer(
    machine: Machine, writers: int, gap: int, shown: float
) -> None:
    reset = NOW - 1200
    for name in ("statusline", "handily-board")[:writers]:
        machine.document(name, windows={"seven_day": saw_reset(3.0, NOW, reset)})
    high = window(90.0, WEEK_END, (reset - 60, 90.0), (NOW - gap, 90.0), read=NOW - gap)
    machine.document("pace-claude", host="claude", windows={"seven_day": high})

    assert used(machine, NOW) == shown


def test_a_false_low_percent_in_two_files_does_not_hide_the_percent_that_is_still_read(
    machine: Machine,
) -> None:
    for name in ("statusline", "handily-board"):
        machine.document(name, windows={"seven_day": saw_reset(2.0)})
    for ago in (180, 120, 60, 0):
        say(machine, "busy", 96.0, NOW - ago)

    found = machine.host("claude")

    assert (found["advice"], found["windows"][0]["used_percent"]) == ("finish", 96.0)


def test_one_false_low_reading_changes_neither_the_percent_nor_the_burn(machine: Machine) -> None:
    resets = NOW + 2 * HOUR
    older = window(69.0, resets, (NOW - HOUR, 60.0), (NOW - 200, 69.0), read=NOW - 200)
    machine.document("a", windows={"five_hour": older})
    machine.document("b", windows={"five_hour": window(70.0, resets)})
    before = machine.host("claude")
    false = {**window(0.0, resets, (NOW - 150, 0.0), read=NOW - 150), "reset_at": NOW - 150}
    machine.document("c", windows={"five_hour": false})

    assert machine.host("claude") == before
    assert before["windows"][0]["burn_percent_per_hour"] == pytest.approx(10.0)


def test_the_burn_after_a_reset_counts_from_the_reset(machine: Machine) -> None:
    reset = NOW - 30 * HOUR
    machine.document("statusline", windows={"seven_day": saw_reset(30.0, NOW, reset)})

    (weekly,) = machine.host("claude")["windows"]

    assert weekly["burn_percent_per_hour"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("mark", "shown"),
    [
        (RESET, 3.0),
        *((wrong, 90.0) for wrong in ("x", True, -1, NOW + DAY, WEEK_END - 8 * DAY, None)),
    ],
)
def test_a_reset_mark_that_cannot_be_true_is_ignored(
    machine: Machine, mark: object, shown: float
) -> None:
    for name in ("statusline", "handily-board"):
        low = {**saw_reset(3.0, NOW), "reset_at": mark}
        machine.document(name, windows={"seven_day": low})
    high = window(90.0, WEEK_END, (RESET - 60, 90.0), (NOW - 130, 90.0), read=NOW - 130)
    machine.document("pace-claude", host="claude", windows={"seven_day": high})

    assert used(machine, NOW) == shown


@pytest.mark.parametrize("readings", [None, [], "x"])
def test_an_old_percent_without_readings_counts_in_the_wait(
    machine: Machine, readings: object
) -> None:
    high = {**window(59.0, WEEK_END, read=NOW - 5), "readings": readings}
    machine.document("statusline", windows={"seven_day": high})
    machine.document("handily-board", windows={"seven_day": saw_reset(9.5, NOW, NOW)})

    found = machine.host("claude")

    assert (found["advice"], found["windows"][0]["used_percent"]) == ("hold", 59.0)


def test_an_idle_copy_of_a_session_makes_no_reset(machine: Machine) -> None:
    say(machine, "twice", 5.0, NOW - 300)
    say(machine, "twice", 70.0, NOW - 200)
    say(machine, "twice", 5.0, NOW - 100)
    assert used(machine, NOW - 100) == 70.0

    say(machine, "twice", 71.0, NOW)
    stored = json.loads((machine.state / "pace-claude.json").read_text(encoding="utf-8"))
    assert (used(machine, NOW), "reset_at" in stored["windows"]["seven_day"]) == (71.0, False)


def test_an_idle_copy_that_shows_its_low_percent_again_and_again_is_no_reset(
    machine: Machine,
) -> None:
    say(machine, "other", 100.0, NOW - 60)
    for at in range(0, 600, 60):
        say(machine, "twice", 70.0, NOW + at)
        say(machine, "twice", 5.0, NOW + at + 1)
        say(machine, "other", 100.0, NOW + at + 2)
        assert used(machine, NOW + at + 2) == 100.0


def test_two_idle_copies_of_a_session_make_no_reset(machine: Machine) -> None:
    say(machine, "twice", 3.0, NOW - DAY)
    say(machine, "twice", 5.0, NOW - DAY + 60)
    say(machine, "busy", 70.0, NOW - 60)
    for at, percent in enumerate((3.0, 5.0, 3.0, 5.0)):
        say(machine, "twice", percent, NOW + at)
        assert used(machine, NOW + at) == 70.0


def test_a_session_that_showed_every_low_number_before_still_proves_a_reset(
    machine: Machine,
) -> None:
    for at, percent in enumerate((*range(11), 100)):
        say(machine, "a", float(percent), NOW - 100 + at)
    say(machine, "a", 0.0, NOW)
    say(machine, "a", 1.0, NOW + 60)

    assert used(machine, NOW + 60) == 1.0


def test_a_reset_mark_in_a_window_of_unknown_length_is_ignored(machine: Machine) -> None:
    for name in ("statusline", "handily-board"):
        machine.document(name, other_windows=[saw_reset(3.0)])
    high = window(96.0, WEEK_END, (NOW - 130, 96.0), read=NOW - 130)
    machine.document("pace-claude", host="claude", other_windows=[high])

    assert used(machine, NOW) == 96.0


def test_a_new_session_brings_its_higher_percent_days_after_a_reset(machine: Machine) -> None:
    fall(machine, NOW - 3 * DAY)
    say(machine, "a", 20.0, NOW - 60)
    say(machine, "new", 100.0, NOW)

    assert used(machine, NOW) == 100.0


def test_a_low_percent_from_a_clock_that_ran_ahead_is_no_reset_later(machine: Machine) -> None:
    say(machine, "a", 70.0, NOW - DAY - 60)
    say(machine, "a", 5.0, NOW - 60)
    say(machine, "a", 6.0, NOW)
    say(machine, "busy", 80.0, NOW - DAY)
    say(machine, "a", 6.0, NOW + 700)

    stored = json.loads((machine.state / "pace-claude.json").read_text(encoding="utf-8"))
    assert stored["windows"]["seven_day"]["used_percentage"] == 80.0


@pytest.mark.parametrize("apart", [0, 1])
@pytest.mark.parametrize(("reset", "ago", "shown"), [(None, 500, 64.0), (RESET, 700, 2.0)])
def test_writers_whose_reset_times_differ_by_a_second_give_one_window(
    machine: Machine, apart: int, reset: int | None, ago: int, shown: float
) -> None:
    if reset is None:
        low = window(63.0, WEEK_END + apart, (NOW - 60, 63.0), read=NOW)
    else:
        low = {**saw_reset(2.0), "resets_at": WEEK_END + apart}
    high = window(64.0, WEEK_END, (NOW - 900, 60.0), (NOW - ago, 64.0), read=NOW - ago)
    machine.document("statusline", windows={"seven_day": low})
    machine.document("pace-claude", host="claude", windows={"seven_day": high})

    (weekly,) = machine.host("claude")["windows"]

    assert weekly["used_percent"] == shown


def test_the_session_file_holds_no_session_name_and_changes_only_with_the_numbers(
    machine: Machine,
) -> None:
    say(machine, "secret-name", 20.0, NOW - 60)
    (kept,) = (machine.state / "sessions").iterdir()
    first = kept.read_bytes()
    say(machine, "secret-name", 20.0, NOW)

    assert kept.read_bytes() == first
    assert b"secret-name" not in first and "secret-name" not in kept.name
