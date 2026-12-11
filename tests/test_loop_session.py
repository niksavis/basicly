from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import TYPE_CHECKING

from basicly import cli, decisions, loop_session, loop_state, policy, run_record, working_set
from tests import fake_tracker

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest


class _Proc:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.stdout = stdout
        self.stderr = ""
        self.returncode = returncode


def _issue(
    issue_id: str,
    status: str = "open",
    external_ref: str | None = None,
    children: tuple[tuple[str, str], ...] = (),
) -> dict:
    return {
        "id": issue_id,
        "status": status,
        "external_ref": external_ref,
        "dependents": [
            {"id": cid, "status": cstatus, "dependency_type": "parent-child"}
            for cid, cstatus in children
        ],
    }


def _install_br(monkeypatch: pytest.MonkeyPatch, fake: Callable[..., object]) -> None:

    fake_tracker.install(monkeypatch, fake)
    fake_tracker.install_graph(monkeypatch, fake)


class _FakeBrShow:
    def __init__(self, issues: dict[str, dict]) -> None:
        self.issues = issues

    def __call__(self, _repo_root: Path, args: list[str], *, _check: bool = True) -> _Proc:
        if args[:1] == ["show"]:
            return _Proc(json.dumps([self.issues[args[1]]]))
        raise AssertionError(f"unexpected br call: {args}")


def _fake_sessions(monkeypatch: pytest.MonkeyPatch, names: set[str]) -> None:
    class _S:
        def __init__(self, name: str) -> None:
            self.name = name

    monkeypatch.setattr(
        loop_session.worktree, "list_sessions", lambda *_a, **_k: [_S(n) for n in names]
    )


def _lane(
    issue_id: str, live: bool = True, status: str = "in_progress"
) -> loop_session.AdoptedLane:
    return loop_session.AdoptedLane(
        issue_id=issue_id,
        status=status,
        binding=loop_state.WorktreeBinding(issue_id, f"harness/{issue_id}"),
        live=live,
    )


def _session(*lanes: loop_session.AdoptedLane) -> loop_session.SessionState:
    return loop_session.SessionState(
        root_issue="epic",
        root_status="open",
        children=tuple((lane.issue_id, lane.status) for lane in lanes),
        adopted=lanes,
    )


def _patch_readiness(
    monkeypatch: pytest.MonkeyPatch,
    *,
    blocked: frozenset[str] | set[str] = frozenset(),
    ranked: tuple[tuple[int, str], ...] = (),
) -> None:
    monkeypatch.setattr(loop_session.loop_state, "blocked_ids", lambda _r: tuple(blocked))
    nodes = tuple(
        loop_state.RankedNode(rank=rank, score=rank * 10, issue_id=iid, title="")
        for rank, iid in ranked
    )
    monkeypatch.setattr(loop_session.loop_state, "ready_ranked", lambda _r: nodes)
    monkeypatch.setattr(loop_session.decisions, "has_pending", lambda _r, _i: False)
    monkeypatch.setattr(loop_session, "_phase_of", lambda _r, _i: "build")
    monkeypatch.setattr(loop_session, "_has_subtasks", lambda _r, _i: False)


class _FakeBr:
    def __init__(self, issues: dict[str, dict], comments: dict[str, list[str]] | None = None):
        self.issues = issues
        self.comments: dict[str, list[str]] = comments or {}
        self.created: list[list[str]] = []
        self.deps: list[tuple[str, ...]] = []
        self._next_id = 0

    def __call__(self, _repo_root: Path, args: list[str], *, _check: bool = True) -> _Proc:
        if args[:1] == ["show"]:
            return _Proc(json.dumps([self.issues[args[1]]]))
        if args[:2] == ["comments", "list"]:
            texts = self.comments.get(args[2], [])
            return _Proc(json.dumps([{"text": text} for text in texts]))
        if args[:2] == ["comments", "add"]:
            self.comments.setdefault(args[2], []).append(args[3])
            return _Proc("{}")
        if args[:1] == ["create"]:
            self._next_id += 1
            self.created.append(args)
            return _Proc(json.dumps({"id": f"new-{self._next_id}"}))
        if args[:2] == ["dep", "add"]:
            self.deps.append(tuple(args[2:]))
            return _Proc("{}")
        raise AssertionError(f"unexpected br call: {args}")


def _attach_br(monkeypatch: pytest.MonkeyPatch, fake: _FakeBr) -> None:

    monkeypatch.setattr(policy, "_write", fake)
    fake_tracker.install(monkeypatch, fake)


def _grant_comment(level: str, budget: int | None = None) -> str:
    text = f"{policy.MARKER} grant level={level}"
    return text if budget is None else f"{text} budget={budget}"


