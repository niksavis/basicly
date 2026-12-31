from __future__ import annotations

import argparse
import importlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

from tests.pace_machine import Settings
from tests.pace_machine import cli as pace_cli

PACKAGE = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "kit" / "orch"
sys.path.insert(0, str(PACKAGE))

snapshot = importlib.import_module("orch_pace.snapshot")
plan = importlib.import_module("orch_pace.plan")
budget = importlib.import_module("orch_pace.budget")
target = importlib.import_module("orch_pace.target")
commands = importlib.import_module("orch_pace.commands")
log = importlib.import_module("orch_lessons.log")

NOW = 1_800_000_000
MIDNIGHT = NOW - NOW % budget.DAY_S
DAY = budget.day(NOW)
OWNER = "owner 2026-11-29 21:08 UTC"


def window(used: float, readings: list[list[float]], resets: int) -> dict[str, object]:
    return {
        "used_percentage": used,
        "resets_at": resets,
        "read_at": readings[-1][0],
        "readings": readings,
    }


def test_the_seven_day_rate_counts_only_the_time_between_close_five_hour_rises() -> None:
    idle = [[NOW - 10800, 10.0], [NOW - 9000, 10.0], [NOW - 3900, 10.0]]
    busy = [[NOW - 3600 + 300 * n, 11.0 + n] for n in range(13)]
    five = window(23.0, idle + busy, NOW + 3600)
    seven = window(83.0, [[NOW - 10800, 80.0], [NOW, 83.0]], NOW + budget.DAY_S)

    found, active = budget.active_rate(seven, five, NOW)
    average, basis = plan.rate("seven_day", seven, NOW)

    assert active == 3600 and found == pytest.approx(3.0)
    assert basis == plan.AVERAGE and average == pytest.approx(83.0 / 144)
    line = budget.seven_line(seven, five, NOW, "start")
    assert "burn 3.0%/h (active work: 1h00m of the last 3 h)" in line
    assert "at reset" not in line


def test_under_fifteen_minutes_of_active_work_falls_back_to_the_window_average() -> None:
    five = window(
        11.0, [[NOW - 2400, 9.0], [NOW - 1200, 10.0], [NOW - 600, 11.0], [NOW, 11.0]], NOW + 3600
    )
    seven = window(83.0, [[NOW - 600, 83.0], [NOW, 83.0]], NOW + budget.DAY_S)

    assert budget.active_rate(seven, five, NOW) == (None, 600)
    assert "0.6%/h (window average; under 15 min of active work" in budget.seven_line(
        seven, five, NOW, "start"
    )


def test_the_owner_stop_of_the_day_caps_the_budget_stop() -> None:
    seven = window(83.0, [[MIDNIGHT - 60, 83.0], [NOW, 83.0]], NOW + budget.DAY_S)
    stored = budget.stored_stop({"stops": {DAY: {"percent": 97, "source": OWNER}}}, DAY, "p")

    found = budget.today(seven, NOW, stored)

    assert found is not None
    assert found.budget == pytest.approx(17.0) and found.computed == pytest.approx(100.0)
    assert budget.today_line(found) == (
        "seven_day today: used 0.0 since 00:00 UTC, budget 17.0/day ((100 - used) / days to "
        f"reset), stop at 97.0% ({OWNER}; budget stop 100.0%), under today's stop"
    )


def test_a_stored_stop_rules_the_over_state_and_the_budget_stop_is_information() -> None:
    resets = NOW + budget.DAY_S
    seven = window(93.0, [[MIDNIGHT - 60, 83.0], [NOW, 93.0]], resets)
    stored = budget.stored_stop({"stops": {DAY: {"percent": 97, "source": OWNER}}}, DAY, "p")

    under = budget.today(seven, NOW, stored)
    over = budget.today(window(98.0, [[MIDNIGHT - 60, 83.0], [NOW, 98.0]], resets), NOW, stored)

    assert under is not None and under.computed < 93.0 and not under.over
    assert budget.today_line(under).endswith(
        f"stop at 97.0% ({OWNER}; budget stop {under.computed:.1f}%), under today's stop"
    )
    assert over is not None and over.over
    assert budget.today_line(over).endswith("over today's stop")


def test_a_seven_day_rise_under_two_points_prints_too_few_readings() -> None:
    five = window(7.0, [[NOW - 1800 + 300 * n, 1.0 + n] for n in range(7)], NOW + 5 * 3600)
    seven = window(93.0, [[NOW - 10800, 92.0], [NOW, 93.0]], NOW + budget.DAY_S)

    assert budget.active_rate(seven, five, NOW) == (None, 1500)
    assert (
        "burn too few readings (active work: 0h25m of the last 3 h, under 2 points of "
        "seven_day rise)" in budget.seven_line(seven, five, NOW, "start")
    )


