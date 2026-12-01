from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "kit" / "orch"
sys.path.insert(0, str(PACKAGE))

snapshot = importlib.import_module("orch_pace.snapshot")
plan = importlib.import_module("orch_pace.plan")
commands = importlib.import_module("orch_pace.commands")
record = importlib.import_module("orch_relay.record")
log = importlib.import_module("orch_lessons.log")
costs = importlib.import_module("orch_pace.costs")
kit_note = importlib.import_module("orch_state.note")
state_store = importlib.import_module("orch_state.store")

NOW = 1_800_000_000
FIVE_RESET = NOW + 2 * 3600
SEVEN_RESET = NOW + 3 * 24 * 3600
GLYPHS = b"model \xe2\x96\x88\xe2\x96\x91 42%\n"


def status(five: float = 40.0, seven: float = 20.0) -> dict[str, object]:
    return {
        "model": {"display_name": "Opus"},
        "rate_limits": {
            "five_hour": {"used_percentage": five, "resets_at": FIVE_RESET},
            "seven_day": {"used_percentage": seven, "resets_at": SEVEN_RESET},
        },
    }


def merged(old: object, five: float, at: int, resets: int = FIVE_RESET) -> object:
    return snapshot.merge(old, {"five_hour": (five, resets)}, at, "test")


def five(document: object) -> dict[str, object]:
    return snapshot.windows(document)["five_hour"]


def test_an_older_writer_cannot_lower_the_percent_or_refresh_the_reading() -> None:
    first = merged(None, 50.0, NOW)
    assert merged(first, 45.0, NOW + 120) is None
    assert merged(first, 50.0, NOW + 120, resets=FIVE_RESET - 5 * 3600) is None
    assert five(first)["read_at"] == NOW


def test_a_reading_after_its_reset_time_is_dropped() -> None:
    assert merged(None, 10.0, FIVE_RESET) is None


def test_readings_keep_one_minute_steps_and_restart_at_a_new_window() -> None:
    doc = merged(None, 10.0, NOW)
    doc = merged(doc, 11.0, NOW + 30)
    doc = merged(doc, 12.0, NOW + 50)
    assert five(doc)["readings"] == [[NOW, 10.0], [NOW + 50, 12.0]]
    doc = merged(doc, 13.0, NOW + 70)
    assert five(doc)["readings"] == [[NOW, 10.0], [NOW + 50, 12.0], [NOW + 70, 13.0]]
    doc = merged(doc, 2.0, NOW + 200, resets=FIVE_RESET + 5 * 3600)
    assert five(doc)["readings"] == [[NOW + 200, 2.0]]
    assert five(doc)["previous"] == [[NOW, 10.0], [NOW + 50, 12.0], [NOW + 70, 13.0]]
    doc = merged(doc, 3.0, NOW + 300, resets=FIVE_RESET + 5 * 3600)
    assert five(doc)["previous"] == [[NOW, 10.0], [NOW + 50, 12.0], [NOW + 70, 13.0]]


def test_a_window_missing_from_the_input_keeps_its_old_value() -> None:
    both = {"five_hour": (10.0, FIVE_RESET), "seven_day": (5.0, SEVEN_RESET)}
    doc = merged(snapshot.merge(None, both, NOW, "test"), 12.0, NOW + 100)
    assert snapshot.windows(doc)["seven_day"]["used_percentage"] == 5.0


def window(used: float, readings: list[list[float]], resets: int = FIVE_RESET) -> dict[str, object]:
    return {
        "used_percentage": used,
        "resets_at": resets,
        "read_at": readings[-1][0],
        "readings": readings,
    }


@pytest.mark.parametrize(
    ("start", "end", "advice"),
    [
        (30.0, 35.0, "start"),
        (40.0, 50.0, "hold"),
        (40.0, 70.0, "close idle"),
        (95.0, 95.0, "close idle"),
    ],
)
def test_the_projection_at_reset_picks_the_advice(start: float, end: float, advice: str) -> None:
    found = plan.pace("five_hour", window(end, [[NOW - 1800, start], [NOW, end]]), NOW)
    assert found.basis == plan.RECENT
    assert found.rate == pytest.approx((end - start) * 2)
    assert found.projected == pytest.approx(end + (end - start) * 4)
    assert found.advice == advice


def test_few_readings_fall_back_to_the_window_average() -> None:
    found = plan.pace("five_hour", window(30.0, [[NOW, 30.0]]), NOW)
    assert found.basis == plan.AVERAGE
    assert found.rate == pytest.approx(10.0)
    assert found.projected == pytest.approx(50.0)
    assert found.advice == "start"


