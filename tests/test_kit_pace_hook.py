from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from tests.pace_machine import DAY, HOUR, NOW, Machine, Settings, cli, window

hook = cli.pace_hook
PROMPT, TOOL = "UserPromptSubmit", "PostToolUse"


@pytest.fixture
def machine(tmp_path: Path) -> Machine:
    return Machine(tmp_path)


def _ask(
    machine: Machine, event: str = PROMPT, name: str = "one", now: int = NOW, **more: object
) -> str:
    data = json.dumps({"session_id": name, "hook_event_name": event, **more}).encode()
    out = hook.run(
        data,
        "claude",
        machine.state,
        lambda at: (cli.gather("claude", machine.env, at, Settings()), Settings()),
        now,
    )
    if not out:
        return ""
    found = json.loads(out)["hookSpecificOutput"]
    assert found["hookEventName"] == event and out.count("\n") == 1
    return found["additionalContext"]


def _five(machine: Machine, used: float, seven: dict[str, object] | None = None) -> None:
    machine.claude(five=window(used, NOW + 2 * HOUR), seven=seven)


SMALL = (
    "finish and save the running task first, then only small tasks, start nothing new: "
    "one session works, it goes on without helpers"
)


def test_one_line_at_each_change_and_nothing_without_one(machine: Machine) -> None:
    _five(machine, 10.0)
    assert _ask(machine) == ""

    _five(machine, 91.0)
    assert "hold (before: start): " + SMALL + " (5-hour: 91.0% used" in _ask(machine)
    assert _ask(machine) == ""

    _five(machine, 96.0)
    assert "finish (before: hold): " in _ask(machine)
    assert _ask(machine) == ""

    _five(machine, 10.0)
    assert "start (before: finish): one more session or helper fits" in _ask(machine)


def test_the_first_advice_of_a_session_is_shown_when_it_is_not_start(machine: Machine) -> None:
    _five(machine, 96.0)

    assert _ask(machine).startswith(
        "Usage pace of claude: finish: save the work first, then go on in small steps"
    )


def test_each_session_hears_the_same_change(machine: Machine) -> None:
    _five(machine, 91.0)

    assert "hold" in _ask(machine, name="one")
    assert "1 of 2 sessions fits" in _ask(machine, name="two")
    assert "hold: finish and save the running task first" in _ask(machine, name="one")
    assert (_ask(machine, name="one"), _ask(machine, name="two")) == ("", "")


def test_the_weekly_guard_line_comes_once_for_each_weekly_window(machine: Machine) -> None:
    _five(machine, 10.0, seven=window(49.0, NOW + DAY))
    assert _ask(machine) == ""

    _five(machine, 10.0, seven=window(50.0, NOW + DAY))
    effect = "so the week can now lower the target of the shorter window (weekly: 50.0% used"
    assert f"the weekly window reached the weekly guard of 50%, {effect}" in _ask(machine)
    _five(machine, 10.0, seven=window(51.0, NOW + DAY + 5))
    assert _ask(machine) == ""

    later = NOW + 7 * DAY
    machine.claude(
        five=window(10.0, later + 2 * HOUR, read=later),
        seven=window(50.0, later + DAY, read=later),
    )
    assert "reached the weekly guard" in _ask(machine, now=later)


def test_the_guard_line_comes_once_also_without_a_reset_time(machine: Machine) -> None:
    def weekly(used: float, resets: int | None) -> str:
        found = {**window(used, 0), "resets_at": resets}
        _five(machine, 10.0, seven=found)
        return _ask(machine)

    assert "reached the weekly guard" in weekly(60.0, None)
    assert (weekly(60.0, NOW + DAY), weekly(61.0, None)) == ("", "")
    assert weekly(2.0, None) == ""
    assert "reached the weekly guard" in weekly(60.0, None)


def test_calls_at_the_same_time_give_one_line(machine: Machine) -> None:
    machine.run("record", "--host", "claude", stdin=_status(97.0))
    asked = json.dumps({"session_id": "s", "hook_event_name": TOOL}).encode()

    with ThreadPoolExecutor(6) as pool:
        calls = [
            pool.submit(machine.run, "hook", "--host", "claude", stdin=asked) for _ in range(6)
        ]

    assert len([c for c in calls if c.result().stdout]) == 1
    assert [p.suffix for p in (machine.state / "sessions").iterdir()] == [".json"]


def test_a_lock_of_a_dead_call_does_not_silence_the_session(machine: Machine) -> None:
    _five(machine, 91.0)
    lock = hook.place(machine.state, "claude", "one").with_suffix(".lock")
    lock.parent.mkdir(parents=True)
    lock.touch()
    assert _ask(machine, TOOL) == ""

    old = time.time() - 60
    os.utime(lock, (old, old))

    assert "hold" in _ask(machine, TOOL)