def test_active_work_before_a_five_hour_reset_still_counts() -> None:
    before = [[NOW - 7200 + 300 * n, 80.0 + n] for n in range(19)]
    after = [[NOW - 1800 + 300 * n, 1.0 + n] for n in range(7)]
    five = window(7.0, after, NOW + 5 * 3600)
    five["previous"] = before
    seven = window(93.0, [[NOW - 10800, 87.0], [NOW, 93.0]], NOW + budget.DAY_S)

    found, active = budget.active_rate(seven, five, NOW)

    assert active == 7200 - 300 and found == pytest.approx(6.0 * 3600 / active)
    assert "under 15 min" not in budget.seven_line(seven, five, NOW, "start")


def test_the_record_example_stops_near_88_and_holds_two_points_under_the_stop() -> None:
    resets = NOW + budget.DAY_S + 18 * plan.HOUR_S
    seven = window(77.0, [[MIDNIGHT - 60, 75.0], [NOW, 77.0]], resets)

    found = budget.today(seven, NOW, None)

    assert found is not None and found.stop == pytest.approx(75.0 + 23.0 / 1.75)
    assert budget.advise(77.0, found) == "start"
    assert budget.advise(found.stop - 1.0, found) == "hold"
    assert budget.advise(found.stop, found) == "close idle"
    assert budget.sessions_hold(found.stop, found, "close idle") == (
        f"sessions: no new session (seven_day at {found.stop:.1f}%, today's stop {found.stop:.1f}%)"
    )
    assert budget.sessions_hold(77.0, found, "start") is None


def test_use_past_the_daily_budget_is_over_and_a_late_first_reading_is_named() -> None:
    seven = window(90.0, [[MIDNIGHT + 3600, 70.0], [NOW, 90.0]], NOW + 2 * budget.DAY_S)

    found = budget.today(seven, NOW, None)

    assert found is not None and found.over
    line = budget.today_line(found)
    assert "used 20.0 since 01:00 UTC, the first reading, budget 5.0/day" in line
    assert line.endswith("(budget stop), over daily budget")


@pytest.mark.parametrize(
    "config",
    [
        {"stops": {DAY: {"percent": 101, "source": OWNER}}},
        {"stops": {DAY: {"percent": 97, "source": " "}}},
        {"stops": {DAY: None}},
        {"stops": []},
    ],
)
def test_a_bad_stored_stop_is_refused_with_an_example(config: object) -> None:
    with pytest.raises(log.RefusedError, match=r"pace\.json: .*for example"):
        budget.stored_stop(config, DAY, "pace.json")

    assert budget.stored_stop({"stops": {"2000-01-01": {}}}, DAY, "pace.json") is None
    assert budget.stored_stop({}, DAY, "pace.json") is None


def test_orch_pace_prints_the_budget_line_the_short_burn_and_holds_sessions(
    tmp_path: Path,
) -> None:
    root = tmp_path / "store"
    root.mkdir()
    config = {"stops": {DAY: {"percent": 84, "source": OWNER}}}
    (root / commands.PACE_CONFIG).write_text(json.dumps(config), encoding="utf-8")
    seven = window(83.0, [[MIDNIGHT - 60, 81.0], [NOW, 83.0]], NOW + budget.DAY_S)
    five = window(40.0, [[NOW - 1800, 30.0], [NOW - 900, 32.0], [NOW, 40.0]], NOW + 3600)
    document = {
        "format": snapshot.FORMAT,
        "version": 1,
        "writer": "statusline",
        "written_at": NOW,
        "windows": {"five_hour": five, "seven_day": seven},
    }
    snapshot.write(tmp_path / "statusline.json", document)
    env = {snapshot.DIR_ENV: str(tmp_path), "ORCH_STATE_ROOT": str(root)}

    shown = commands.run(argparse.Namespace(group="pace", action=None), tmp_path, env, lambda: NOW)

    assert "burn 20.0%/h (last 60 min), 20.0%/h (last 30 min), at reset" in shown
    assert f"stop at 84.0% ({OWNER}; budget stop 98.0%)" in shown
    assert "seven_day: used 83.0%" in shown and shown.count("at reset") == 1
    assert "\nadvice: hold\n" in shown
    assert "sessions: no new session (seven_day at 83.0%, today's stop 84.0%)" in shown


