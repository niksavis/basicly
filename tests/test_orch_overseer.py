from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / ".basicly" / "core" / "kit" / "orch"
sys.path.insert(0, str(PACKAGE))

overseer = importlib.import_module("orch_state.overseer")
hook = importlib.import_module("orch_state.overseer_hook")
store = importlib.import_module("orch_state.store")
reporter = importlib.import_module("orch_state.reporter")
log = importlib.import_module("orch_lessons.log")
cli = importlib.import_module("orch_lessons.cli")
retro = importlib.import_module("orch_lessons.retro")

HOST = "machine-1"
ORCH = "0a1b2c3d-orchestrator"
FIRST = "11111111-overseer"
SECOND = "22222222-overseer"
NOW = datetime(2026, 12, 2, 20, 0, tzinfo=UTC)
LIVE_PIDS = {100, 200, 300}


def alive(pid: int, _began: int) -> bool:
    return pid in LIVE_PIDS


def dead(_pid: int, _began: int) -> bool:
    return False


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    root = tmp_path / ".orchestrator"
    (root / "lessons").mkdir(parents=True)
    (root / "lessons" / log.MARKER).write_text("", encoding="utf-8")
    (root / store.SESSIONS).mkdir()
    orchestrator(root, ORCH)
    return tmp_path


def orchestrator(root: Path, session: str, pid: int = 100, host: str = HOST) -> None:
    record = {"name": "Orchestrator", "pid": pid, "pid_start": 1, "host": host}
    store.session_path(root, session).write_text(json.dumps(record), encoding="utf-8")


def event(session: str, name: str = "PreToolUse", **extra: object) -> dict[str, object]:
    return {"hook_event_name": name, "agent_type": "overseer", "session_id": session, **extra}


def decide(
    workspace: Path, payload: dict[str, object], now: datetime = NOW, pid: int = 200
) -> str | None:
    return hook.decide(
        {"cwd": str(workspace), **payload},
        {},
        lambda: now,
        overseer.Place(alive, HOST),
        lambda: {"pid": pid, "pid_start": 1},
    )


def seat(workspace: Path) -> dict[str, object]:
    return overseer.seat(workspace / ".orchestrator")


def test_session_start_admits_one_overseer_under_one_orchestrator(workspace: Path) -> None:
    assert decide(workspace, event(FIRST, "SessionStart")) is None

    held = seat(workspace)
    assert held["session"] == FIRST
    assert held["parent_session"] == ORCH
    assert held["host"] == HOST
    assert held["pid"] == 200
    assert held["lease_until"] == (NOW + overseer.RENEW).isoformat(timespec="seconds")


def test_the_first_tool_call_admits_when_session_start_did_not_run(workspace: Path) -> None:
    assert decide(workspace, event(FIRST)) is None
    assert seat(workspace)["session"] == FIRST


def test_a_second_overseer_is_refused_at_every_tool_call(workspace: Path) -> None:
    decide(workspace, event(FIRST, "SessionStart"))

    refused = decide(workspace, event(SECOND), pid=300)

    assert refused is not None
    assert "holds the seat" in refused
    assert "orch overseer check" in refused
    assert seat(workspace)["session"] == FIRST


def test_the_hook_blocks_a_refused_tool_call_and_only_informs_at_session_start(
    workspace: Path,
) -> None:
    root = workspace / ".orchestrator"
    root.joinpath(store.SESSIONS, f"{ORCH}.json").unlink()
    payload = {"cwd": str(workspace), **event(FIRST)}

    code, text = hook.run(json.dumps(payload), {})
    start_code, start_text = hook.run(
        json.dumps({**payload, "hook_event_name": "SessionStart"}), {}
    )

    assert code == hook.BLOCK
    assert "0 live Orchestrator" in text
    assert "orch overseer check" in text
    assert start_code == 0
    assert "orch overseer check" in start_text


def test_a_session_of_another_agent_passes_untouched(workspace: Path) -> None:
    payload = {**event(FIRST), "agent_type": "orchestrator"}
    assert decide(workspace, payload) is None
    assert seat(workspace) == {}


def test_an_overseer_subagent_is_refused(workspace: Path) -> None:
    refused = decide(workspace, {**event(FIRST), "agent_id": "a-1"})
    assert refused is not None
    assert "main session" in refused
    assert "orch overseer check" in refused


@pytest.mark.parametrize("setup", ["none", "two", "other-host", "dead"])
def test_an_overseer_starts_only_under_exactly_one_live_orchestrator_on_this_host(
    workspace: Path, setup: str
) -> None:
    root = workspace / ".orchestrator"
    if setup == "none":
        store.session_path(root, ORCH).unlink()
    if setup == "two":
        orchestrator(root, "33333333-orchestrator", pid=300)
    if setup == "other-host":
        orchestrator(root, ORCH, host="machine-2")
    if setup == "dead":
        orchestrator(root, ORCH, pid=999)

    refused = decide(workspace, event(FIRST, "SessionStart"))

    assert refused is not None
    assert "exactly one" in refused
    assert "orch overseer check" in refused
    assert seat(workspace) == {}


