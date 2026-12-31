from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

import pytest

from tests.pace_machine import KIT, Settings, cli

plan = cli.pace_plan
SHARED = json.loads((KIT / "advice_cases.json").read_text(encoding="utf-8"))
NOW = SHARED["now"]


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


def test_the_shared_file_names_the_default_settings() -> None:
    held = asdict(Settings())
    assert {name: held[name] for name in SHARED["settings"]} == SHARED["settings"]