def _pace_store(
    tmp_path: Path, config: Mapping[str, object], seven_used: float, rise: float
) -> dict[str, str]:
    root = tmp_path / "store"
    root.mkdir()
    (root / commands.PACE_CONFIG).write_text(json.dumps(config), encoding="utf-8")
    marks = [[MIDNIGHT - 60, seven_used - rise], [NOW, seven_used]]
    seven = window(seven_used, marks, NOW + 4 * budget.DAY_S)
    five = window(40.0, [[NOW - 1800, 30.0], [NOW - 900, 32.0], [NOW, 40.0]], NOW + 3600)
    document = {
        "format": snapshot.FORMAT,
        "version": 1,
        "writer": "statusline",
        "written_at": NOW,
        "windows": {"five_hour": five, "seven_day": seven},
    }
    snapshot.write(tmp_path / "statusline.json", document)
    return {snapshot.DIR_ENV: str(tmp_path), "ORCH_STATE_ROOT": str(root)}


def _shown(tmp_path: Path, env: dict[str, str]) -> str:
    return commands.run(argparse.Namespace(group="pace", action=None), tmp_path, env, lambda: NOW)


def test_under_the_weekly_guard_the_budget_stop_does_not_hold_sessions(tmp_path: Path) -> None:
    shown = _shown(tmp_path, _pace_store(tmp_path, {}, 31.0, 20.0))

    assert "over daily budget" in shown
    assert "weekly guard: not binding under 50% seven_day used (at 31.0%)" in shown
    assert "seven_day: used 31.0%" in shown and shown.split("\n")[2].endswith("; start")
    assert "\nadvice: start\n" in shown
    assert "\nsessions: start 12 more (assumed 5%/h per session from config;" in shown
    assert "five_hour target: 100% at the reset" in shown and "(under target)" in shown


def test_past_the_weekly_guard_the_budget_stop_holds_no_session_but_names_the_refusal(
    tmp_path: Path,
) -> None:
    env = _pace_store(tmp_path, {commands.WEEKLY_GUARD: 30}, 31.0, 20.0)
    shown = _shown(tmp_path, env)

    guard = "from 30% seven_day used the week can lower the five_hour target (at 31.0%)"
    assert f"weekly guard: {guard}" in shown
    assert "\nadvice: start\n" in shown
    assert "\nsessions: start 12 more (assumed 5%/h per session from config;" in shown
    refuses = "so orch send --order and orch start --role worker still refuse a new order"
    line, refused = commands.order_stop(env, NOW, tmp_path)
    assert refused and line.endswith("orch pace advice: close idle")
    assert f"orders: seven_day is at or over today's stop 28.2%, {refuses}" in shown


@pytest.mark.parametrize(
    ("used", "advice", "sessions"),
    [
        (89.9, "start", "start 12 more"),
        (90.0, "hold", "no new session (seven_day at 90.0%"),
        (94.9, "hold", "no new session (seven_day at 94.9%"),
        (95.0, "close idle", "no new session (seven_day at 95.0%"),
    ],
)
def test_a_nearly_full_week_starts_no_session_and_a_full_one_closes_idle(
    tmp_path: Path, used: float, advice: str, sessions: str
) -> None:
    shown = _shown(tmp_path, _pace_store(tmp_path, {}, used, 1.0))

    assert f"\nadvice: {advice}\n" in shown
    assert f"\nsessions: {sessions}" in shown


def _lowered(tmp_path: Path, five: dict[str, object], seven: dict[str, object]) -> str:
    env = _pace_store(tmp_path, {}, 60.0, 1.0)
    path = tmp_path / "statusline.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["windows"] = {"five_hour": five, "seven_day": seven}
    path.write_text(json.dumps(document), encoding="utf-8")
    return _shown(tmp_path, env)


def test_the_week_lowers_the_five_hour_target_and_the_sessions_that_fit(tmp_path: Path) -> None:
    start = NOW - 3 * plan.HOUR_S
    marks = [[start, 0.0], [NOW - 1800, 46.0], [NOW - 900, 48.0], [NOW, 50.0]]
    five = window(50.0, marks, NOW + 2 * plan.HOUR_S)
    seven = window(80.0, [[start - 60, 70.0], [NOW, 80.0]], NOW + 4 * budget.DAY_S)

    shown = _lowered(tmp_path, five, seven)

    even = 30.0 * 100 / 20.0 / (99 / 5)
    goal = 100.0 - (100.0 - even) * 0.4
    assert goal == pytest.approx(63.03, abs=0.01)
    assert "five_hour target: 63.0% (lowered by the week) at the reset" in shown
    assert "projected 66.0% (over target)" in shown and "\nadvice: close idle\n" in shown
    assert "\nsessions: start 1 more (assumed 5%/h per session from config; needed 6.5%/h" in shown
    assert "\nstop: projected 66.0% at the reset is over 63.0%" in shown


