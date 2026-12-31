from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.pace_machine import DAY, HOUR, NOW, Machine, Settings, event, limit, window


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return Machine(tmp_path)


def test_a_host_with_only_a_weekly_window_gets_its_advice_from_it(machine: Machine) -> None:
    machine.rollout(event(NOW - 60, limit(30.0, 10080, NOW + 3 * DAY)))

    found = machine.host("codex")

    assert [w["window"] for w in found["windows"]] == ["weekly"]
    assert found["windows"][0]["projected_percent"] == pytest.approx(52.5)
    assert (found["advice"], found["decided_by"]) == ("start", "weekly")


def test_a_lone_weekly_window_decides_below_the_guard_and_a_short_one_takes_over(
    machine: Machine,
) -> None:
    weekly = limit(40.0, 10080, NOW + 5 * DAY)
    machine.rollout(event(NOW - 60, weekly))
    assert machine.host("codex")["advice"] == "fewer"

    machine.rollout(event(NOW - 60, limit(10.0, 300, NOW + 2 * HOUR), weekly))
    found = machine.host("codex")

    assert (found["advice"], found["decided_by"]) == ("start", "5-hour")
    assert [w["binds"] for w in found["windows"]] == [True, False]


@pytest.mark.parametrize(
    ("used", "advice", "by"),
    [
        (49.0, "start", "5-hour"),
        (50.0, "start", "5-hour"),
        (89.9, "start", "5-hour"),
        (90.0, "steady", "weekly"),
        (94.9, "steady", "weekly"),
        (95.0, "finish", "weekly"),
    ],
)
def test_a_week_beside_a_slow_5_hour_window_never_says_hold(
    machine: Machine, used: float, advice: str, by: str
) -> None:
    machine.claude(window(10.0, NOW + 2 * HOUR), window(used, NOW + 5 * DAY))

    found = machine.host("claude")

    assert (found["advice"], found["decided_by"]) == (advice, by)


@pytest.mark.parametrize(("used", "advice"), [(97.9, "hold"), (98.0, "finish")])
@pytest.mark.parametrize("place", ["five", "seven"])
def test_each_window_kind_has_its_own_finish_percent(
    machine: Machine, place: str, used: float, advice: str
) -> None:
    machine.claude(**{place: window(used, NOW + 60)})
    own = {"five": "wrap_up", "seven": "weekly_stop"}[place]

    shown = machine.host("claude", settings=Settings(**{own: 98.0}))

    assert shown["advice"] == advice


@pytest.mark.parametrize(
    ("old", "advice", "by"),
    [
        (40.0, "start", "5-hour"),
        (60.0, "start", "5-hour"),
        (93.0, "steady", "weekly"),
        (97.0, "finish", "weekly"),
    ],
)
def test_an_old_weekly_reading_can_only_make_the_advice_more_careful(
    machine: Machine, old: float, advice: str, by: str
) -> None:
    machine.claude(window(10.0, NOW + 2 * HOUR), window(old, NOW + 2 * DAY, read=NOW - 11 * 60))

    found = machine.host("claude")

    assert (found["advice"], found["decided_by"]) == (advice, by)
    assert found["windows"][1]["used_percent"] is None


@pytest.mark.parametrize(
    ("days", "advice"), [(1.0, "start"), (2.0, "steady"), (4.0, "fewer"), (6.0, "fewer")]
)
def test_a_lone_week_is_judged_by_its_own_projection(
    machine: Machine, days: float, advice: str
) -> None:
    machine.rollout(event(NOW - 60, limit(70.0, 10080, NOW + int(days * DAY))))

    assert machine.host("codex")["advice"] == advice


def _spent(machine: Machine, week: float, begun: float, read: int = NOW) -> dict[str, Any]:
    five = window(50.0, NOW + 2 * HOUR, (NOW - 3 * HOUR, 0.0), (NOW, 50.0))
    marks = [(NOW - 4 * HOUR, begun), (read, week)]
    machine.claude(five, window(week, NOW + 4 * DAY, *marks, read=read))
    return machine.host("claude")


