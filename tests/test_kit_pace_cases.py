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
    paces = [plan.pace(_window(w), NOW, used.max_age_s, used) for w in case["windows"]]

    found = plan.decide(paces, NOW, used)

    assert (found.advice or "unknown") == case["advice"]
    assert (found.by.window.minutes if found.by else None) == case["decided_by"]
    if "sessions" in case:
        fit = plan.sessions_fit(found.crowd, case["sessions"]) if found.crowd else None
        assert fit == case["sessions_fit"]


def test_the_shared_file_names_the_default_settings() -> None:
    held = asdict(Settings())
    assert {name: held[name] for name in SHARED["settings"]} == SHARED["settings"]
