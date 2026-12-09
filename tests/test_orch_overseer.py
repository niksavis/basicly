from __future__ import annotations

import contextlib
import json
import threading
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path

import pytest

from tests.orch_overseer_fake import (
    FIRST,
    HOST,
    NOW,
    ORCH,
    SECOND,
    alive,
    cli,
    decide,
    event,
    hook,
    log,
    make_workspace,
    orchestrator,
    overseer,
    reporter,
    seat,
    store,
)

HANDOVER = "dev-j6oqo#ev-3601eb651d"
DONE = r"needs --handover RECORD#ev-ID.*send your done message"


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    return make_workspace(tmp_path)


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


@pytest.mark.parametrize(
    ("cadence", "zone", "cron"),
    [
        ("2h", UTC, "'0 22 2 12 *'"),
        ("45m", timezone(timedelta(hours=1)), "'45 21 2 12 *'"),
        ("4h", timezone(timedelta(hours=-5)), "'0 19 2 12 *'"),
    ],
    ids=["hours-utc", "minutes-ahead-of-utc", "behind-utc"],
)
def test_sleep_prints_a_one_shot_wake_at_the_tick_inside_the_lease(
    workspace: Path, cadence: str, zone: tzinfo, cron: str
) -> None:
    root = workspace / ".orchestrator"
    rules = workspace / overseer.RULES
    rules.parent.mkdir(parents=True)
    rules.write_text(f"---\ncadence: {cadence}\n---\nbody\n", encoding="utf-8")
    decide(workspace, event(FIRST, "SessionStart"))

    said = overseer.sleep(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW, zone)

    wake = NOW + overseer.cadence(root)
    lease = datetime.fromisoformat(str(seat(workspace)["lease_until"]))
    assert f"Wake at {wake.isoformat(timespec='seconds')}" in said
    assert f"CronCreate with cron {cron}" in said
    assert f"recurring false, prompt {overseer.TICK!r}" in said
    assert lease - wake == overseer.COLD_MARGIN
    refused = decide(workspace, event(SECOND, "SessionStart"), now=wake, pid=300)
    assert refused is not None
    assert "holds the seat" in refused
    assert seat(workspace)["session"] == FIRST
    after = lease + timedelta(minutes=1)
    assert decide(workspace, event(SECOND, "SessionStart"), now=after, pid=300) is None
    assert seat(workspace)["session"] == SECOND


def test_a_released_overseer_is_refused_at_its_next_tool_call(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    overseer.release(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW, HANDOVER)

    refused = decide(workspace, event(FIRST), now=NOW + timedelta(minutes=1))

    assert refused is not None
    assert "stopped or released" in refused
    assert seat(workspace)["lease_until"] == ""
    assert seat(workspace)["released_at"] == NOW.isoformat(timespec="seconds")
    assert seat(workspace)["handover"] == HANDOVER


@pytest.mark.parametrize("given", ["", "dev-j6oqo", "ev-3601eb651d", "dev-j6oqo#ev-xyz", "x; rm"])
def test_release_without_a_handover_event_id_is_refused_and_keeps_the_seat(
    workspace: Path, given: str
) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))

    with pytest.raises(log.RefusedError, match=DONE):
        overseer.release(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW, given)

    assert seat(workspace)["lease_until"] != ""
    assert "released_at" not in seat(workspace)


def test_a_bare_release_on_the_command_line_names_the_done_message_and_keeps_the_seat(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decide(workspace, event(FIRST, "SessionStart"))
    monkeypatch.setattr(log, "utc_now", lambda: NOW)
    monkeypatch.setattr(store, "utc_now", lambda: NOW)
    environ = {"CLAUDE_CODE_SESSION_ID": FIRST}

    with pytest.raises(log.RefusedError, match=DONE):
        cli.run(["overseer", "release"], workspace, environ)

    assert seat(workspace)["lease_until"] != ""
    assert "released_at" not in seat(workspace)
    assert cli.run(["overseer", "release", "--handover", HANDOVER], workspace, environ) == 0
    assert seat(workspace)["handover"] == HANDOVER


def test_a_new_session_takes_the_seat_after_a_release(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))
    overseer.release(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW, HANDOVER)

    assert overseer.check(root, NOW, alive, HOST).startswith("no Overseer is live")
    assert decide(workspace, event(SECOND), pid=300) is None
    assert seat(workspace)["session"] == SECOND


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


def test_a_seat_check_that_fails_refuses_the_tool_call(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object) -> None:
        raise OSError("disk")

    monkeypatch.setattr(overseer, "admit", broken)
    payload = {"cwd": str(workspace), **event(FIRST)}

    code, text = hook.run(json.dumps(payload), {})

    assert code == hook.BLOCK
    assert "seat check failed (OSError)" in text