def test_a_prompt_gets_the_line_when_the_memory_cannot_be_written(machine: Machine) -> None:
    _five(machine, 96.0)
    (machine.state / "sessions").write_text("a file, not a folder", encoding="utf-8")

    assert "finish" in _ask(machine, PROMPT)
    assert _ask(machine, TOOL) == ""


@pytest.mark.parametrize("args", [(), ("--host", "copilot")])
def test_a_wrong_hook_command_never_ends_with_2(machine: Machine, args: tuple[str, ...]) -> None:
    assert machine.run("hook", *args).returncode == 1


def test_a_huge_number_in_a_state_file_is_no_reading(machine: Machine) -> None:
    _five(machine, 10**400)

    assert machine.host("claude")["state"] == "unknown"


def test_the_guard_and_a_change_share_one_line(machine: Machine) -> None:
    _five(machine, 96.0, seven=window(60.0, NOW + DAY))

    line = _ask(machine)

    assert "finish" in line and "; the weekly window reached" in line and "\n" not in line


def test_unknown_is_silent_and_keeps_the_last_advice(machine: Machine) -> None:
    assert _ask(machine) == ""
    _five(machine, 91.0)
    assert "hold" in _ask(machine)

    assert _ask(machine, now=NOW + HOUR) == ""
    _five(machine, 91.0)
    assert _ask(machine) == ""


def test_between_tools_it_looks_once_a_minute_and_a_prompt_always_looks(machine: Machine) -> None:
    _five(machine, 10.0)
    assert _ask(machine, TOOL) == ""
    _five(machine, 91.0)

    assert _ask(machine, TOOL, now=NOW + 59) == ""
    assert "hold" in _ask(machine, TOOL, now=NOW + 60)
    _five(machine, 96.0)
    assert "finish" in _ask(machine, PROMPT, now=NOW + 61)


def test_a_subagent_is_silent_and_the_main_session_still_hears_it(machine: Machine) -> None:
    _five(machine, 91.0)

    assert _ask(machine, TOOL, agent_id="a1") == ""
    assert "hold" in _ask(machine, TOOL)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"nonsense",
        b"[]",
        b"\xff",
        b"{}",
        b'{"session_id": 3, "hook_event_name": "PostToolUse"}',
    ],
)
def test_a_wrong_input_prints_nothing_and_ends_with_0(machine: Machine, data: bytes) -> None:
    done = machine.run("hook", "--host", "claude", stdin=data)

    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


def _status(used: float) -> bytes:
    five = {"used_percentage": used, "resets_at": int(time.time()) + HOUR}
    return json.dumps({"rate_limits": {"five_hour": five}}).encode()


@pytest.mark.parametrize("host", ["claude", "codex"])
def test_the_command_without_a_source_prints_nothing(machine: Machine, host: str) -> None:
    asked = json.dumps({"session_id": "s", "hook_event_name": PROMPT}).encode()

    done = machine.run("hook", "--host", host, stdin=asked)

    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


def test_the_command_gives_the_json_of_the_host_once(machine: Machine) -> None:
    asked = json.dumps({"session_id": "s", "hook_event_name": PROMPT}).encode()
    machine.run("record", "--host", "claude", stdin=_status(97.0))

    first, second = (machine.run("hook", "--host", "claude", stdin=asked) for _ in range(2))

    found: dict[str, Any] = json.loads(first.stdout)
    assert found["hookSpecificOutput"]["hookEventName"] == PROMPT
    assert "finish" in found["hookSpecificOutput"]["additionalContext"]
    assert (second.returncode, second.stdout) == (0, b"")


def test_a_wrong_settings_file_never_blocks(machine: Machine) -> None:
    target = cli.pace_config.place(machine.env)
    target.parent.mkdir(parents=True)
    target.write_text("hold = 200\n", encoding="utf-8")
    asked = json.dumps({"session_id": "s", "hook_event_name": PROMPT}).encode()

    done = machine.run("hook", "--host", "claude", stdin=asked)

    assert (done.returncode, done.stdout) == (0, b"")
    assert done.stderr.count(b"\n") == 1 and b"hold" in done.stderr


def test_a_new_session_removes_only_files_without_a_change_for_8_days(machine: Machine) -> None:
    _five(machine, 10.0)
    _ask(machine, name="old")
    _ask(machine, name="recent")
    old, recent = (hook.place(machine.state, "claude", name) for name in ("old", "recent"))
    changed = time.time() - 9 * DAY
    os.utime(old, (changed, changed))

    _ask(machine, name="new")

    assert (old.exists(), recent.exists()) == (False, True)