def test_a_live_seat_from_another_host_refuses_the_start(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    lease = (NOW + timedelta(minutes=5)).isoformat(timespec="seconds")
    other = {
        "session": SECOND,
        "host": "machine-2",
        "pid": 999,
        "pid_start": 1,
        "lease_until": lease,
    }
    (root / overseer.SEAT).write_text(json.dumps(other), encoding="utf-8")

    refused = decide(workspace, event(FIRST, "SessionStart"))

    assert refused is not None
    assert "machine-2" in refused
    assert "orch overseer check" in refused


def test_a_seat_with_an_expired_lease_is_taken_over(workspace: Path) -> None:
    decide(workspace, event(FIRST, "SessionStart"))
    later = NOW + overseer.RENEW + timedelta(seconds=1)

    assert decide(workspace, event(SECOND), now=later, pid=300) is None
    assert seat(workspace)["session"] == SECOND


def test_each_tool_call_renews_the_lease(workspace: Path) -> None:
    decide(workspace, event(FIRST, "SessionStart"))
    later = NOW + timedelta(minutes=10)

    assert decide(workspace, event(FIRST), now=later) is None
    assert seat(workspace)["lease_until"] == (later + overseer.RENEW).isoformat(timespec="seconds")


def test_a_renewal_never_shortens_the_sleep_lease(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    rules = workspace / overseer.RULES
    rules.parent.mkdir(parents=True)
    rules.write_text("---\nmodel: opus\ncadence: 2h\n---\nbody\n", encoding="utf-8")
    decide(workspace, event(FIRST, "SessionStart"))

    said = overseer.sleep(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW)
    decide(workspace, event(FIRST), now=NOW + timedelta(minutes=1))

    expected = (NOW + timedelta(hours=2, minutes=15)).isoformat(timespec="seconds")
    assert expected in said
    assert seat(workspace)["lease_until"] == expected


def test_sleep_refuses_without_a_cadence_and_for_another_session(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))

    with pytest.raises(log.RefusedError, match="no cadence"):
        overseer.sleep(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW)
    with pytest.raises(log.RefusedError, match="holds the Overseer seat"):
        overseer.sleep(root, {"CLAUDE_CODE_SESSION_ID": SECOND}, NOW)


def test_a_released_overseer_is_refused_at_its_next_tool_call(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    overseer.release(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW)

    refused = decide(workspace, event(FIRST), now=NOW + timedelta(minutes=1))

    assert refused is not None
    assert "stopped or released" in refused
    assert seat(workspace)["lease_until"] == ""
    assert seat(workspace)["released_at"] == NOW.isoformat(timespec="seconds")


def test_a_new_session_takes_the_seat_after_a_release(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    overseer.release(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW)

    assert overseer.check(root, NOW, alive, HOST).startswith("no Overseer is live")
    assert decide(workspace, event(SECOND), pid=300) is None
    assert seat(workspace)["session"] == SECOND


def test_an_overseer_stopped_for_an_unread_stop_request_stays_stopped(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    overseer.stop(
        root, argparse.Namespace(wait=False, force=False), lambda: NOW, overseer.Place(alive, HOST)
    )
    decide(workspace, event(FIRST), now=NOW + timedelta(minutes=5))
    later = NOW + timedelta(minutes=11)
    overseer.check(root, later, alive, HOST)

    refused = decide(workspace, event(FIRST), now=later)

    assert refused is not None
    assert "stopped or released" in refused
    assert seat(workspace)["stop_request"] == NOW.isoformat(timespec="seconds")
    assert seat(workspace)["stopped_at"] == later.isoformat(timespec="seconds")
    assert seat(workspace)["lease_until"] == ""


def test_after_a_dead_parent_stop_the_old_overseer_stays_out_and_a_new_one_starts(
    workspace: Path,
) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    orchestrator(root, ORCH, pid=999)
    overseer.check(root, NOW, alive, HOST)
    orchestrator(root, "44444444-orchestrator", pid=100)

    assert decide(workspace, event(FIRST)) is not None
    assert decide(workspace, event(SECOND), pid=300) is None
    assert seat(workspace)["parent_session"] == "44444444-orchestrator"


def test_two_simultaneous_starts_admit_exactly_one(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = workspace / ".orchestrator"
    gate = threading.Barrier(2)
    meet = threading.Barrier(2, timeout=0.5)
    read = overseer.seat
    results: dict[str, str | None] = {}

    def both_read(folder: Path) -> dict[str, object]:
        found = read(folder)
        with contextlib.suppress(threading.BrokenBarrierError):
            meet.wait()
        return found

    monkeypatch.setattr(overseer, "seat", both_read)

    def start(session: str, pid: int) -> None:
        gate.wait()
        place = overseer.Place(alive, HOST)
        results[session] = overseer.admit(root, session, NOW, place, {"pid": pid, "pid_start": 1})

    threads = [threading.Thread(target=start, args=a) for a in ((FIRST, 200), (SECOND, 300))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    admitted = [s for s, refused in results.items() if refused is None]
    assert len(admitted) == 1
    assert read(root)["session"] == admitted[0]


def test_check_reports_none_then_one(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    assert "no Overseer is live" in overseer.check(root, NOW, alive, HOST)
    decide(workspace, event(FIRST, "SessionStart"))
    assert overseer.check(root, NOW, alive, HOST).startswith(
        "one Overseer is live: session 11111111"
    )


def stops(workspace: Path) -> list[dict[str, object]]:
    path = workspace / ".orchestrator" / overseer.STOPS
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_check_stops_an_overseer_whose_parent_is_dead(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    orchestrator(root, ORCH, pid=999)

    said = overseer.check(root, NOW, alive, HOST)

    assert "parent Orchestrator 0a1b2c3d is not live" in said
    assert seat(workspace)["lease_until"] == ""
    assert stops(workspace)[-1]["kind"] == "stop_the_line"
    assert stops(workspace)[-1]["session"] == FIRST
    assert stops(workspace)[-1]["parent_session"] == ORCH


def test_check_stops_an_overseer_that_left_a_stop_request_unread(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    overseer.stop(
        root, argparse.Namespace(wait=False, force=False), lambda: NOW, overseer.Place(alive, HOST)
    )
    later = NOW + overseer.WAIT
    overseer.renew(root, FIRST, later)

    said = overseer.check(root, later, alive, HOST)

    assert "stayed unread" in said
    assert seat(workspace)["lease_until"] == ""
    assert stops(workspace)[-1]["reason"] == "stop_request unread"


def ticking(start: datetime, step: timedelta) -> store.Clock:
    moments = iter(start + step * n for n in range(10_000))
    return lambda: next(moments)


def test_stop_writes_the_request_and_wait_returns_when_the_overseer_releases(
    workspace: Path,
) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))

    def pause(_seconds: float) -> None:
        overseer.release(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW)

    args = argparse.Namespace(wait=True, force=False)
    said = overseer.stop(
        root, args, ticking(NOW, timedelta(seconds=5)), overseer.Place(alive, HOST), pause
    )

    assert "stop_request written" in said
    assert said.endswith("released its seat")
    assert seat(workspace)["stop_request"] == NOW.isoformat(timespec="seconds")


def test_stop_wait_clears_the_lease_of_an_overseer_that_exited(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    gone = {"now": False}

    def probe(pid: int, began: int) -> bool:
        return not (gone["now"] and pid == 200) and alive(pid, began)

    def pause(_seconds: float) -> None:
        gone["now"] = True

    args = argparse.Namespace(wait=True, force=False)
    said = overseer.stop(
        root, args, ticking(NOW, timedelta(seconds=5)), overseer.Place(probe, HOST), pause
    )

    assert "handover missing" in said
    assert seat(workspace)["lease_until"] == ""
    assert stops(workspace)[-1]["handover"] == "missing"


def test_stop_wait_gives_up_after_ten_minutes_and_keeps_the_request(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    pauses: list[float] = []
    args = argparse.Namespace(wait=True, force=False)

    with pytest.raises(log.RefusedError, match="still live"):
        overseer.stop(
            root,
            args,
            ticking(NOW, timedelta(minutes=1)),
            overseer.Place(alive, HOST),
            pauses.append,
        )

    assert len(pauses) <= 11
    assert seat(workspace)["stop_request"]
    assert seat(workspace)["lease_until"]


def test_force_is_refused_while_the_parent_lives_and_clears_a_dead_parents_overseer(
    workspace: Path,
) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    args = argparse.Namespace(wait=False, force=True)

    with pytest.raises(log.RefusedError, match="parent is not live"):
        overseer.stop(root, args, lambda: NOW, overseer.Place(alive, HOST))

    orchestrator(root, ORCH, pid=999)
    said = overseer.stop(root, args, lambda: NOW, overseer.Place(alive, HOST))

    assert "lease cleared" in said
    assert seat(workspace)["lease_until"] == ""


def test_lessons_end_session_refuses_while_an_overseer_lease_is_live(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decide(workspace, event(FIRST, "SessionStart"))
    monkeypatch.setattr(retro, "require", lambda *_a: None)
    monkeypatch.setattr(store, "alive", alive)
    monkeypatch.setattr(store, "host", lambda: HOST)
    monkeypatch.setattr(log, "utc_now", lambda: NOW)

    with pytest.raises(log.RefusedError, match="end-session refuses: Overseer 11111111"):
        cli.run(["lessons", "end-session"], workspace, {"ORCH_MEMBER": "Orchestrator"})


def test_the_state_hook_never_names_a_session_overseer(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    payload = {"session_id": FIRST, "cwd": str(workspace), "session_title": "Overseer"}

    reporter.write_state({**payload, "hook_event_name": "SessionStart"}, {}, lambda: NOW)

    assert store.read(store.session_path(root, FIRST)).get("name") is None


def test_the_host_is_the_machine_id(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "machine-id"
    path.write_text("abc123\n", encoding="utf-8")
    monkeypatch.setattr(store, "MACHINE_ID", path)

    assert store.host() == "abc123"