@pytest.mark.parametrize("spent", [0.0, 3.0, 10.0, 20.0])
@pytest.mark.parametrize("begun", [49.0, 50.0, 57.0, 70.0, 80.0])
def test_orch_pace_has_the_same_target_as_the_pace_kit(begun: float, spent: float) -> None:
    start, resets, week = NOW - 3 * plan.HOUR_S, NOW + 2 * plan.HOUR_S, NOW + 3 * budget.DAY_S
    fives, sevens = [[start, 0.0], [NOW, 50.0]], [[start - 60, begun], [NOW, begun + spent]]
    pace_kit = pace_cli.pace_plan
    short = pace_kit.Window(300, 50.0, resets, NOW, tuple((at, used) for at, used in fives))
    long = pace_kit.Window(
        10080, begun + spent, week, NOW, tuple((at, used) for at, used in sevens)
    )
    five, seven = window(50.0, fives, resets), window(begun + spent, sevens, week)

    found, measured = target.lowered(five, seven, 50.0, NOW)

    assert found == pytest.approx(pace_kit.target(short, long, Settings()).percent)
    assert (found < 100.0) == (begun > 50.0 and spent >= 4.0)
    assert measured == (begun >= 50.0 and spent >= 4.0)


@pytest.mark.parametrize(
    ("begun", "used", "advice"),
    [(88.0, 92.4, "start"), (88.5, 92.4, "hold"), (90.0, 95.0, "close idle")],
)
def test_a_nearly_full_week_leaves_room_only_with_a_measured_cost(
    tmp_path: Path, begun: float, used: float, advice: str
) -> None:
    resets = NOW + 1800
    start = resets - 5 * plan.HOUR_S
    five = window(32.0, [[start, 0.0], [NOW - 3600, 26.0], [NOW, 32.0]], resets)
    seven = window(used, [[start - 60, begun], [NOW, used]], NOW + 12 * plan.HOUR_S)

    shown = _lowered(tmp_path, five, seven)

    assert f"\nadvice: {advice}\n" in shown
    assert ("sessions: no new session" in shown) == (advice != "start")


@pytest.mark.parametrize(("since", "age"), [(600, 0), (270 * 60, 700)])
def test_the_week_holds_without_a_burn_or_with_an_old_reading_of_the_week(
    tmp_path: Path, since: int, age: int
) -> None:
    start = NOW - since
    five = window(32.0, [[start, 0.0], [NOW, 32.0]], start + 5 * plan.HOUR_S)
    seven = window(92.4, [[start - 60, 88.0], [NOW - age, 92.4]], NOW + 12 * plan.HOUR_S)

    shown = _lowered(tmp_path, five, seven | {"read_at": NOW - age})

    assert "\nadvice: hold\n" in shown


def test_an_owner_stop_of_the_day_holds_sessions_under_the_weekly_guard(tmp_path: Path) -> None:
    config = {"stops": {DAY: {"percent": 31, "source": OWNER}}}
    shown = _shown(tmp_path, _pace_store(tmp_path, config, 31.0, 2.0))

    assert "weekly guard: binds by the owner stop of the day (at 31.0%, guard 50%)" in shown
    assert "\nadvice: close idle\n" in shown
    assert "sessions: no new session (seven_day at 31.0%, today's stop 31.0%)" in shown


@pytest.mark.parametrize("guard", [0, 101, True, "50"])
def test_a_bad_weekly_guard_is_refused_with_an_example(tmp_path: Path, guard: object) -> None:
    (tmp_path / commands.PACE_CONFIG).write_text(
        json.dumps({commands.WEEKLY_GUARD: guard}), encoding="utf-8"
    )

    with pytest.raises(log.RefusedError, match=r"weekly_guard_from_pct as a number above 0"):
        commands.weekly_guard(tmp_path)

    assert commands.weekly_guard(None) == commands.WEEKLY_GUARD_DEFAULT


@pytest.mark.parametrize(
    ("used", "readings", "state", "reach"),
    [
        (
            40.0,
            [[NOW - 1800, 30.0], [NOW, 40.0]],
            "projected 60.0% (under target)",
            "6 working sessions reach",
        ),
        (
            85.0,
            [[NOW - 1800, 80.0], [NOW, 85.0]],
            "projected 95.0% (at target)",
            "3 working sessions reach",
        ),
        (
            85.0,
            [[NOW - 1800, 75.0], [NOW, 85.0]],
            "projected 105.0% (over target)",
            "1 working session reaches",
        ),
    ],
)
def test_the_five_hour_target_line_names_the_projection_and_the_sessions_that_reach_it(
    used: float, readings: list[list[float]], state: str, reach: str
) -> None:
    line = plan.target_line(window(used, readings, NOW + 3600), NOW, 2)

    assert line.startswith(
        f"five_hour target: 100% at the reset {plan.clock(NOW + 3600)}, {state}; "
    )
    assert f"; {reach} it (burn " in line