def test_the_target_falls_with_the_week_and_the_text_and_the_json_show_it(machine: Machine) -> None:
    found = _spent(machine, 80.0, 70.0)

    five, week = found["windows"]
    fit = (4 * DAY + 3 * HOUR) / (5 * HOUR)
    even = 30.0 * 100 / 20.0 / fit
    assert five["target"] == {
        "percent": pytest.approx(100 - (100 - even) * 0.4, abs=0.01),
        "begun": 70.0,
        "price": 20.0,
        "fit": pytest.approx(fit, abs=0.01),
        "full": 100.0,
        "even": pytest.approx(even, abs=0.01),
        "weight": 0.4,
    }
    assert week["target"] is None
    assert (found["advice"], found["decided_by"]) == ("fewer", "5-hour")
    assert f", target {five['target']['percent']:.1f}%, read " in machine.show()


@pytest.mark.parametrize(
    ("week", "begun", "read"), [(60.0, 49.0, NOW), (63.9, 60.0, NOW), (80.0, 70.0, NOW - 2 * HOUR)]
)
def test_the_target_stays_without_a_guarded_measured_and_recent_week(
    machine: Machine, week: float, begun: float, read: int
) -> None:
    found = _spent(machine, week, begun, read)

    assert found["windows"][0]["target"]["percent"] == 100.0
    assert ", target " not in machine.show()


def test_an_old_weekly_reading_past_the_guard_never_lets_the_advice_be_start(
    machine: Machine,
) -> None:
    for age, advice in ((59 * 60, "finish"), (61 * 60, None)):
        machine.claude(window(10.0, NOW + 2 * HOUR), window(97.0, NOW + 6 * DAY, read=NOW - age))
        assert machine.host("claude")["advice"] == advice
    assert "advice: unknown: the weekly window has no fresh reading" in machine.show()


@pytest.mark.parametrize("age", [65 * 60, 15 * 60, -DAY], ids=["old", "recent", "future"])
def test_a_hidden_5_hour_window_never_lets_the_advice_be_start(machine: Machine, age: int) -> None:
    machine.claude(window(94.0, NOW + 2 * HOUR, read=NOW - age), window(20.0, NOW + 3 * DAY))

    assert machine.host("claude")["advice"] is None
    assert "advice: unknown: the 5-hour window has no fresh reading" in machine.show()


def test_a_weekly_reading_from_the_future_never_lets_the_advice_be_start(
    machine: Machine,
) -> None:
    ahead = window(97.0, NOW + 3 * DAY, read=NOW + DAY)
    machine.claude(window(10.0, NOW + 2 * HOUR), ahead)

    assert machine.host("claude")["advice"] is None


def test_an_old_weekly_reading_below_the_guard_does_not_stop_the_advice(machine: Machine) -> None:
    machine.claude(window(10.0, NOW + 2 * HOUR), window(49.0, NOW + 6 * DAY, read=NOW - 2 * HOUR))

    assert machine.host("claude")["advice"] == "start"


def _burning(used: float, per_hour: float, left_s: int) -> dict[str, object]:
    marks = [(NOW - 3000, used - per_hour * 3000 / HOUR), (NOW, used)]
    return window(used, NOW + left_s, *marks)


@pytest.mark.parametrize(
    ("used", "per_hour", "left_s", "advice"),
    [
        (84.0, 16.0, 62 * 60, "steady"),
        (40.0, 21.0, 3 * HOUR, "steady"),
        (90.0, 60.0, 40 * 60, "finish"),
        (90.0, 60.0, 9 * 60, "hold"),
        (84.0, 60.0, 40 * 60, "fewer"),
        (95.0, 1.0, 40 * 60, "finish"),
        (40.0, 5.0, 3 * HOUR, "start"),
    ],
)
def test_finish_needs_the_used_percent_or_a_limit_that_is_minutes_away(
    machine: Machine, used: float, per_hour: float, left_s: int, advice: str
) -> None:
    machine.claude(_burning(used, per_hour, left_s))

    assert machine.host("claude")["advice"] == advice


def test_the_time_to_save_the_work_is_a_setting(machine: Machine) -> None:
    machine.claude(_burning(80.0, 60.0, 40 * 60))

    assert machine.host("claude", settings=Settings(save_s=1300))["advice"] == "finish"
    assert machine.host("claude", settings=Settings(save_s=1100))["advice"] == "fewer"


