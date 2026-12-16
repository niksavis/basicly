from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from tests.pace_machine import DAY, HOUR, NOW, Machine, Settings, cli, event, limit, window

resume = cli.pace_resume
hook = cli.pace_hook
RESET = NOW + 2 * HOUR + 600


class Clock:
    def __init__(self, at: float) -> None:
        self.at = at
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.at

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.at += seconds


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Machine:
    monkeypatch.setattr(resume.time, "localtime", time.gmtime)
    return Machine(tmp_path)


def _look(machine: Machine, host: str = "claude"):
    return lambda now: cli.gather(host, machine.env, now, Settings())


def _document(machine: Machine, now: int = NOW, host: str = "claude") -> dict:
    return resume.document(_look(machine, host)(now), now)


def _hook(machine: Machine, now: int = NOW, host: str = "claude") -> str:
    data = json.dumps({"session_id": "one", "hook_event_name": "UserPromptSubmit"}).encode()

    def look(at: int):
        return _look(machine, host)(at), Settings()

    out = hook.run(data, host, machine.state, look, now)
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def test_the_document_names_the_reset_and_the_local_cron_minute(machine: Machine) -> None:
    machine.claude(five=window(96.0, RESET))

    assert _document(machine) == {
        "schema": "basicly.pace.resume.v1",
        "host": "claude",
        "state": "known",
        "reason": None,
        "window": "5-hour",
        "resets_at": RESET,
        "resets_at_utc": "2027-01-15T10:10:00Z",
        "resume_at": RESET,
        "cron": "10 10 15 1 *",
    }


@pytest.mark.parametrize(
    ("after_the_hour", "minute"),
    [(0, 1), (1, 1), (60, 1), (61, 2), (1740, 29), (1741, 31), (1800, 31), (3541, 1)],
)
def test_a_job_never_runs_before_the_reset_also_where_the_host_runs_it_early(
    monkeypatch: pytest.MonkeyPatch, after_the_hour: int, minute: int
) -> None:
    monkeypatch.setattr(resume.time, "localtime", time.gmtime)
    resets = NOW + HOUR + after_the_hour
    at = resume.resume_at(resets)

    assert time.gmtime(at).tm_min == minute
    assert 0 <= at - resets < 120


def test_after_the_reset_the_old_reading_gives_no_time(machine: Machine) -> None:
    machine.claude(five=window(96.0, RESET))

    for now in (RESET, RESET + 1):
        found = _document(machine, now)
        assert (found["state"], found["reason"]) == ("unknown", "past-reset")
        assert (found["resets_at"], found["cron"]) == (None, None)


def test_a_host_without_a_usable_short_window_names_the_reason(machine: Machine) -> None:
    assert _document(machine)["reason"] == "no-source"

    machine.claude(seven=window(96.0, NOW + DAY))
    assert _document(machine)["reason"] == "weekly-window"

    machine.claude(seven=window(5.0, NOW + DAY))
    assert _document(machine)["reason"] == "no-short-window"

    machine.claude(five={**window(96.0, 0), "resets_at": None})
    assert _document(machine)["reason"] == "no-reset-time"


def test_the_hook_asks_for_one_resume_per_window(machine: Machine) -> None:
    machine.claude(five=window(91.0, RESET))
    first = _hook(machine)

    assert 'CronCreate with cron "10 10 15 1 *", recurring false' in first
    assert f"resume --host claude --wait {RESET}`" in first
    assert "Without work left, plan none" in first
    assert _hook(machine) == ""

    machine.claude(five=window(96.0, RESET + 30))
    later = _hook(machine)
    assert "finish (before: hold)" in later and "CronCreate" not in later

    machine.claude(five=window(10.0, RESET))
    assert "CronCreate" not in _hook(machine)

    new = RESET + 5 * HOUR
    machine.claude(five=window(96.0, new, read=RESET + HOUR))
    assert f"--wait {new}" in _hook(machine, RESET + HOUR)


