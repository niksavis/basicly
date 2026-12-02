from __future__ import annotations

import json
from pathlib import Path

import pytest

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


def _usage(repo: Path, used: float, stop: float) -> None:
    now = int(NOW.timestamp())
    config = {"stops": {DAY: {"percent": stop, "source": "owner 2026-11-29 18:00 UTC"}}}
    (repo / ".orchestrator" / pace.PACE_CONFIG).write_text(json.dumps(config), encoding="utf-8")
    seven = {
        "used_percentage": used,
        "resets_at": now + 4 * 86400,
        "read_at": now,
        "readings": [[now - 19 * 3600, used - 2.0], [now, used]],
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
        match=rf"{command} refuses a new order: seven_day is at or over today's stop "
        r"\(.*stop at 88\.0%.*\)\. Run orch pace",
    ):
        cli.run(argv, repo, SESSION)

    assert len(notes) == 1 and not ran.exists()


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