def test_the_burn_counts_the_rise_that_began_just_before_the_half_hour(machine: Machine) -> None:
    marks = [(NOW - 31 * 60, 31.0), (NOW - 10 * 60, 50.0), (NOW, 51.0)]
    machine.claude(window(51.0, NOW + 2 * HOUR, *marks))

    (found,) = machine.host("claude")["windows"]

    assert found["burn_percent_per_hour"] == pytest.approx(38.2, abs=0.1)
    assert found["advice"] == "fewer"


@pytest.mark.parametrize("resets", [NOW * 1000, NOW + 30 * DAY])
def test_an_impossible_reset_time_counts_as_missing(machine: Machine, resets: int) -> None:
    machine.claude(window(20.0, resets))
    machine.rollout(event(NOW - 60, limit(30.0, 10080, resets)))

    assert machine.show().count("the host gave no reset time") == 2


def test_every_line_with_a_reading_shows_its_age(machine: Machine) -> None:
    machine.claude(
        window(10.0, NOW + 2 * HOUR, read=NOW - 300), window(20.0, NOW + 3 * DAY, read=NOW - 120)
    )
    machine.rollout(event(NOW - 3 * HOUR, limit(30.0, 10080, NOW + 3 * DAY)))

    lines = [line for line in machine.show().splitlines() if "% used" in line]

    assert [line.rpartition("read ")[2] for line in lines] == ["5m ago", "2m ago", "3h00m ago"]


def test_the_weekly_window_says_finish_only_from_its_own_stop(machine: Machine) -> None:
    machine.claude(seven=window(94.0, NOW + 3 * DAY))
    assert machine.host("claude")["advice"] == "hold"
    assert machine.host("claude", settings=Settings(weekly_stop=94.0))["advice"] == "finish"


@pytest.mark.parametrize(
    ("start", "end", "advice"),
    [
        (30.0, 35.0, "start"),
        (40.0, 50.0, "start"),
        (40.0, 70.0, "fewer"),
        (60.0, 90.0, "finish"),
        (95.0, 95.0, "finish"),
    ],
)
def test_the_projection_of_a_short_window_picks_the_advice_below_hold(
    machine: Machine, start: float, end: float, advice: str
) -> None:
    machine.claude(window(end, NOW + 2 * HOUR, (NOW - 1800, start), (NOW, end)))

    (five,) = machine.host("claude")["windows"]

    assert five["burn_basis"] == "last 30 min"
    assert five["burn_percent_per_hour"] == pytest.approx((end - start) * 2)
    assert five["projected_percent"] == pytest.approx(end + (end - start) * 4)
    assert five["advice"] == advice


def test_one_reading_gives_the_average_of_the_window(machine: Machine) -> None:
    machine.claude(window(30.0, NOW + 2 * HOUR))

    (five,) = machine.host("claude")["windows"]

    assert five["burn_basis"] == "window average"
    assert five["projected_percent"] == pytest.approx(50.0)


@pytest.mark.parametrize(("used", "advice"), [(3.0, "start"), (91.0, "hold"), (96.0, "finish")])
def test_a_young_window_gets_advice_from_the_used_percent_alone(
    machine: Machine, used: float, advice: str
) -> None:
    machine.claude(window(used, NOW + 5 * HOUR - 600))

    found = machine.host("claude")

    assert found["windows"][0]["burn_percent_per_hour"] is None
    assert found["windows"][0]["projected_percent"] is None
    assert (found["advice"], found["advice_basis"]) == (advice, "used-percent")
    assert "burn unknown" in machine.show()


def test_a_limit_that_is_near_means_finish_without_a_reset_time(machine: Machine) -> None:
    machine.rollout(event(NOW - 1800, limit(30.0, 300)), event(NOW, limit(89.0, 300)))

    assert machine.host("codex")["advice"] == "finish"
    assert "its limit is minutes away" in machine.show()


def test_a_young_week_says_that_the_used_percent_alone_decides(machine: Machine) -> None:
    machine.claude(seven=window(92.0, NOW + 7 * DAY - HOUR))

    assert machine.host("claude")["advice_basis"] == "used-percent"
    assert "from the used percent alone" in machine.show()


