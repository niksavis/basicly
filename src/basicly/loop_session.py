from __future__ import annotations

import contextlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from . import (
    decisions,
    decompose,
    label_source,
    loop_state,
    policy,
    run_record,
    tracker,
    worktree,
)

if TYPE_CHECKING:
    from .config import SizingConfig
    from .working_set import WorkingSetAdmission


@dataclass(frozen=True)
class AdoptedLane:
    issue_id: str
    status: str
    binding: loop_state.WorktreeBinding
    live: bool


@dataclass(frozen=True)
class SessionState:
    root_issue: str
    root_status: str
    children: tuple[tuple[str, str], ...]
    adopted: tuple[AdoptedLane, ...]
    lane_label: str | None = None
    session_id: str | None = None

    @property
    def open_children(self) -> tuple[str, ...]:

        return tuple(cid for cid, status in self.children if loop_state.is_dispatchable(status))

    @property
    def done(self) -> bool:

        if self.root_status == "closed":
            return True
        return bool(self.children) and not self.open_children


class LaneSelectionError(RuntimeError):
    pass


def lane_selection(
    repo_root: Path, label: str, *, exclude: Iterable[str] = ()
) -> tuple[tuple[str, str], ...]:

    selected = label_source.labelled(repo_root, label)
    for issue_id in exclude:
        selected.pop(issue_id, None)
    if not selected:
        raise LaneSelectionError(
            f"no bead outside the pass root carries label {label!r}; "
            f"label the lanes first "
            f"(basicly tracker write -- update <id> --add-label {label})"
        )
    return tuple(sorted(selected.items()))


def derive_session(
    repo_root: Path,
    root_issue: str,
    *,
    lane_label: str | None = None,
    session_id: str | None = None,
) -> SessionState:

    record = tracker.require_record(repo_root, root_issue)

    if lane_label is not None:
        children = lane_selection(repo_root, lane_label, exclude=(root_issue,))
    else:
        children = tuple(
            (str(dep["id"]), str(dep.get("status", "")))
            for dep in record.get("dependents") or []
            if isinstance(dep, dict)
            and dep.get("dependency_type") == "parent-child"
            and "id" in dep
        )

    live_names = {session.name for session in worktree.list_sessions(repo_root)}
    adopted: list[AdoptedLane] = []
    candidates = [(root_issue, str(record.get("status", "")))]
    candidates += [(cid, status) for cid, status in children]
    for issue_id, status in candidates:
        if status == "closed":
            continue
        binding = _binding_of(repo_root, issue_id, record if issue_id == root_issue else None)
        if binding is None:
            continue
        adopted.append(
            AdoptedLane(
                issue_id=issue_id,
                status=status,
                binding=binding,
                live=binding.name in live_names,
            )
        )

    return SessionState(
        root_issue=root_issue,
        root_status=str(record.get("status", "")),
        children=children,
        adopted=tuple(adopted),
        lane_label=lane_label,
        session_id=session_id,
    )


def _show_issue(repo_root: Path, issue_id: str) -> dict | None:
    return tracker.read_record(repo_root, issue_id)


def _binding_of(
    repo_root: Path, issue_id: str, record: dict | None
) -> loop_state.WorktreeBinding | None:
    if record is None:
        record = _show_issue(repo_root, issue_id)
        if record is None:
            return None
    return loop_state.parse_worktree_ref(record.get("external_ref"))


@dataclass(frozen=True)
class LaneView:
    issue_id: str
    status: str
    worktree: str
    branch: str
    live: bool
    last_agent: str | None = None
    last_outcome: str | None = None
    last_run_at: str | None = None
    last_tokens: int | None = None


@dataclass(frozen=True)
class Observation:
    root_issue: str
    root_status: str
    children_total: int
    children_open: int
    done: bool
    lanes: tuple[LaneView, ...]
    pending_decisions: tuple[decisions.DecisionItem, ...]
    lane_label: str | None = None
    token_budget: int | None = None
    spent_tokens: int = 0
    human_wait_s: int = 0
    delegated_wait_s: int = 0
    dispatch_s: float = 0.0


def session_spend_status(repo_root: Path, session: SessionState) -> policy.SpendStatus:

    if session.lane_label is None:
        return policy.spend_status(repo_root, session.root_issue)
    selected = dict.fromkeys(policy.session_issue_ids(repo_root, session.root_issue))
    for issue_id, _status in session.children:
        selected.update(dict.fromkeys(policy.session_issue_ids(repo_root, issue_id)))
    return policy.spend_status(repo_root, session.root_issue, ids=tuple(selected))


