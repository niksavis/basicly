# module-size-waiver: cost(basicly-gtb19bg.30.4): 4618 of 4000 tokens. Three end-to-end cases

from __future__ import annotations

import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from basicly import board_facts, board_schema, board_snapshot, loop_state, projection, supervise
from tests import status_records

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

TICK_S = 0.05
CLOCK_STEP_TOLERANCE_S = 5.0

EMIT_CAP_S = supervise.HEARTBEAT_INTERVAL_S / 2

_SESSION = "epic:board"
_ROOT = "epic"


def _wait_for(predicate: Any, *, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _adopted(issue_id: str) -> supervise.AdoptedLane:
    return supervise.AdoptedLane(
        issue_id=issue_id,
        status="in_progress",
        binding=loop_state.WorktreeBinding(issue_id, f"harness/{issue_id}"),
        live=True,
    )


def _ticked_card(work_repo: Path, monkeypatch: pytest.MonkeyPatch, lane: str) -> dict[str, Any]:
    status_records.import_records(work_repo, [(lane, "in_progress")])
    monkeypatch.setattr(
        board_facts.supervise,
        "derive_session",
        lambda *_a, **_k: supervise.SessionState(_ROOT, "open", (), (_adopted(lane),)),
    )
    supervise.acquire(work_repo, _SESSION, _ROOT)
    ticked = json.loads(board_facts.emit_tick(work_repo, TICK_S).read_text(encoding="utf-8"))
    return ticked["lanes"][0]


@pytest.fixture
def beating(work_repo: Path) -> Iterator[tuple[Path, list[str]]]:
    lock = supervise.acquire(work_repo, _SESSION, _ROOT)
    said: list[str] = []
    thread = supervise.HeartbeatThread(
        lock,
        _SESSION,
        interval=TICK_S,
        board=lambda cadence: board_facts.emit_tick(work_repo, cadence),
        report=said.append,
    )
    thread.start()
    try:
        yield work_repo, said
    finally:
        thread.stop()
        thread.join(timeout=10)
        supervise.release(lock, _SESSION)


def _document(repo_root: Path) -> dict[str, Any]:
    path = repo_root / board_snapshot.SNAPSHOT_FILE
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_tick_emits_a_snapshot_whose_freshness_is_younger_than_the_tick(
    beating: tuple[Path, list[str]],
) -> None:
    repo_root, _said = beating
    path = repo_root / board_snapshot.SNAPSHOT_FILE
    assert _wait_for(path.exists), "no snapshot after 10 s of ticks"
    document = _document(repo_root)
    assert document["freshness"] == {
        "source": "supervisor-tick",
        "cadence_s": TICK_S,
        "stale_after_s": supervise.STALE_AFTER_S,
    }
    stamped = datetime.fromisoformat(document["generated_at"])
    age_s = (datetime.now(UTC) - stamped).total_seconds()
    assert -CLOCK_STEP_TOLERANCE_S <= age_s < document["freshness"]["stale_after_s"]


def test_every_tick_rewrites_the_document_rather_than_leaving_the_first(
    beating: tuple[Path, list[str]],
) -> None:

    repo_root, _said = beating
    path = repo_root / board_snapshot.SNAPSHOT_FILE
    assert _wait_for(path.exists)
    first = path.stat().st_mtime_ns
    assert _wait_for(lambda: path.stat().st_mtime_ns != first), (
        "the snapshot never advanced past its first tick"
    )


def test_the_emitted_document_validates_and_declares_no_undeclared_key(
    beating: tuple[Path, list[str]],
) -> None:
    repo_root, _said = beating
    assert _wait_for((repo_root / board_snapshot.SNAPSHOT_FILE).exists)
    ruling = board_schema.verdict(repo_root, _document(repo_root))
    assert ruling.exit_code == 0, ruling.summary
    assert ruling.unknown == (), ruling.summary


def test_the_session_section_carries_the_lock_this_beat_holds(
    beating: tuple[Path, list[str]],
) -> None:
    repo_root, _said = beating
    assert _wait_for((repo_root / board_snapshot.SNAPSHOT_FILE).exists)
    session = _document(repo_root)["session"]
    assert session["root"] == _ROOT
    assert session["supervised"] is True
    assert session["holder"]["id"] == _SESSION
    assert session["holder"]["stale"] is False


def test_a_beat_without_a_board_only_beats(work_repo: Path) -> None:
    lock = supervise.acquire(work_repo, _SESSION, _ROOT)
    stat = lock.stat()
    os.utime(
        lock, (stat.st_atime - supervise.STALE_AFTER_S, stat.st_mtime - supervise.STALE_AFTER_S)
    )
    stale_mtime = lock.stat().st_mtime_ns
    thread = supervise.HeartbeatThread(lock, _SESSION, interval=TICK_S)
    thread.start()
    try:
        assert _wait_for(lambda: lock.stat().st_mtime_ns != stale_mtime)
        assert not (work_repo / board_snapshot.SNAPSHOT_FILE).exists()
    finally:
        thread.stop()
        thread.join(timeout=10)
        supervise.release(lock, _SESSION)


def test_the_write_goes_through_the_shared_temp_then_rename(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    supervise.acquire(work_repo, _SESSION, _ROOT)
    routed: list[Path] = []
    original = projection.atomic_write_bytes
    monkeypatch.setattr(
        projection,
        "atomic_write_bytes",
        lambda path, content: (routed.append(path), original(path, content))[1],
    )
    written = board_facts.emit_tick(work_repo, TICK_S)
    assert routed == [written]
    assert written == work_repo / board_snapshot.SNAPSHOT_FILE
    assert list(written.parent.iterdir()) == [written], "a temp file survived the rename"


def test_a_failed_emission_costs_one_line_and_never_the_beat(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = supervise.acquire(work_repo, _SESSION, _ROOT)
    monkeypatch.setattr(
        board_facts.board_snapshot,
        "build_document",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("corpus unreadable")),
    )
    said: list[str] = []
    thread = supervise.HeartbeatThread(
        lock,
        _SESSION,
        interval=TICK_S,
        board=lambda cadence: board_facts.emit_tick(work_repo, cadence),
        report=said.append,
    )
    thread.start()
    try:
        assert _wait_for(lambda: bool(said))
        assert said[0] == "board:    snapshot not written - corpus unreadable"
        thread.check()
        assert time.time() - lock.stat().st_mtime < supervise.STALE_AFTER_S
    finally:
        thread.stop()
        thread.join(timeout=10)
        supervise.release(lock, _SESSION)
    assert not (work_repo / board_snapshot.SNAPSHOT_FILE).exists()


@pytest.mark.live_ledger
def test_one_emission_stays_inside_the_beat_it_rides(
    work_repo: Path, record_property: Callable[[str, object], None]
) -> None:
    supervise.acquire(work_repo, _SESSION, _ROOT)
    board_facts.emit_tick(work_repo, TICK_S)
    started, worked = time.perf_counter(), time.process_time()
    board_facts.emit_tick(work_repo, TICK_S)
    used, took = time.process_time() - worked, time.perf_counter() - started
    record_property("measured_emission_cpu_s", f"{used:.2f} of the {EMIT_CAP_S:.1f} s cap")
    assert used < EMIT_CAP_S
    assert took < supervise.HEARTBEAT_INTERVAL_S


def test_the_tick_carries_every_derivation_the_idle_board_carries(work_repo: Path) -> None:
    status_records.import_records(work_repo, [("basicly-0jiq", "in_progress")])
    idle: dict[str, Any] = board_facts.document(work_repo)
    supervise.acquire(work_repo, _SESSION, _ROOT)
    ticked = json.loads(board_facts.emit_tick(work_repo, TICK_S).read_text(encoding="utf-8"))

    assert set(idle) - {"lanes"} <= set(ticked)
    assert "lanes" not in ticked, "the fixture's root is not a record id, so no session derives"
    phased = [unit for unit in ticked["units"] if unit.get("phase")]
    assert len(phased) == len([unit for unit in idle["units"] if unit.get("phase")])
    assert phased, "the corpus must carry a phase for the comparison to discriminate"
    assert ticked["backlog"]["ready"] == idle["backlog"]["ready"]
    assert ticked["backlog"]["blocked"] == idle["backlog"]["blocked"]
    assert ticked["repo"] == idle["repo"]


def test_in_flight_carries_one_card_per_adopted_lane(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    card = _ticked_card(work_repo, monkeypatch, "basicly-0jiq")

    assert [lane["id"] for lane in _document(work_repo)["lanes"]] == ["basicly-0jiq"]
    assert card["status"] == "in_progress"
    assert card["branch"] == "harness/basicly-0jiq"
    assert card["live"] is False
    assert card["provisioned"] is True
    assert card["phase"] == loop_state.phase_map(work_repo)["basicly-0jiq"]


def test_the_session_section_is_omitted_once_the_lock_is_gone_and_lanes_reads_empty(
    work_repo: Path,
) -> None:

    document = json.loads(board_facts.emit_tick(work_repo, TICK_S).read_text(encoding="utf-8"))
    assert "session" not in document
    assert document["lanes"] == []


def test_a_running_lane_carries_the_agent_model_and_start_of_the_dispatch_that_spawned_it(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    with supervise.live_lane("basicly-0jiq", supervise.LaneStream(agent="claude", model="opus")):
        card = _ticked_card(work_repo, monkeypatch, "basicly-0jiq")

    assert card["live"] is True
    assert card["agent"] == "claude"
    assert card["model"] == "opus"
    assert board_schema.verdict(work_repo, _document(work_repo)).exit_code == 0
    assert datetime.fromisoformat(card["started_at"]).tzinfo is not None
    assert card["elapsed_s"] >= 0
    assert "cost_usd" not in card
    assert "context_used" not in card


def test_a_finished_lane_keeps_no_live_value_from_the_dispatch_that_ended(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    with supervise.live_lane("basicly-0jiq", supervise.LaneStream(agent="claude", model="opus")):
        pass
    card = _ticked_card(work_repo, monkeypatch, "basicly-0jiq")

    assert card["live"] is False
    assert "started_at" not in card
    assert "elapsed_s" not in card
    assert "agent" not in card
    assert "model" not in card


@pytest.fixture(autouse=True)
def _no_standings() -> Iterator[None]:
    supervise.clear_standings()
    yield
    supervise.clear_standings()


def test_a_standing_the_pass_published_reaches_the_card_and_still_validates(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    supervise.note_standing(
        supervise.LANE_WAITS_TO_LAND, "2 of 3 in the landing queue", "basicly-0jiq"
    )
    card = _ticked_card(work_repo, monkeypatch, "basicly-0jiq")

    assert card["state"] == "waits-to-land"
    assert card["state_detail"] == "2 of 3 in the landing queue"
    assert datetime.fromisoformat(card["state_since"]).tzinfo is not None
    ruling = board_schema.verdict(work_repo, _document(work_repo))
    assert ruling.exit_code == 0, ruling.summary
    assert ruling.unknown == (), ruling.summary


def test_the_landing_lane_is_published_before_the_call_that_takes_minutes(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:

    supervise.note_standing(
        supervise.LANE_LANDING, "the supervisor is landing this lane", "basicly-0jiq"
    )
    card = _ticked_card(work_repo, monkeypatch, "basicly-0jiq")

    assert card["state"] == "landing"
    assert "state_since" in card, "a landing with no stamp cannot be timed on the wall"


def test_a_state_the_schema_does_not_permit_is_dropped_rather_than_published(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    supervise.note_standing("mid-landing", "a word no consumer has shipped", "basicly-0jiq")
    card = _ticked_card(work_repo, monkeypatch, "basicly-0jiq")

    assert "state" not in card
    assert "state_detail" not in card
    assert board_schema.verdict(work_repo, _document(work_repo)).exit_code == 0
