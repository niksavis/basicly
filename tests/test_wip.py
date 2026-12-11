from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from basicly import loop_session, loop_state, policy, runner, wip
from basicly.config import PolicyConfig

if TYPE_CHECKING:
    import pytest

_MANUAL_SPEC = runner.RunnerSpec("manual", runner.HANDOFF)

_UNGRANTED = policy.SpendStatus(grant=None, spent_tokens=0, halted=False)


def _lane(issue_id: str) -> loop_session.AdoptedLane:
    return loop_session.AdoptedLane(
        issue_id=issue_id,
        status="in_progress",
        binding=loop_state.WorktreeBinding(issue_id, f"harness/{issue_id}"),
        live=True,
    )


def _session(*lanes: loop_session.AdoptedLane) -> loop_session.SessionState:
    return loop_session.SessionState(
        root_issue="epic",
        root_status="open",
        children=tuple((lane.issue_id, lane.status) for lane in lanes),
        adopted=lanes,
    )


def _limit(monkeypatch: pytest.MonkeyPatch, limit: int) -> None:
    monkeypatch.setattr(
        wip,
        "load_policy_config",
        lambda _r: PolicyConfig(required_gates=("verify",), max_rework=2, max_downstream_wip=limit),
    )


def _phases(monkeypatch: pytest.MonkeyPatch, phases: dict[str, str]) -> None:
    monkeypatch.setattr(
        wip.loop_state,
        "read_node_state",
        lambda _r, issue_id, *_a: loop_state.NodeState(
            issue_id=issue_id,
            status="in_progress",
            issue_type="task",
            phase=phases.get(issue_id, "build"),
            worktree=None,
            gates=policy.GateStatus(True, ("verify",), (), (), ()),
            checkpoints=(),
            rework={},
            has_children=False,
        ),
    )


def test_downstream_units_counts_every_parked_phase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    _phases(
        monkeypatch,
        {"a": "build", "b": "verify", "c": "ship", "d": "done", "e": "decompose", "f": "validate"},
    )

    assert wip.downstream_units(Path(), ("a", "b", "c", "d", "e", "f")) == ("b", "c", "f")


def test_admit_does_not_charge_the_pass_for_its_own_lanes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    _limit(monkeypatch, 3)
    _phases(monkeypatch, {"epic.9": "verify"})
    ready = (_lane("epic.1"), _lane("epic.2"), _lane("epic.3"))

    bound = wip.admit(Path(), ready, (*ready, _lane("epic.9")))

    assert [lane.issue_id for lane in bound.admitted] == ["epic.1", "epic.2", "epic.3"]
    assert bound.refused == ()
    assert bound.downstream == ("epic.9",)
    assert not bound.stalled


def test_admit_takes_a_full_cohort_while_the_review_queue_has_room(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    _limit(monkeypatch, 5)
    _phases(monkeypatch, {})
    ready = tuple(_lane(f"epic.{index}") for index in range(1, 11))

    bound = wip.admit(Path(), ready, ready)

    assert len(bound.admitted) == 10
    assert bound.refused == ()
    assert bound.downstream == ()
    assert "0/5 unlanded downstream of build" in bound.coverage
    assert "10 lane(s) admitted" in bound.coverage


def test_admit_holds_the_whole_cohort_once_the_limit_stands_downstream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    _limit(monkeypatch, 5)
    parked = tuple(_lane(f"epic.{index}") for index in range(1, 6))
    _phases(monkeypatch, dict.fromkeys((lane.issue_id for lane in parked), "verify"))
    ready = (_lane("epic.6"), _lane("epic.7"))

    bound = wip.admit(Path(), ready, (*ready, *parked))

    assert bound.admitted == ()
    assert [lane.issue_id for lane in bound.refused] == ["epic.6", "epic.7"]
    assert len(bound.downstream) == 5
    assert bound.stalled
    assert "5 unit(s) past build" in bound.reason


def test_admit_names_the_limit_in_the_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    _limit(monkeypatch, 1)
    _phases(monkeypatch, {"epic.9": "ship"})
    ready = (_lane("epic.1"),)

    bound = wip.admit(Path(), ready, (*ready, _lane("epic.9")))

    assert bound.stalled
    assert "max_downstream_wip" in bound.reason and "limit of 1" in bound.reason
    assert "1 unit(s) past build" in bound.reason
    assert "epic.1" in bound.detail
    assert "1/1 unlanded downstream of build" in bound.coverage
    assert "waiting: epic.9" in bound.coverage


def test_admit_excludes_the_session_root_from_the_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _limit(monkeypatch, 1)
    _phases(monkeypatch, {"epic": "verify"})
    ready = (_lane("epic.1"),)

    bound = wip.admit(Path(), ready, (*ready, _lane("epic")), exclude="epic")

    assert bound.downstream == ()
    assert [lane.issue_id for lane in bound.admitted] == ["epic.1"]


def test_coverage_reports_the_bound_even_when_it_admits_everything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _limit(monkeypatch, 5)
    _phases(monkeypatch, {})
    ready = (_lane("epic.1"),)

    coverage = wip.admit(Path(), ready, ready).coverage

    assert "0/5 unlanded downstream of build" in coverage
    assert "1 lane(s) admitted" in coverage
    assert "REFUSED" not in coverage