def test_the_text_names_how_many_of_the_sessions_at_work_fit(machine: Machine) -> None:
    marks = [(NOW - 30 * 60, 60.0), (NOW, 78.0)]
    machine.claude(five=window(78.0, NOW + 2 * HOUR, *marks))
    assert "a session that works alone goes on without helpers" in machine.show()

    first = _ask(machine, name="1")
    last = [_ask(machine, name=name) for name in "2345"][-1]
    _ask(machine, name="old", now=NOW - 16 * 60)

    assert "one session works, it goes on without helpers" in first
    told = "1 of 5 sessions fits, the others end their item and rest"
    assert told in last and told in machine.show()
    found = machine.host("claude")
    assert (found["sessions_at_work"], found["sessions_fit"]) == (5, 1)


def test_a_week_near_its_stop_does_not_hide_that_the_5_hour_window_fills_too_fast(
    machine: Machine,
) -> None:
    marks = [(NOW - 30 * 60, 20.0), (NOW, 40.0)]
    machine.claude(window(40.0, NOW + 2 * HOUR, *marks), window(94.0, NOW + 3 * DAY))

    first = _ask(machine, name="1")
    last = [_ask(machine, name=name) for name in "2345"][-1]

    told = "fewer: too many work at the same time"
    alone = "one session works, it goes on without helpers"
    assert f"{told}: {alone} (5-hour: 40.0% used" in first
    assert f"{told}: 3 of 5 sessions fit, the others end their item and rest" in last
    assert machine.host("claude")["sessions_fit"] == 3


def test_a_hold_that_moves_to_the_week_and_back_is_heard(machine: Machine) -> None:
    small, stop = "only small tasks", "hold: complete the running task, start nothing new"
    week = window(93.0, NOW + 2 * DAY)
    machine.claude(window(91.0, NOW + 2 * HOUR), week)
    first = _ask(machine)
    assert small in first and " (5-hour: 91.0% used" in first

    machine.claude(seven=week)
    assert f"{stop} (weekly: 93.0% used" in _ask(machine)
    assert _ask(machine) == ""

    machine.claude(window(92.0, NOW + 2 * HOUR), week)
    assert small in _ask(machine)
    assert _ask(machine) == ""


def test_a_session_hears_when_fewer_sessions_fit_than_it_heard(machine: Machine) -> None:
    def used(half_hour_ago: float, percent: float) -> None:
        marks = [(NOW - 30 * 60, half_hour_ago), (NOW, percent)]
        machine.claude(five=window(percent, NOW + 2 * HOUR, *marks))

    used(40.0, 60.0)
    assert "one session works, it goes on without helpers" in _ask(machine, name="1")
    assert "2 of 5 sessions fit" in [_ask(machine, name=name) for name in "2345"][-1]
    assert "2 of 5 sessions fit" in _ask(machine, name="1")

    used(58.0, 78.0)
    assert "fewer: too many work at the same time: 1 of 5 sessions fits" in _ask(machine, name="1")
    used(40.0, 60.0)
    assert _ask(machine, name="1") == ""


def test_finish_names_no_number_of_sessions_in_the_text_and_in_the_json(machine: Machine) -> None:
    marks = [(NOW - 30 * 60, 70.0), (NOW, 96.0)]
    machine.claude(five=window(96.0, NOW + 2 * HOUR, *marks))
    for name in "12345":
        _ask(machine, name=name)

    found = machine.host("claude")
    assert (found["advice"], found["sessions_fit"]) == ("finish", None)


def test_the_tightest_of_two_short_windows_names_the_number() -> None:
    plan = cli.pace_plan
    paces = [
        plan.Pace(
            plan.Window(minutes, 60.0, NOW + HOUR, NOW, ()),
            60.0,
            burn,
            "recent",
            200.0,
            plan.FEWER,
            over=True,
            allowed=20.0,
        )
        for minutes, burn in ((300, 40.0), (600, 100.0))
    ]

    crowd = plan.decide(paces, NOW, Settings()).crowd
    assert crowd is not None and crowd.window.minutes == 600


def test_a_week_at_its_stop_does_not_say_that_the_limit_is_minutes_away(machine: Machine) -> None:
    machine.claude(window(20.0, NOW + 2 * HOUR), window(95.0, NOW + 3 * DAY))

    assert "finish" in machine.show() and "minutes away" not in machine.show()
    assert machine.host("claude")["advice_basis"] == "used-percent"
