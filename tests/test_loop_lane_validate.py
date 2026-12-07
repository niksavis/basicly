from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from basicly import loop, policy, rubrics, verify, worktree
from basicly.config import PolicyConfig
from basicly.loop_state import NodeState, WorktreeBinding
from basicly.policy import GateStatus
from basicly.worktree import Session

CONFIG = PolicyConfig(required_gates=("verify",), max_rework=2)


def _gate(can_advance: bool) -> GateStatus:
    return GateStatus(can_advance, (), (), () if can_advance else ("verify",), ())


def _state(
    phase: str,
    *,
    issue_type: str = "task",
    worktree: WorktreeBinding | None = None,
    has_children: bool = False,
) -> NodeState:
    return NodeState(
        issue_id="i",
        status="in_progress",
        issue_type=issue_type,
        phase=phase,
        worktree=worktree,
        gates=_gate(can_advance=phase == "verify"),
        checkpoints=(),
        rework={},
        has_children=has_children,
    )


@pytest.fixture
def at(monkeypatch: pytest.MonkeyPatch):

    def _pin(state: NodeState) -> None:
        monkeypatch.setattr(loop.loop_state, "read_node_state", lambda *_a, **_k: state)
        monkeypatch.setattr(loop, "_hold_for_this_session", lambda _ctx: None)
        monkeypatch.setattr(loop.process_confirmation, "confirm", lambda *_a: None)
        monkeypatch.setattr(
            policy, "spend_status", lambda *_a, **_k: policy.SpendStatus(None, 0, False)
        )

    return _pin


@pytest.fixture(autouse=True)
def tracker_commits(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str | None]]:
    calls: list[tuple[str, str | None]] = []

    def _record(_repo_root, bead, **kwargs):
        calls.append((bead, kwargs.get("action")))
        return True

    monkeypatch.setattr(loop.merge, "commit_tracker_state", _record)
    return calls


def _session(name: str = "i") -> Session:
    return Session(
        name=name,
        branch=f"harness/{name}",
        base="main",
        base_head="abc",
        worktree_path=f"/tmp/{name}",
        created_at="2026-07-14T00:00:00Z",
    )


def _lane(has_children: bool = True) -> NodeState:
    return _state("build", worktree=WorktreeBinding("i", "harness/i"), has_children=has_children)


def _pin_lane(
    monkeypatch: pytest.MonkeyPatch,
    *,
    subtasks: list[tuple[str, str]],
    committed: tuple[str, ...] = (),
    blocked: tuple[str, ...] = (),
    pending: tuple[str, ...] = (),
) -> dict:
    calls: dict[str, list] = {"closed": [], "gates": [], "verify": []}
    monkeypatch.setattr(worktree, "load_session", lambda *_a, **_k: _session("i"))
    monkeypatch.setattr(loop, "_child_states", lambda _ctx: list(subtasks))
    monkeypatch.setattr(loop.loop_state, "blocked_ids", lambda *_a: tuple(blocked))
    monkeypatch.setattr(loop.decisions, "has_pending", lambda _r, issue: issue in pending)
    monkeypatch.setattr(loop, "_subtask_committed", lambda sid, _s: sid in committed)

    def _br(_root, args, **_k):
        if args and args[0] == "close":
            calls["closed"].append(args[1])
        return SimpleNamespace(stdout="{}")

    monkeypatch.setattr(loop, "_write", _br)

    def _run_verify(_root, mode, *_a, **_k):
        calls["verify"].append(mode)
        return verify.VerifyReport(mode, ())

    monkeypatch.setattr(verify, "run_verify", _run_verify)

    def _report(_root, issue_id, report, **_k):
        calls["gates"].append((issue_id, report.mode))
        return True, "ok"

    monkeypatch.setattr(verify, "report_gate", _report)
    return calls


def _judged_no_lane(monkeypatch: pytest.MonkeyPatch, answer: str = rubrics.NO) -> None:
    rubric = rubrics.Rubric(
        id="r",
        description="d",
        applies_to=("task",),
        checks=(rubrics.RubricCheck("acceptance", "met?", rubrics.JUDGED),),
    )
    monkeypatch.setattr(loop.rubrics, "load_rubrics", lambda *_a, **_k: [rubric])
    monkeypatch.setattr(
        loop.rubrics,
        "evaluate",
        lambda *_a, **_k: [
            rubrics.CheckVerdict(
                "acceptance",
                rubrics.JUDGED,
                answer,
                "criterion 2 unevidenced",
                rubrics.BLOCKER if answer == rubrics.NO else "",
            )
        ],
    )
    monkeypatch.setattr(loop.rubrics, "report_gate", lambda *_a, **_k: (True, "ok"))


def test_judged_no_does_not_spend_a_rework_attempt(
    at, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at(_lane())
    _pin_lane(monkeypatch, subtasks=[("i.1", "closed")])
    _judged_no_lane(monkeypatch)
    monkeypatch.setattr(loop.decisions, "enqueue", lambda *_a, **_k: None)
    attempts: list[str] = []
    monkeypatch.setattr(policy, "record_rework", lambda _r, _i, gate: attempts.append(gate) or 1)
    loop.advance(tmp_path, "i", config=CONFIG)
    assert attempts == []


def test_references_bead_requires_a_whole_id_not_a_prefix() -> None:
    assert loop.references_bead("fix(loop): do it (basicly-i.1)", "basicly-i.1")
    assert loop.references_bead("basicly-i.1 leads the subject", "basicly-i.1")
    assert not loop.references_bead("fix(loop): do it (basicly-i.10)", "basicly-i.1")
    assert not loop.references_bead("nothing to see here", "basicly-i.1")


def test_lane_blocks_when_its_worktree_session_is_gone(
    at, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    at(_lane())
    _pin_lane(monkeypatch, subtasks=[("i.1", "open")])
    monkeypatch.setattr(worktree, "load_session", lambda *_a, **_k: None)
    result = loop.advance(tmp_path, "i", config=CONFIG)
    assert result.blocked and "no session record" in result.detail