def test_a_session_of_the_older_kit_still_gets_the_resume(machine: Machine) -> None:
    machine.claude(five=window(96.0, RESET))
    _hook(machine)
    kept = hook.place(machine.state, "claude", "one")
    kept.write_text('{"advice": "finish", "guard": {}, "checked_at": 1}', encoding="utf-8")

    assert _hook(machine).startswith("Usage pace of claude: resume: if work is left")


def test_a_weekly_stop_gets_no_resume(machine: Machine) -> None:
    machine.claude(five=window(96.0, RESET), seven=window(97.0, NOW + DAY))

    shown = _hook(machine)

    assert "finish" in shown and "resume" not in shown


def test_codex_gets_the_command_that_waits(machine: Machine) -> None:
    machine.rollout(event(NOW, limit(96.0, 300, RESET)))

    shown = _hook(machine, host="codex")

    assert f"resume --host codex --wait {RESET}`" in shown and "CronCreate" not in shown


def test_the_wait_ends_ten_seconds_after_the_reset(machine: Machine) -> None:
    machine.claude(five=window(96.0, RESET))
    clock = Clock(RESET - 90)

    code, line = resume.wait(RESET, _look(machine), clock, clock.sleep)

    assert (code, clock.at) == (0, RESET + 10)
    assert "is over; go on with the saved work" in line


def test_a_wait_for_a_window_that_is_long_over_returns_at_once(machine: Machine) -> None:
    machine.claude(five=window(3.0, RESET + 5 * HOUR, read=RESET + 600))
    clock = Clock(RESET + 900)

    assert resume.wait(RESET, _look(machine), clock, clock.sleep)[0] == 0
    assert clock.slept == []


def test_a_reset_that_moved_is_read_again_until_it_passed(machine: Machine) -> None:
    machine.claude(five=window(96.0, RESET + 120))
    clock = Clock(RESET)

    assert resume.wait(RESET, _look(machine), clock, clock.sleep)[0] == 0
    assert RESET + 120 <= clock.at < RESET + 130


def test_a_window_that_does_not_end_stops_the_wait_after_five_minutes(machine: Machine) -> None:
    machine.claude(five=window(96.0, RESET + 590))
    clock = Clock(RESET)

    code, line = resume.wait(RESET, _look(machine), clock, clock.sleep)

    assert (code, clock.at) == (3, RESET + 310)
    assert "the window still runs" in line


def test_a_new_window_that_is_full_or_a_weekly_stop_does_not_go_on(machine: Machine) -> None:
    clock = Clock(RESET + 60)
    new = window(97.0, RESET + 5 * HOUR, read=RESET + 50)
    machine.claude(five=new)
    assert resume.wait(RESET, _look(machine), clock, clock.sleep)[0] == 3

    weekly = window(96.0, RESET + DAY, read=RESET + 50)
    machine.claude(five=window(96.0, RESET), seven=weekly)
    code, line = resume.wait(RESET, _look(machine), clock, clock.sleep)
    assert code == 3 and "do not go on yet" in line and "weekly" in line


def test_the_command_answers_and_refuses_a_wrong_time(machine: Machine) -> None:
    def run(*args: str) -> tuple[int, str, str]:
        done = machine.run("resume", "--host", "claude", *args)
        return done.returncode, done.stdout.decode(), done.stderr.decode()

    code, out, err = run("--json")
    assert (code, json.loads(out)["reason"], err) == (0, "no-source", "")
    assert run()[:2] == (0, "claude: unknown: the host has no reading on this machine\n")
    assert run("--wait")[0] == 1
    for wrong in ("-5", str(int(time.time()) + 3 * DAY)):
        code, out, err = run("--wait", wrong)
        assert (code, out) == (2, "") and "--wait takes a reset time" in err
    assert run("--wait", str(int(time.time()) - 60))[0] == 0
