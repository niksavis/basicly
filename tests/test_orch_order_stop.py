from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests import test_orch_pace_budget as week
from tests.test_orch_goal import (
    DAY,
    NOW,
    PROOF,
    SEND,
    SESSION,
    _session_adapter,
    _start,
    cli,
    fake_tracker,
    log,
    make_repo,
    pace,
    snapshot,
)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


@pytest.fixture
def notes(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    return fake_tracker(monkeypatch)


def _usage(repo: Path, used: float, stop: float | None, rise: float = 2.0) -> None:
    now = int(NOW.timestamp())
    owner = {DAY: {"percent": stop, "source": "owner 2026-11-29 18:00 UTC"}}
    config = {"stops": owner if stop is not None else {}}
    (repo / ".orchestrator" / pace.PACE_CONFIG).write_text(json.dumps(config), encoding="utf-8")
    seven = {
        "used_percentage": used,
        "resets_at": now + 4 * 86400,
        "read_at": now,
        "readings": [[now - 19 * 3600, used - rise], [now, used]],
    }
    five = {
        "used_percentage": 40.0,
        "resets_at": now + 3600,
        "read_at": now,
        "readings": [[now - 1800, 30.0], [now - 900, 32.0], [now, 40.0]],
    }
    document = {
        "format": snapshot.FORMAT,
        "version": 1,
        "writer": "statusline",
        "written_at": now,
        "windows": {"five_hour": five, "seven_day": seven},
    }
    snapshot.write(repo / "usage" / "statusline.json", document)


def _goal(notes: list[dict[str, object]]) -> None:
    notes.append({"id": "dev-1#ev-0", "text": f"[goal {DAY} proj]\nGoal: g\nProof: {PROOF}"})


@pytest.mark.parametrize("command", ["orch send --order", "orch start --role worker"])
def test_a_new_order_at_today_s_stop_is_refused_and_names_orch_pace(
    repo: Path, notes: list[dict[str, object]], command: str
) -> None:
    _goal(notes)
    _usage(repo, 88.0, 88.0)
    ran = _session_adapter(repo)
    argv = list(SEND) if command.startswith("orch send") else _start(repo)

    with pytest.raises(
        log.RefusedError,
        match=rf"{command} refuses a new order: seven_day is at 95% used or more, or at or over a "
        r"stop that a person set for today \(.*stop at 88\.0%.*\)\. Run orch pace",
    ):
        cli.run(argv, repo, SESSION)

    assert len(notes) == 1 and not ran.exists()


@pytest.mark.parametrize("command", ["orch send --order", "orch start --role worker"])
@pytest.mark.parametrize(("used", "refused"), [(94.9, False), (95.0, True)])
def test_without_a_stop_of_a_person_only_a_full_week_refuses_a_new_order(
    repo: Path, notes: list[dict[str, object]], command: str, used: float, refused: bool
) -> None:
    _goal(notes)
    _usage(repo, used, None, 20.0)
    _session_adapter(repo)
    argv = list(SEND) if command.startswith("orch send") else _start(repo)

    if refused:
        with pytest.raises(log.RefusedError, match=rf"{command} refuses a new order"):
            cli.run(argv, repo, SESSION)
    else:
        assert cli.run(argv, repo, SESSION) == 0


@pytest.mark.parametrize("stop", [None, 60, 86, 100])
@pytest.mark.parametrize("used", [49.0, 60.0, 85.0, 90.0, 94.9, 95.0])
def test_the_order_commands_name_the_advice_that_orch_pace_gives_for_the_week(
    tmp_path: Path, used: float, stop: int | None
) -> None:
    config = {"stops": {week.DAY: {"percent": stop, "source": week.OWNER}}} if stop else {}
    env = week._pace_store(tmp_path, config, used, 20.0)
    shown = week._shown(tmp_path, env).split("\n")[2]

    line, refused = pace.order_stop(env, week.NOW, tmp_path)

    assert shown.startswith("seven_day: used")
    assert line.rsplit(": ", 1)[1] == shown.rsplit("; ", 1)[1]
    assert refused == (used >= 95.0 or (stop is not None and used >= stop))


def test_a_stop_order_at_today_s_stop_passes_as_an_exempt_use(
    repo: Path, notes: list[dict[str, object]]
) -> None:
    _goal(notes)
    _usage(repo, 88.0, 88.0)

    assert cli.run([*SEND, "--purpose", "stop", "--purpose-record", "proj-13"], repo, SESSION) == 0

    assert str(notes[-1]["text"]).splitlines()[0] == f"[exempt {DAY} proj stop proj-13]"


def test_an_order_under_today_s_stop_carries_the_stop_line_in_its_limits(
    repo: Path, notes: list[dict[str, object]], capsys: pytest.CaptureFixture[str]
) -> None:
    _goal(notes)
    _usage(repo, 85.0, 88.0)

    assert cli.run(list(SEND), repo, SESSION) == 0

    shown = capsys.readouterr().out.splitlines()
    limits = next(line for line in shown if line.startswith("Limits"))
    assert limits.startswith("Limits: l; seven_day today: used 2.0 since")
    assert "stop at 88.0%" in limits and limits.endswith("orch pace advice: start")
    assert len(notes) == 1


def test_an_order_with_no_usage_reading_names_the_unknown_stop(
    repo: Path, notes: list[dict[str, object]], capsys: pytest.CaptureFixture[str]
) -> None:
    _goal(notes)

    assert cli.run(list(SEND), repo, SESSION) == 0

    unknown = "Limits: l; today's stop unknown (no fresh usage snapshot); run orch pace"
    assert unknown in capsys.readouterr().out
