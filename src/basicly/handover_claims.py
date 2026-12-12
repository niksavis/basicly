from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from . import comment_rows, owned_store, tracker

MARKER = "[session handover"
CLOSED = "closed"
KIT_CLI = ".basicly/core/kit/tracker/cli.py"
UNREAD = "basicly cleanup --end: the vault was not read, so no handed-over claim was checked: "


@dataclass(frozen=True)
class Claims:
    holders: Mapping[str, Any]
    closed: frozenset[str]
    notes: Mapping[str, Sequence[Mapping[str, Any]]]


def _epoch(stamp: object) -> float | None:
    try:
        return datetime.fromisoformat(str(stamp)).timestamp()
    except ValueError:
        return None


def handed_over(notes: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, float]:
    found: dict[str, float] = {}
    for record, rows in notes.items():
        for row in rows:
            if not str(row.get(comment_rows.TEXT_KEY, "")).startswith(MARKER):
                continue
            at = _epoch(row.get(comment_rows.STAMP_KEY))
            if at is not None and at > found.get(record, float("-inf")):
                found[record] = at
    return found


def held(claims: Claims, session: str) -> list[str]:
    kept: list[str] = []
    for record, at in sorted(handed_over(claims.notes).items()):
        state = claims.holders.get(record)
        holder = getattr(state, "holder", None)
        since = getattr(state, "since", None)
        if record in claims.closed or not holder or holder[1] != session:
            continue
        if since is None or at >= since:
            kept.append(record)
    return kept


def unassign(main: Path, record: str) -> str:
    ledger = owned_store.ledger_dir(main)
    shown = ledger.relative_to(main) if ledger.is_relative_to(main) else ledger
    return f"python3 {KIT_CLI} unassign {shown.as_posix()} {record}"


def refusal(main: Path, records: Sequence[str]) -> str:
    commands = ", ".join(f"`{unassign(main, record)}`" for record in records)
    return (
        f"basicly cleanup --end refused: this session still holds {', '.join(records)}, "
        f"which its session handover note hands over; give each back with {commands}, "
        "then run it again"
    )


def read(main: Path) -> Claims | None:
    vault_cli = owned_store.packaged_kit("vault_cli")
    reached = vault_cli.presented(
        owned_store.ledger_dir(main), time.time, all_projects=False, asked=""
    )
    if reached is None:
        return None
    holders = vault_cli.vault_fold.fold(vault_cli.vault_clone.valid_events(reached[1])).records
    views = tracker.all_views(main)
    closed = frozenset(r for r, view in views.items() if str(getattr(view, "status", "")) == CLOSED)
    return Claims(holders, closed, tracker.all_comment_rows(main))


def _unread() -> tuple[type[BaseException], ...]:
    git_runner = owned_store.packaged_kit("vault_cli").vault_commit_hook.git_runner
    return (*tracker.READ_FAILURES, git_runner.GitRunnerError)


def check(main: Path, environ: Mapping[str, str], out: Callable[[str], None]) -> None:
    session = owned_store.packaged_kit("vault_session").session_of(environ)
    if not session:
        return
    try:
        claims = read(main)
    except _unread() as exc:
        out(UNREAD + str(exc))
        return
    if claims is None:
        return
    records = held(claims, session)
    if records:
        raise SystemExit(refusal(main, records))