def test_the_seven_day_window_uses_its_average_and_caps_the_advice() -> None:
    seven = window(60.0, [[NOW - 7200, 10.0], [NOW, 60.0]], resets=SEVEN_RESET)
    found = plan.pace("seven_day", seven, NOW)
    assert found.basis == plan.AVERAGE
    assert found.rate == pytest.approx(60.0 / (4 * 24))
    assert found.advice == "close idle"
    calm = plan.pace("five_hour", window(10.0, [[NOW - 1800, 9.0], [NOW, 10.0]]), NOW)
    assert calm.advice == "start"
    assert plan.overall([calm, found]) == "close idle"


def write_snapshot(target: Path, five_window: dict[str, object]) -> None:
    document = {
        "format": snapshot.FORMAT,
        "version": 1,
        "writer": target.stem,
        "written_at": NOW,
        "windows": {"five_hour": five_window},
    }
    snapshot.write(target, document)


def test_orch_pace_prints_both_windows_and_the_advice(tmp_path: Path) -> None:
    env = {snapshot.DIR_ENV: str(tmp_path)}
    assert snapshot.record(json.dumps(status(five=30.0)).encode(), env, NOW - 1800, "test")
    assert snapshot.record(json.dumps(status(five=35.0)).encode(), env, NOW, "test")
    args = argparse.Namespace(group="pace", action=None)
    shown = commands.run(args, tmp_path, env, lambda: NOW)
    assert "five_hour: used 35.0%" in shown
    assert "burn 10.0%/h (last 60 min), 10.0%/h (last 30 min), at reset 55.0%" in shown
    assert "seven_day: used 20.0%" in shown
    assert "\nadvice: start\n" in shown
    assert shown.endswith(
        "not read (no git repository above " + str(tmp_path) + "; run orch inside the repository)"
    )


def test_orch_pace_refuses_a_missing_stale_or_foreign_snapshot(tmp_path: Path) -> None:
    target = tmp_path / "statusline.json"
    env = {snapshot.DIR_ENV: str(tmp_path)}
    args = argparse.Namespace(group="pace", action=None)
    with pytest.raises(log.RefusedError, match="no usage snapshot in"):
        commands.run(args, tmp_path, env, lambda: NOW)
    write_snapshot(target, window(30.0, [[NOW - 601, 30.0]]))
    with pytest.raises(log.RefusedError, match=r"statusline\.json: stale"):
        commands.run(args, tmp_path, env, lambda: NOW)
    target.write_text(json.dumps({"format": snapshot.FORMAT, "version": 2}), encoding="utf-8")
    with pytest.raises(log.RefusedError, match="version 2; this orch reads version 1"):
        commands.run(args, tmp_path, env, lambda: NOW)


