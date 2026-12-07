from __future__ import annotations

from pathlib import Path

import pytest

from basicly import (
    artifact_record,
    decompose,
    handoff,
    loop,
    tracker,
    verify,
    worktree,
)
from basicly.config import PolicyConfig
from basicly.loop_state import NodeState
from basicly.policy import GateStatus
from tests.test_handoff import _FakeBr, decomposition, fake_br, spec, summary

__all__ = ["fake_br"]

CONFIG = PolicyConfig(required_gates=("verify",), max_rework=2)


class _DecomposeBr(_FakeBr):
    def __init__(self) -> None:
        super().__init__()
        self.counter = 0

    def create(self, _repo_root: Path, _args: list[str]) -> str:
        self.counter += 1
        return f"proj-feat.{self.counter}"

    def record(self, _repo_root: Path, issue_id: str) -> dict:
        return {"id": issue_id, "labels": []}

    def add_soft(self, repo_root: Path, issue_id: str, body: str) -> bool:
        self.add(repo_root, issue_id, body)
        return True


@pytest.fixture
def decompose_br(monkeypatch: pytest.MonkeyPatch) -> _DecomposeBr:
    fake = _DecomposeBr()
    monkeypatch.setattr(tracker, "add_comment", fake.add)
    monkeypatch.setattr(tracker, "read_comments", fake.read)
    monkeypatch.setattr(tracker, "try_add_comment", fake.add_soft)
    monkeypatch.setattr(tracker, "try_read_comments", fake.read)
    monkeypatch.setattr(tracker, "create_record", fake.create)
    monkeypatch.setattr(tracker, "read_record", fake.record)
    monkeypatch.setattr(tracker, "all_records", lambda _r: ())
    monkeypatch.setattr(
        tracker, "write", lambda *_a, **_k: pytest.fail("wrote through tracker.write")
    )
    monkeypatch.setattr(decompose.dependency_graph, "blocking_cycles", lambda *_a, **_k: ())
    return fake


@pytest.fixture(autouse=True)
def _open_the_synthetic_records(request: pytest.FixtureRequest) -> None:
    if "work_repo" not in request.fixturenames:
        return
    repo = request.getfixturevalue("work_repo")
    kit = tracker.kit(repo)
    kit.events.append(
        tracker.ledger_dir(repo),
        [
            kit.events.Draft(record, kit.events.KIND_STATUS, {"status": "open"})
            for record in ("proj-feat", "proj-i")
        ],
    )


@pytest.mark.usefixtures("decompose_br")
def test_a_decompose_run_writes_an_implementation_plan_that_validates(work_repo: Path) -> None:
    result = decompose.decompose(work_repo, "proj-feat", (spec("a"), spec("b")))
    assert handoff.entry_verdict(work_repo, "proj-feat", handoff.IMPLEMENTATION_PLAN).admitted
    recorded = artifact_record.read(work_repo, "proj-feat", handoff.IMPLEMENTATION_PLAN)
    assert isinstance(recorded, dict)
    assert [task["issue_id"] for task in recorded["tasks"]] == list(result.serial_order)


def _state(phase: str, **kw) -> NodeState:
    return NodeState(
        issue_id="proj-i",
        status="in_progress",
        issue_type=kw.pop("issue_type", "task"),
        phase=phase,
        worktree=kw.pop("worktree", None),
        gates=kw.pop("gates", GateStatus(phase == "verify", (), (), (), ())),
        checkpoints=(),
        rework={},
        has_children=kw.pop("has_children", False),
        title=kw.pop("title", "carry the plan into build"),
    )


@pytest.fixture
def landing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loop.merge, "commit_tracker_state", lambda *_a, **_k: True)
    monkeypatch.setattr(loop.policy, "checkpoint_approved", lambda *_a, **_k: True)
    monkeypatch.setattr(worktree, "load_session", lambda *_a, **_k: None)
    monkeypatch.setattr(verify, "run_verify", lambda *_a, **_k: verify.VerifyReport("full", ()))
    monkeypatch.setattr(verify, "report_gate", lambda *_a, **_k: (True, "ok"))
    monkeypatch.setattr(loop, "_hold_for_this_session", lambda _ctx: None)
    monkeypatch.setattr(loop.process_confirmation, "confirm", lambda *_a: None)


def _advance(repo_root: Path, state: NodeState, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(loop.loop_state, "read_node_state", lambda *_a, **_k: state)
    return loop.advance(repo_root, "proj-i", config=CONFIG)


@pytest.mark.usefixtures("landing")
def test_build_entry_refuses_a_corrupted_plan_naming_the_failing_field(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = handoff.plan_payload(decomposition())
    payload["tasks"][0]["scope"] = []
    artifact_record.write(work_repo, "proj-i", handoff.IMPLEMENTATION_PLAN, payload)
    monkeypatch.setattr(loop, "_build_children", lambda _ctx: pytest.fail("fanned out anyway"))
    result = _advance(work_repo, _state("decompose", has_children=True), monkeypatch)
    assert result.blocked and result.needs_input == "artifact"
    assert "scope" in result.detail


@pytest.mark.usefixtures("fake_br", "landing")
def test_build_entry_admits_a_sound_plan(work_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    handoff.record(
        work_repo, "proj-i", handoff.IMPLEMENTATION_PLAN, handoff.plan_payload(decomposition())
    )
    monkeypatch.setattr(loop, "_build_children", lambda ctx: loop._moved(ctx, "build", "built"))
    result = _advance(work_repo, _state("decompose", has_children=True), monkeypatch)
    assert result.action == "built"


@pytest.mark.usefixtures("landing")
def test_verify_entry_refuses_a_corrupted_change_summary(
    work_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = summary()
    del payload["commit"]
    artifact_record.write(work_repo, "proj-i", handoff.CHANGE_SUMMARY, payload)
    monkeypatch.setattr(verify, "run_verify", lambda *_a, **_k: pytest.fail("verify ran anyway"))
    monkeypatch.setattr(loop, "_child_states", lambda _ctx: [("proj-i.1", "closed")])
    monkeypatch.setattr(loop, "_ensure_child_worktrees", lambda *_a: None)
    monkeypatch.setattr(worktree, "list_sessions", lambda *_a, **_k: [])
    result = _advance(work_repo, _state("decompose", has_children=True), monkeypatch)
    assert result.blocked and result.needs_input == "artifact"
    assert "commit" in result.detail
