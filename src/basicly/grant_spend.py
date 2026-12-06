from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import owned_store, policy, run_record

UNREADABLE = (owned_store.TrackerDivergenceError, OSError, ValueError, KeyError, TypeError)


@dataclass(frozen=True)
class SpendSources:
    population: dict[str, dict]
    local: dict[str, list] | None
    ledger: dict[str, list]
    union: dict[str, list]


@dataclass(frozen=True)
class SpendSplit:
    tokens: int
    local: int | None
    ledger: int
    dispatches_seen: int


def spend_sources(repo_root: Path) -> SpendSources:
    return SpendSources(
        population=policy.records_by_id(repo_root),
        local=run_record.load_run_records(repo_root),
        ledger=run_record.tracker_history(repo_root),
        union=run_record.dispatch_history(repo_root),
    )


def grant_split(
    repo_root: Path,
    root_issue: str,
    grant: policy.Grant | policy.TokenLimit | None,
    *,
    sources: SpendSources | None = None,
) -> SpendSplit | None:

    if grant is None:
        return None
    held = sources if sources is not None else spend_sources(repo_root)
    try:
        ids = policy.session_issue_ids(repo_root, root_issue, population=held.population)
        union = policy.session_spend(repo_root, root_issue, ids=ids, history=held.union)
        ledger = policy.session_spend(repo_root, root_issue, ids=ids, history=held.ledger)
        local = (
            None
            if held.local is None
            else policy.session_spend(repo_root, root_issue, ids=ids, history=held.local)
        )
    except UNREADABLE:
        return None
    if not union.dispatches_seen:
        return None
    under = policy.tokens_under_grant
    return SpendSplit(
        tokens=under(union.measured_tokens, grant),
        local=None if local is None else under(local.measured_tokens, grant),
        ledger=under(ledger.measured_tokens, grant),
        dispatches_seen=union.dispatches_seen,
    )


def grant_spend(
    repo_root: Path,
    root_issue: str,
    grant: policy.Grant | policy.TokenLimit | None,
    *,
    sources: SpendSources | None = None,
) -> int | None:

    split = grant_split(repo_root, root_issue, grant, sources=sources)
    return None if split is None else split.tokens
