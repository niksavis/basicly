from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import lane_meta, lane_owner, loop_state, tracker, worktree
from .config import load_worktree_config

FIX = "basicly worktree create {name} --record RECORD"


def add_parser(worktree_sub: argparse._SubParsersAction) -> None:
    wt_create = worktree_sub.add_parser(
        "create", help="Create + provision a sibling worktree on harness/<name>"
    )
    wt_create.add_argument("name")
    wt_create.add_argument(
        "--base",
        default=None,
        help=(
            "Base branch to fork from (default: [worktree].base_branch or current); "
            "a branch with an upstream forks from that upstream after a fetch"
        ),
    )
    wt_create.add_argument(
        "--record",
        default="",
        help="the record the lane delivers; a NAME that is a record id is its own record",
    )
    wt_create.add_argument("--purpose", choices=lane_meta.PURPOSES, default="deliver")
    wt_create.add_argument(
        "--expires", default="", help="experiment only: 36h, 3d or an ISO time, at most 3 days"
    )


def _owner_refusal(args: argparse.Namespace, record: dict | None, repo_root: Path) -> str:
    if record is not None and args.record and args.record != args.name:
        return (
            f"{args.name} is a record and --record {args.record} names another one; "
            f"drop --record, or give the lane a name that is not a record"
        )
    if record is None and not args.record:
        return f"name the record the lane delivers; run: {FIX.format(name=args.name)}"
    tracked = tracker.ledger_dir(repo_root).is_dir()
    if args.record and tracked and tracker.read_record(repo_root, args.record) is None:
        return (
            f"the tracker holds no record {args.record}; "
            f"check the id with basicly tracker show {args.record}"
        )
    return ""


def _refuse(message: str) -> int:
    print(f"Error: {message}", file=sys.stderr)
    return 2


def cmd_create(args: argparse.Namespace, repo_root: Path) -> int:
    config = load_worktree_config(repo_root)
    record = tracker.read_record(repo_root, args.name)
    refusal = _owner_refusal(args, record, repo_root)
    if refusal:
        return _refuse(refusal)
    owner = args.record or args.name
    try:
        meta = lane_meta.make(owner, lane_owner.session_id(os.environ), args.purpose, args.expires)
    except SystemExit as exc:
        return _refuse(str(exc))
    bound = loop_state.parse_worktree_ref(record.get("external_ref")) if record else None
    if bound is not None:
        return _refuse(
            f"{args.name} is already bound to worktree {bound.name!r} on "
            f"{bound.branch!r}; land or clean up that lane before provisioning another"
        )
    refusal = worktree.cap_refusal(config.concurrency, repo_root)
    if refusal:
        return _refuse(refusal)
    base = args.base or config.base_branch
    session = worktree.create(args.name, base=base, repo_root=repo_root, meta=meta)
    lane_owner.record(worktree.session_file(session.name, repo_root))
    until = f", expires {meta.expires}" if meta.expires else ""
    print(f"  record: {meta.record} ({meta.purpose}{until})")
    if record is None:
        return 0
    return _bind(repo_root, args.name, session)


def _bind(repo_root: Path, issue_id: str, session: worktree.Session) -> int:
    ref = loop_state.format_worktree_ref(session.name, session.branch)
    try:
        tracker.write(repo_root, ["update", issue_id, "--external-ref", ref])
    except RuntimeError as exc:
        print(
            f"Error: worktree {session.name!r} exists but {issue_id} could not be bound "
            f"to it ({exc}); the loop will read this record as intake until "
            f"`basicly tracker update {issue_id} --external-ref {ref}` lands",
            file=sys.stderr,
        )
        return 1
    print(f"  bound:  {issue_id} -> {ref}")
    return 0