def test_a_missing_reset_time_gives_a_burn_and_no_projection(machine: Machine) -> None:
    machine.rollout(
        event(NOW - 1900, limit(20.0, 300)),
        event(NOW - 1800, limit(2.0, 300)),
        event(NOW - 60, limit(6.0, 300)),
    )

    (five,) = machine.host("codex")["windows"]

    assert (five["state"], five["reason"]) == ("used-only", "no-reset-time")
    assert five["burn_percent_per_hour"] == pytest.approx(4 * 3600 / 1740, abs=0.01)
    assert five["projected_percent"] is None
    assert "at the reset unknown (the host gave no reset time)" in machine.show()


@pytest.mark.parametrize(
    ("resets", "read", "reason", "says"),
    [
        (NOW + HOUR, NOW - 700, "old-reading", "the last reading is 11m old, the limit is 10m"),
        (NOW - 120, NOW - 300, "past-reset", "the window reset at 07:58 UTC (2m ago)"),
        (NOW + HOUR, NOW + 600, "clock", "the reading is from the future"),
    ],
)
def test_an_unusable_reading_is_unknown_with_a_reason_and_a_fix(
    machine: Machine, resets: int, read: int, reason: str, says: str
) -> None:
    machine.claude(window(77.0, resets, read=read))

    found = machine.host("claude")
    (five,) = found["windows"]

    assert (five["state"], five["reason"]) == ("unknown", reason)
    assert (five["used_percent"], found["advice"], found["state"]) == (None, None, "unknown")
    shown = machine.show()
    assert "77" not in shown
    assert f"5-hour: unknown: {says}" in shown
    assert "; fix: " in shown
    assert "advice: unknown" in shown


def test_no_source_is_one_unknown_line_per_host(machine: Machine) -> None:
    lines = machine.show().splitlines()

    assert [line.split(": ")[:2] for line in lines] == [["claude", "unknown"], ["codex", "unknown"]]
    assert all("; fix: " in line for line in lines)
    found = machine.host("codex")
    assert (found["state"], found["reason"], found["windows"]) == ("unknown", "no-source", [])


def test_hosts_are_shown_apart_and_a_host_without_a_source_is_left_out(machine: Machine) -> None:
    machine.claude(seven=window(60.0, NOW + 3 * DAY))
    assert "codex" not in machine.show()

    machine.rollout(event(NOW - 60, limit(5.0, 10080, NOW + 3 * DAY)))

    shown = json.loads(machine.show("--json"))["hosts"]
    assert [(h["host"], h["windows"][0]["used_percent"]) for h in shown] == [
        ("claude", 60.0),
        ("codex", 5.0),
    ]
    assert "claude" not in machine.show("--host", "codex")


def test_a_host_takes_at_most_six_lines(machine: Machine) -> None:
    others = [{"minutes": m, **window(5.0, NOW + HOUR)} for m in (90, 120, 480, 1440, 43200)]
    machine.document("mytool", other_windows=others)

    lines = machine.show().splitlines()

    assert len(lines) == 6
    assert lines[0] == "claude (1 more with --json)"
    assert [line.split(":")[0].strip() for line in lines[1:]] == [
        "90-minute",
        "2-hour",
        "8-hour",
        "1-day",
        "advice",
    ]
    assert len(machine.host("claude")["windows"]) == 5


def test_a_percent_over_100_is_shown_as_100_and_means_finish(machine: Machine) -> None:
    assert machine.record({"five_hour": {"used_percentage": 104, "resets_at": NOW + HOUR}}) == 0

    found = machine.host("claude")

    assert found["windows"][0]["used_percent"] == 100.0
    assert found["advice"] == "finish"


@pytest.mark.parametrize(
    "wrong",
    [
        {"target": 0},
        {"hold": 101},
        {"wrap_up": True},
        {"weekly_guard": float("nan")},
        {"weekly_stop": "95"},
        {"max_age_s": 0},
        {"codex_max_age_s": 8 * DAY},
        {"target": 80, "hold": 90},
    ],
)
def test_a_setting_out_of_range_is_refused_by_name(wrong: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="|".join(wrong)):
        Settings(**wrong)


@pytest.mark.parametrize("args", [(), ("show",), ("--host", "codex"), ("--json",)])
def test_show_is_the_default_command_and_unknown_exits_0(
    machine: Machine, args: tuple[str, ...]
) -> None:
    done = machine.run(*args)

    assert done.returncode == 0, done.stderr
    assert b"unknown" in done.stdout
