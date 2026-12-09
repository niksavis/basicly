from __future__ import annotations

import argparse
from datetime import timedelta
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
    log,
    make_workspace,
    orchestrator,
    overseer,
    retro,
    seat,
    stops,
    store,
    ticking,
)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    return make_workspace(tmp_path)


def test_check_reports_none_then_one(workspace: Path) -> None:
    root = workspace / ".orchestrator"
    assert "no Overseer is live" in overseer.check(root, NOW, alive, HOST)
    decide(workspace, event(FIRST, "SessionStart"))
    assert overseer.check(root, NOW, alive, HOST).startswith(
        "one Overseer is live: session 11111111"
    )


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


def test_stop_writes_the_request_and_wait_returns_when_the_overseer_releases(
    workspace: Path,
) -> None:
    root = workspace / ".orchestrator"
    decide(workspace, event(FIRST, "SessionStart"))

    def pause(_seconds: float) -> None:
        overseer.release(root, {"CLAUDE_CODE_SESSION_ID": FIRST}, NOW, "dev-j6oqo#ev-3601eb651d")

    args = argparse.Namespace(wait=True, force=False)
    said = overseer.stop(
        root, args, ticking(NOW, timedelta(seconds=5)), overseer.Place(alive, HOST), pause
    )

    assert "stop_request written" in said
    assert said.endswith("released its seat; handover dev-j6oqo#ev-3601eb651d")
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