def test_orch_pace_skips_a_torn_file_and_reads_the_valid_one(tmp_path: Path) -> None:
    write_snapshot(tmp_path / "statusline.json", window(30.0, [[NOW - 60, 30.0]]))
    torn = (tmp_path / "statusline.json").read_text(encoding="utf-8")
    (tmp_path / "handily-board.json").write_text(torn[: len(torn) // 2], encoding="utf-8")
    args = argparse.Namespace(group="pace", action=None)
    shown = commands.run(args, tmp_path, {snapshot.DIR_ENV: str(tmp_path)}, lambda: NOW)
    assert "fresh from: statusline" in shown
    assert "five_hour: used 30.0%" in shown


def test_orch_pace_takes_the_highest_fresh_reading_of_all_writers(tmp_path: Path) -> None:
    write_snapshot(tmp_path / "statusline.json", window(30.0, [[NOW - 60, 30.0]]))
    write_snapshot(tmp_path / "handily-board.json", window(34.0, [[NOW - 120, 34.0]]))
    write_snapshot(tmp_path / "old.json", window(90.0, [[NOW - 900, 90.0]]))
    args = argparse.Namespace(group="pace", action=None)
    shown = commands.run(args, tmp_path, {snapshot.DIR_ENV: str(tmp_path)}, lambda: NOW)
    assert "fresh from: handily-board, statusline" in shown
    assert "five_hour: used 34.0%" in shown


def test_a_young_window_projects_only_its_used_percent() -> None:
    young = plan.pace("five_hour", window(4.0, [[NOW, 4.0]], resets=NOW + 5 * 3600 - 660), NOW)
    assert young.rate is None
    assert young.projected == pytest.approx(4.0)
    assert young.advice == "start"
    week = window(16.0, [[NOW, 16.0]], resets=NOW + 7 * 24 * 3600 - 8 * 3600)
    early = plan.pace("seven_day", week, NOW)
    assert early.rate is None
    assert early.advice == "start"


class FakeLedger:
    def __init__(self) -> None:
        self.notes: list[str] = []

    def __call__(self, argv: list[str]) -> str:
        if argv[2] == "comment":
            self.notes.append(argv[-1])
            return "{}"
        entries = [{"text": text} for text in self.notes]
        return json.dumps({"comment_log": entries, "fields": {"issue_type": "task"}})


def tracker(tmp_path: Path, ledger: Callable[[list[str]], str]) -> object:
    cli = tmp_path / record.TRACKER_CLI
    cli.parent.mkdir(parents=True, exist_ok=True)
    cli.write_text("", encoding="utf-8")
    return record.Tracker(tmp_path, ledger)


def test_orch_pace_note_records_the_percent_change_of_an_item(tmp_path: Path) -> None:
    target = tmp_path / "statusline.json"
    env = {snapshot.DIR_ENV: str(tmp_path)}
    ledger = FakeLedger()
    found = tracker(tmp_path, ledger)
    write_snapshot(target, window(30.0, [[NOW, 30.0]]))
    start = argparse.Namespace(group="pace", action="note", record="x-1", moment="start")
    commands.note(start, tmp_path, env, NOW, found)
    write_snapshot(target, window(42.5, [[NOW + 600, 42.5]]))
    done = argparse.Namespace(group="pace", action="note", record="x-1", moment="done")
    commands.note(done, tmp_path, env, NOW + 600, found)
    assert ledger.notes == [
        f"[pace start] five_hour=30.0 resets_at={FIVE_RESET} by=manual",
        f"[pace done] five_hour=42.5 resets_at={FIVE_RESET} change=12.5 type=task by=manual",
    ]
    later = window(5.0, [[NOW + 900, 5.0]], resets=FIVE_RESET + 5 * 3600)
    write_snapshot(target, later)
    commands.note(done, tmp_path, env, NOW + 900, found)
    assert ledger.notes[-1].endswith("change=unknown_crossed_reset type=task by=manual")


def test_orch_pace_note_done_without_a_start_is_refused(tmp_path: Path) -> None:
    write_snapshot(tmp_path / "statusline.json", window(30.0, [[NOW, 30.0]]))
    done = argparse.Namespace(group="pace", action="note", record="x-2", moment="done")
    env = {snapshot.DIR_ENV: str(tmp_path)}
    with pytest.raises(log.RefusedError, match="orch pace note x-2 start"):
        commands.note(done, tmp_path, env, NOW, tracker(tmp_path, FakeLedger()))


def test_under_a_hold_two_readings_ten_minutes_apart_name_the_sessions_that_fit() -> None:
    held = window(80.0, [[NOW - 600, 79.5], [NOW, 80.0]])

    count, basis = plan.fit(held, NOW, 1)

    assert count == 3
    assert "burn 3.0%/h over the last 10 min with 1 working" in basis
    assert plan.fit_line(held, NOW, 1).startswith("fit: 3 working sessions fit until the reset")


@pytest.mark.parametrize(
    ("readings", "working", "why"),
    [
        ([[NOW - 300, 79.0], [NOW, 80.0]], 1, "span under 10 min"),
        ([[NOW - 3000, 70.0], [NOW - 2400, 75.0]], 1, "span under 10 min"),
        ([[NOW - 600, 79.0], [NOW, 80.0]], 0, "no session is working"),
        ([[NOW - 600, 80.0], [NOW, 80.0]], 1, "no use measured"),
    ],
)
def test_the_fit_is_unknown_without_a_recent_rate_or_a_working_session(
    readings: list[list[float]], working: int, why: str
) -> None:
    line = plan.fit_line(window(80.0, readings), NOW, working)

    assert line.startswith("fit: unknown (")
    assert why in line


@pytest.mark.parametrize(
    ("used", "readings", "working", "shown"),
    [
        (
            57.0,
            [[NOW - 1200, 55.0], [NOW, 57.0]],
            1,
            "sessions: start 2 more (needed 21.5%/h until the reset, "
            "6.0%/h per working session, 1 working, 3 fit)",
        ),
        (
            80.0,
            [[NOW - 900, 78.0], [NOW, 80.0]],
            2,
            "sessions: hold at 2 (needed 10.0%/h until the reset, "
            "4.0%/h per working session, 2 working, 2 fit)",
        ),
        (
            80.0,
            [[NOW - 600, 78.0], [NOW, 80.0]],
            4,
            "sessions: start none; let 1 of 4 finish (needed 10.0%/h until the reset, "
            "3.0%/h per working session, 4 working, 3 fit)",
        ),
        (
            80.0,
            [[NOW - 600, 79.0], [NOW, 80.0]],
            0,
            "sessions: start 2 more (assumed 5%/h per session from config; needed 10.0%/h until "
            "the reset, 0 working, 2 fit; no measured burn: no session is working)",
        ),
        (
            80.0,
            [[NOW - 600, 80.0], [NOW, 80.0]],
            1,
            "sessions: start 1 more (assumed 5%/h per session from config; needed 10.0%/h until "
            "the reset, 1 working, 2 fit; no measured burn: no use measured",
        ),
    ],
)
def test_the_sessions_line_names_how_many_to_start_hold_or_let_finish(
    used: float, readings: list[list[float]], working: int, shown: str
) -> None:
    line = plan.sessions_line(window(used, readings), NOW, working, 5.0)

    assert line.startswith(shown)


def test_an_idle_window_after_a_reset_says_start_from_the_config_rate(tmp_path: Path) -> None:
    (tmp_path / commands.PACE_CONFIG).write_text('{"session_rate_pct_per_hour": 4}', "utf-8")
    old = window(90.0, [[NOW - 600, 89.0], [NOW - 300, 90.0]], resets=NOW - 60)

    line = plan.sessions_line(old, NOW, 0, commands.session_rate(tmp_path))

    assert line == (
        "sessions: start 5 more (assumed 4%/h per session from config; needed 20.0%/h until "
        "the reset, 0 working, 5 fit; no measured burn: the window reset and has no reading yet)"
    )
    assert commands.session_rate(None) == commands.SESSION_RATE_DEFAULT
    (tmp_path / commands.PACE_CONFIG).write_text('{"session_rate_pct_per_hour": 0}', "utf-8")
    with pytest.raises(log.RefusedError, match="needs session_rate_pct_per_hour as a number"):
        commands.session_rate(tmp_path)


class RankedTracker:
    def __init__(self, ranks: dict[str, int]) -> None:
        self.ranks = ranks
        self.shown: list[str] = []

    def show(self, item: str) -> dict[str, object]:
        self.shown.append(item)
        return {"fields": {"priority": self.ranks[item]}} if item in self.ranks else {}


def test_over_the_reset_target_orch_pace_names_the_sessions_to_stop_idle_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snaps, root = tmp_path / "snapshots", tmp_path / "state"
    snaps.mkdir()
    root.mkdir()
    env = {snapshot.DIR_ENV: str(snaps), state_store.ROOT_ENV: str(root)}
    assert snapshot.record(json.dumps(status(five=88.0)).encode(), env, NOW - 600, "test")
    assert snapshot.record(json.dumps(status(five=90.0)).encode(), env, NOW, "test")
    sessions = {
        "s1": {"name": "alpha", "state": "idle"},
        "s2": {"name": "beta", "state": "working", "item": "acme-2"},
        "s3": {"name": "gamma", "state": "working", "item": "acme-1"},
        "s4": {"name": "delta", "state": "working"},
        "s5": {"name": "Orchestrator", "state": "working"},
    }
    for session, fields in sessions.items():
        state_store.save(root, session, fields, state_store.utc_now)
    monkeypatch.setattr(costs, "lines", lambda *_a: [])
    ranked = RankedTracker({"acme-1": 1, "acme-2": 2})

    shown = commands.show(env, NOW, tmp_path, ranked)

    stop = next(line for line in shown.splitlines() if line.startswith("stop:"))
    assert stop == (
        "stop: projected 150.0% at the reset is over 100%; stop 3 of 4, idle first, then the "
        "lowest priority, down to 1 working: alpha (idle), delta (priority unknown), "
        "beta (P2 acme-2)"
    )
    assert sorted(ranked.shown) == ["acme-1", "acme-2"]


def test_under_the_reset_target_orch_pace_names_no_session_to_stop(tmp_path: Path) -> None:
    env = {snapshot.DIR_ENV: str(tmp_path)}
    assert snapshot.record(json.dumps(status(five=30.0)).encode(), env, NOW - 1800, "test")
    assert snapshot.record(json.dumps(status(five=35.0)).encode(), env, NOW, "test")

    shown = commands.run(argparse.Namespace(group="pace", action=None), tmp_path, env, lambda: NOW)

    assert "\nstop:" not in shown