def test_derive_session_readopts_bound_open_children(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    issues = {
        "epic": _issue("epic", children=(("epic.1", "in_progress"), ("epic.2", "open"))),
        "epic.1": _issue("epic.1", "in_progress", external_ref="worktree:epic-1:harness/epic-1"),
        "epic.2": _issue("epic.2", "open"),
    }
    _install_br(monkeypatch, _FakeBrShow(issues))
    _fake_sessions(monkeypatch, {"epic-1"})

    state = loop_session.derive_session(tmp_path, "epic")

    assert state.root_status == "open"
    assert state.open_children == ("epic.1", "epic.2")
    assert len(state.adopted) == 1
    lane = state.adopted[0]
    assert lane.issue_id == "epic.1"
    assert lane.binding == loop_state.WorktreeBinding("epic-1", "harness/epic-1")
    assert lane.live is True
    assert state.done is False


def test_derive_session_flags_missing_worktree_and_skips_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    issues = {
        "epic": _issue("epic", children=(("epic.1", "in_progress"), ("epic.2", "closed"))),
        "epic.1": _issue("epic.1", "in_progress", external_ref="worktree:epic-1:harness/epic-1"),
    }
    _install_br(monkeypatch, _FakeBrShow(issues))
    _fake_sessions(monkeypatch, set())

    state = loop_session.derive_session(tmp_path, "epic")

    assert [lane.issue_id for lane in state.adopted] == ["epic.1"]
    assert state.adopted[0].live is False
    assert state.open_children == ("epic.1",)


def test_derive_session_adopts_leaf_root_binding(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    issues = {
        "task": _issue("task", "in_progress", external_ref="worktree:task:harness/task"),
    }
    _install_br(monkeypatch, _FakeBrShow(issues))
    _fake_sessions(monkeypatch, {"task"})

    state = loop_session.derive_session(tmp_path, "task")

    assert [lane.issue_id for lane in state.adopted] == ["task"]
    assert state.children == ()
    assert state.done is False


def test_derive_session_done_when_all_children_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    issues = {
        "epic": _issue("epic", children=(("epic.1", "closed"), ("epic.2", "closed"))),
        "closed-root": _issue("closed-root", "closed"),
    }
    _install_br(monkeypatch, _FakeBrShow(issues))
    _fake_sessions(monkeypatch, set())

    assert loop_session.derive_session(tmp_path, "epic").done is True
    assert loop_session.derive_session(tmp_path, "closed-root").done is True


def test_ready_lanes_filters_blocked_and_dead_and_orders_by_rank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lanes = (_lane("epic.1"), _lane("epic.2"), _lane("epic.3", live=False), _lane("epic.4"))
    _patch_readiness(monkeypatch, blocked={"epic.2"}, ranked=((1, "epic.4"),))

    ready = loop_session.ready_lanes(Path(), _session(*lanes))

    assert [lane.issue_id for lane in ready] == ["epic.4", "epic.1"]


def test_ready_lanes_take_no_runner_for_a_deferred_lane(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    lanes = (_lane("epic.1"), _lane("epic.2", status="deferred"))
    _patch_readiness(monkeypatch, ranked=((1, "epic.1"), (2, "epic.2")))

    ready = loop_session.ready_lanes(Path(), _session(*lanes))

    assert [lane.issue_id for lane in ready] == ["epic.1"]


def test_ready_lanes_skip_lanes_waiting_on_a_decision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_readiness(monkeypatch)
    monkeypatch.setattr(loop_session.decisions, "has_pending", lambda _r, issue: issue == "epic.1")
    ready = loop_session.ready_lanes(Path(), _session(_lane("epic.1"), _lane("epic.2")))
    assert [lane.issue_id for lane in ready] == ["epic.2"]


def test_ready_lanes_skip_a_lane_with_subtask_beads(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_readiness(monkeypatch, ranked=((1, "epic.1"), (2, "epic.2")))
    monkeypatch.setattr(loop_session, "_has_subtasks", lambda _r, issue: issue == "epic.1")

    ready = loop_session.ready_lanes(Path(), _session(_lane("epic.1"), _lane("epic.2")))

    assert [lane.issue_id for lane in ready] == ["epic.2"]


def test_has_subtasks_counts_closed_subtasks_too(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    issues = {
        "epic.1": _issue("epic.1", children=(("epic.1.1", "closed"),)),
        "epic.2": _issue("epic.2"),
    }
    _install_br(monkeypatch, _FakeBrShow(issues))
    assert loop_session._has_subtasks(tmp_path, "epic.1") is True
    assert loop_session._has_subtasks(tmp_path, "epic.2") is False


def test_observe_reports_the_lanes_decisions_and_spend(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeBr(
        {
            "epic": _issue("epic", children=(("epic.1", "in_progress"), ("epic.2", "closed"))),
            "epic.1": _issue(
                "epic.1", "in_progress", external_ref="worktree:epic-1:harness/epic-1"
            ),
            "epic.2": _issue("epic.2", "closed"),
        },
        comments={"epic": [_grant_comment("L2", 5000)]},
    )
    _attach_br(monkeypatch, fake)
    _fake_sessions(monkeypatch, {"epic-1"})
    run_record.record(
        tmp_path,
        "epic.1",
        run_record.build_record(
            agent="claude",
            handoff=False,
            returncode=0,
            duration_s=12.5,
            command=("claude", "-p", "<prompt>"),
            tokens=1200,
        ),
    )
    queued = decisions.enqueue(tmp_path, "epic.1", "validate", "ship without the migration?")
    monkeypatch.setattr(policy, "_now", lambda: 1_800.0)
    policy.record_wait(
        tmp_path,
        "epic.1",
        wait_id="epic.1#wait-ship",
        kind="checkpoint",
        subject="ship",
        requested_at="1970-01-01T00:00:00Z",
        by="human",
        delegated=False,
    )

    view = loop_session.observe(tmp_path, "epic")

    assert view.root_issue == "epic"
    assert (view.children_total, view.children_open) == (2, 1)
    assert view.done is False
    assert view.lanes == (
        loop_session.LaneView(
            issue_id="epic.1",
            status="in_progress",
            worktree="epic-1",
            branch="harness/epic-1",
            live=True,
            last_agent="claude",
            last_outcome=run_record.EXECUTED,
            last_run_at=view.lanes[0].last_run_at,
            last_tokens=1200,
        ),
    )
    assert [item.decision_id for item in view.pending_decisions] == [queued.decision_id]
    assert (view.token_budget, view.spent_tokens) == (5000, 1200)
    assert (view.human_wait_s, view.delegated_wait_s, view.dispatch_s) == (1_800, 0, 12.5)


def test_observe_a_root_without_lanes_is_a_valid_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeBr({"task": _issue("task")})
    _attach_br(monkeypatch, fake)
    _fake_sessions(monkeypatch, set())

    view = loop_session.observe(tmp_path, "task")

    assert view.lanes == ()
    assert view.pending_decisions == ()
    assert (view.token_budget, view.spent_tokens) == (None, 0)


def _bound_epic(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = _FakeBr(
        {
            "epic": _issue("epic", children=(("epic.1", "in_progress"), ("epic.2", "closed"))),
            "epic.1": _issue(
                "epic.1", "in_progress", external_ref="worktree:epic-1:harness/epic-1"
            ),
            "epic.2": _issue("epic.2", "closed"),
        },
    )
    _attach_br(monkeypatch, fake)
    _fake_sessions(monkeypatch, {"epic-1"})
    monkeypatch.setattr(cli, "_repo_root", lambda: tmp_path)


def test_loop_session_answers_from_the_moved_session_code(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _bound_epic(monkeypatch, tmp_path)

    code = cli._cmd_loop_session(argparse.Namespace(issue="epic", label=None, json=False))

    out = capsys.readouterr().out
    assert code == 0
    assert "children:   2 total, 1 open" in out
    assert "lane:       epic.1 (in_progress) -> epic-1 on harness/epic-1 [live]" in out


def test_loop_preflight_answers_from_the_moved_session_code(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _bound_epic(monkeypatch, tmp_path)
    _patch_readiness(monkeypatch, ranked=((1, "epic.1"),))
    monkeypatch.setattr(
        cli.working_set,
        "admit_working_set",
        lambda _r, issue_id, _s: working_set.WorkingSetAdmission(
            issue_id, None, None, refused=False
        ),
    )
    monkeypatch.setattr(cli.decompose, "unsized_lane_tokens", lambda *_a: (1_000, "measured"))
    monkeypatch.setattr(
        loop_session.decompose, "unsized_lane_tokens", lambda *_a: (1_000, "measured")
    )
    args = argparse.Namespace(issue="epic", label=None)

    state = cli._preflight_session(tmp_path, args)
    assert state is not None
    status = loop_session.session_spend_status(tmp_path, state)
    blockers = cli._print_preflight_spend(tmp_path, state, status)

    out = capsys.readouterr().out
    assert blockers == []
    assert "lanes:     1 dispatchable now, 1 open child(ren)" in out
    assert "spend:     1000 tokens forecast" in out
    assert "assumed at the unsizeable-lane bound (measured): epic.1" in out
