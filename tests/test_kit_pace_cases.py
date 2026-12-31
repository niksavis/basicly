from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

import pytest

from tests.pace_machine import KIT, Settings, cli

plan = cli.pace_plan
SHARED = json.loads((KIT / "advice_cases.json").read_text(encoding="utf-8"))
NOW = SHARED["now"]
HOUR = 3600


def _window(given: dict[str, Any]) -> Any:
    marks = tuple((float(at), float(used)) for at, used in given["readings"])
    return plan.Window(
        given["minutes"], given["used_percent"], given["resets_at"], given["read_at"], marks
    )


@pytest.mark.parametrize("case", SHARED["cases"], ids=lambda case: case["name"])
def test_the_shared_readings_give_the_shared_advice(case: dict[str, Any]) -> None:
    used = Settings()
    paces = plan.paces([_window(w) for w in case["windows"]], NOW, used.max_age_s, used)

    found = plan.decide(paces, NOW, used)

    assert (found.advice or "unknown") == case["advice"]
    assert (found.by.window.minutes if found.by else None) == case["decided_by"]
    if "sessions" in case:
        fit = plan.sessions_fit(found.crowd, case["sessions"]) if found.crowd else None
        assert fit == case["sessions_fit"]


def test_the_case_of_49_percent_has_the_target_that_the_week_allows() -> None:
    case = next(c for c in SHARED["cases"] if c["name"].startswith("49 percent"))
    used = Settings()

    five, week = plan.paces([_window(w) for w in case["windows"]], NOW, used.max_age_s, used)

    begun, price = 57.0, 7.0 * 100 / 49.0
    fit = (416880 + 13320) / 18000
    full, even = 100.0, 43.0 * 100 / fit / price
    weight = 7.0 / 50.0
    assert five.goal.begun == begun
    assert five.goal.price == pytest.approx(price)
    assert five.goal.fit == pytest.approx(fit)
    assert five.goal.full == full
    assert five.goal.even == pytest.approx(even)
    assert five.goal.weight == pytest.approx(weight)
    assert five.goal.percent == pytest.approx(full - (full - even) * weight)
    assert five.goal.percent == pytest.approx(87.76, abs=0.01)
    assert (week.advice, week.goal) == ("start", None)


def _measured(resets: int, used: float, age: int) -> tuple[list[Any], Any]:
    settings, start = Settings(), resets - 5 * HOUR
    fives, sevens = ((start, 0.0), (NOW - 1800, 40.0), (NOW, 41.0)), ((start - 60, 86.0),)
    short = plan.Window(300, 41.0, resets, NOW, fives)
    week = plan.Window(10080, used, NOW + 6 * HOUR, NOW - age, sevens)
    return plan.paces([short, week], NOW, settings.max_age_s, settings), settings


@pytest.mark.parametrize(("old", "advice"), [(89.0, "start"), (93.0, "steady"), (97.0, "finish")])
def test_an_old_weekly_reading_without_a_reset_time_counts_for_one_hour(
    old: float, advice: str
) -> None:
    used = Settings()
    short = plan.Window(300, 10.0, NOW + 2 * HOUR, NOW, ())
    week = plan.Window(10080, old, None, NOW - 30 * 60, ())

    paces = plan.paces([short, week], NOW, used.max_age_s, used)

    assert plan.decide(paces, NOW, used).advice == advice


@pytest.mark.parametrize(
    ("age", "used", "advice"),
    [(0, 93.0, "start"), (600, 93.0, "start"), (0, 95.0, "finish"), (1800, 95.0, "finish")],
)
def test_a_measured_cost_lets_the_lowered_target_decide_until_the_weekly_stop(
    age: int, used: float, advice: str
) -> None:
    paces, settings = _measured(NOW + HOUR, used, age)

    assert plan.decide(paces, NOW, settings).advice == advice


@pytest.mark.parametrize(
    ("resets", "age"),
    [
        pytest.param(NOW - 60, 0, id="the 5-hour window is over"),
        pytest.param(NOW + HOUR, 11 * 60, id="the reading of the week is old"),
    ],
)
def test_the_week_says_steady_when_the_measured_cost_cannot_be_used(resets: int, age: int) -> None:
    paces, settings = _measured(resets, 93.0, age)

    assert plan.decide(paces, NOW, settings).advice == "steady"


@pytest.mark.parametrize(("since", "advice"), [(600, "steady"), (270 * 60, "start")])
def test_the_week_says_steady_before_the_5_hour_window_has_a_projection(
    since: int, advice: str
) -> None:
    settings, start = Settings(), NOW - since
    short = plan.Window(300, 32.0, start + 5 * HOUR, NOW, ((start, 0.0), (NOW, 32.0)))
    week = plan.Window(10080, 92.4, NOW + 6 * HOUR, NOW, ((start - 60, 88.0), (NOW, 92.4)))

    paces = plan.paces([short, week], NOW, settings.max_age_s, settings)

    assert (paces[0].burn is None) == (advice == "steady")
    assert plan.decide(paces, NOW, settings).advice == advice


def test_the_shared_file_names_the_default_settings() -> None:
    held = asdict(Settings())
    assert {name: held[name] for name in SHARED["settings"]} == SHARED["settings"]