def observe(repo_root: Path, root_issue: str, *, lane_label: str | None = None) -> Observation:

    state = derive_session(repo_root, root_issue, lane_label=lane_label)
    spend = session_spend_status(repo_root, state)
    limit = policy.active_token_limit(repo_root, root_issue)
    wait = policy.session_wait_summary(repo_root, root_issue)
    return Observation(
        root_issue=state.root_issue,
        root_status=state.root_status,
        children_total=len(state.children),
        children_open=len(state.open_children),
        done=state.done,
        lanes=tuple(lane_view(repo_root, lane) for lane in state.adopted),
        pending_decisions=decisions.pending(repo_root, root_issue),
        lane_label=lane_label,
        token_budget=limit.token_budget if limit is not None else None,
        spent_tokens=spend.spent_tokens,
        human_wait_s=wait.human_wait_s,
        delegated_wait_s=wait.delegated_wait_s,
        dispatch_s=wait.dispatch_s,
    )


def lane_view(repo_root: Path, lane: AdoptedLane) -> LaneView:

    latest = run_record.latest_record(repo_root, lane.issue_id)
    return LaneView(
        issue_id=lane.issue_id,
        status=lane.status,
        worktree=lane.binding.name,
        branch=lane.binding.branch,
        live=lane.live,
        last_agent=latest.agent if latest is not None else None,
        last_outcome=latest.outcome if latest is not None else None,
        last_run_at=latest.timestamp if latest is not None else None,
        last_tokens=latest.tokens if latest is not None else None,
    )


@dataclass(frozen=True)
class PassSpendAdmission:
    forecast_tokens: int | None
    remaining_tokens: int | None
    counted: tuple[str, ...]
    unforecast: tuple[str, ...]
    warning: str | None
    assumed: tuple[str, ...] = ()
    assumed_source: str = ""

    @property
    def coverage(self) -> str:

        if self.forecast_tokens is None:
            return "no lanes to start"
        parts = [f"{self.forecast_tokens} tokens forecast"]
        if self.remaining_tokens is not None:
            parts.append(f"{self.remaining_tokens} remaining under the grant")
        else:
            parts.append("no ceiling applies")
        if self.counted:
            parts.append(f"sized: {', '.join(self.counted)}")
        if self.assumed:
            parts.append(
                f"assumed at the unsizeable-lane bound ({self.assumed_source}): "
                f"{', '.join(self.assumed)}"
            )
        if self.unforecast:
            parts.append(f"UNBOUNDED, no figure at all: {', '.join(self.unforecast)}")
        return "; ".join(parts)


def admit_pass_spend(
    repo_root: Path,
    working_sets: tuple[WorkingSetAdmission, ...],
    status: policy.SpendStatus,
    sizing: SizingConfig,
) -> PassSpendAdmission:

    dispatching = tuple(item for item in working_sets if not item.refused)
    if not dispatching:
        return PassSpendAdmission(None, status.remaining_tokens, (), (), None)
    sized = tuple(item for item in dispatching if item.sizing is not None)
    forecasts: tuple[decompose.SpendForecast, ...] = ()
    if sized:
        with contextlib.suppress(RuntimeError, ValueError, OSError):
            forecasts = decompose.dispatch_spend_forecasts(
                repo_root, tuple(item.sizing for item in sized if item.sizing is not None), sizing
            )
    counted: list[str] = []
    total = 0
    if forecasts:
        for item, forecast in zip(sized, forecasts, strict=True):
            if forecast.tokens is None:
                continue
            counted.append(item.issue_id)
            total += forecast.tokens
    assumed = tuple(
        item.issue_id for item in dispatching if item.issue_id not in frozenset(counted)
    )
    assumed_source = ""
    if assumed:
        per_lane, assumed_source = decompose.unsized_lane_tokens(repo_root, sizing)
        total += per_lane * len(assumed)
    return PassSpendAdmission(
        forecast_tokens=total,
        remaining_tokens=status.remaining_tokens,
        counted=tuple(counted),
        unforecast=(),
        warning=policy.check_pass_spend(total, status),
        assumed=assumed,
        assumed_source=assumed_source,
    )


def ready_lanes(
    repo_root: Path, session: SessionState, *, skip: frozenset[str] = frozenset()
) -> tuple[AdoptedLane, ...]:

    blocked = set(loop_state.blocked_ids(repo_root))
    ranks = {node.issue_id: node.rank for node in loop_state.ready_ranked(repo_root)}
    live = [
        lane
        for lane in session.adopted
        if lane.live
        and loop_state.is_dispatchable(lane.status)
        and lane.issue_id not in blocked
        and lane.issue_id not in skip
        and not decisions.has_pending(repo_root, lane.issue_id)
        and _phase_of(repo_root, lane.issue_id) == "build"
        and not _has_subtasks(repo_root, lane.issue_id)
    ]
    return tuple(
        sorted(live, key=lambda lane: (ranks.get(lane.issue_id, float("inf")), lane.issue_id))
    )


def _phase_of(repo_root: Path, issue_id: str) -> str:
    return loop_state.read_node_state(repo_root, issue_id).phase


def _has_subtasks(repo_root: Path, issue_id: str) -> bool:

    record = _show_issue(repo_root, issue_id) or {}
    return any(
        isinstance(dep, dict) and dep.get("dependency_type") == "parent-child"
        for dep in record.get("dependents") or []
    )
