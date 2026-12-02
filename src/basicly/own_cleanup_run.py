from __future__ import annotations

import argparse
import os
import re
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from . import lane_owner, own_cleanup, remote_branches, tracker, worktree
from .checkout import git, main_checkout
from .own_cleanup import Context, Item

BUNDLES = Path(".cache/basicly/bundles")
NO_SESSION = (
    "basicly cleanup needs the session id: run it inside an agent session, "
    "or set BASICLY_TRACKER_SESSION"
)
NO_RECORD = (
    "basicly cleanup deletes only with --record RECORD, which lists each delete; "
    "run basicly cleanup --dry-run to see the plan"
)


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "cleanup", help="Remove this session's own merged worktrees, branches and scratch folders"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="List each verdict and change nothing"
    )
    parser.add_argument("--record", help="Record that lists each delete with its last commit")
    parser.add_argument(
        "--discard",
        action="append",
        default=[],
        metavar="LANE",
        help="Bundle an own unmerged lane branch, name the bundle on --record, then delete it",
    )


def line(item: Item) -> str:
    verdict = item.refusal or ("discard after a bundle" if item.bundle else "delete")
    head = f" at {item.head[:12]}" if item.head else ""
    return f"{item.kind} {item.name}{head}: {verdict}"


def context(
    main: Path, environ: Mapping[str, str], session: str, discard: list[str], home: Path
) -> Context:
    return Context(
        main,
        session,
        own_cleanup.default_branch(main),
        frozenset(discard),
        own_cleanup.open_lanes(main),
        own_cleanup.live_sessions(main, environ),
        home,
    )


def _bundle(ctx: Context, item: Item) -> str:
    name = f"{re.sub(r'[^A-Za-z0-9._-]', '-', item.branch)}-{item.head[:12]}.bundle"
    target = ctx.home / BUNDLES / ctx.main.name / name
    target.parent.mkdir(parents=True, exist_ok=True)
    git(["bundle", "create", str(target), item.branch], cwd=ctx.main)
    git(["bundle", "verify", str(target)], cwd=ctx.main)
    return (Path("~") / BUNDLES / ctx.main.name / name).as_posix()


def _entry(item: Item, bundles: Mapping[str, str]) -> str:
    text = f"- {item.kind} {item.name}"
    if item.head:
        text += f", branch {item.branch} at {item.head}"
    if item.name in bundles:
        text += f", bundle {bundles[item.name]}"
    return text


def _delete(ctx: Context, item: Item) -> str:
    if item.kind == "scratch":
        shutil.rmtree(item.path)
        return f"deleted scratch {item.name}"
    lane = worktree.load_session(item.name, ctx.main)
    if Path(item.path).exists():
        git(["worktree", "remove", item.path], cwd=ctx.main)
    git(["worktree", "prune"], cwd=ctx.main, check=False)
    if item.head:
        git(["branch", "-D", item.branch], cwd=ctx.main)
    note = f"deleted worktree {item.name}"
    if item.head and not item.bundle:
        kept = remote_branches.reclaim(ctx.main, item.branch, lane, worktree.unlanded_paths)
        note += f"; remote branch kept: {kept}" if kept else ""
    lane_owner.forget(worktree.session_file(item.name, ctx.main))
    return note


@dataclass(frozen=True)
class Options:
    dry_run: bool
    record: str | None
    discard: list[str]
    home: Path


def run(
    main: Path,
    environ: Mapping[str, str],
    options: Options,
    out: Callable[[str], None] = print,
) -> int:
    dry_run, record, discard, home = options.dry_run, options.record, options.discard, options.home
    session = lane_owner.session_id(environ)
    if not session:
        raise SystemExit(NO_SESSION)
    if not dry_run and not record:
        raise SystemExit(NO_RECORD)
    items = own_cleanup.plan(context(main, environ, session, discard, home), environ)
    unknown = set(discard) - {item.name for item in items if item.kind == "worktree"}
    if unknown:
        raise SystemExit(
            f"--discard names no lane of this repository: {', '.join(sorted(unknown))}; "
            "run basicly cleanup --dry-run to list the lanes"
        )
    for item in items:
        out(line(item))
    if dry_run or not record:
        return 0
    ctx = context(main, environ, session, discard, home)
    still = {
        (i.kind, i.name, i.head, i.bundle) for i in own_cleanup.plan(ctx, environ) if not i.refusal
    }
    chosen = [i for i in items if not i.refusal and (i.kind, i.name, i.head, i.bundle) in still]
    if not chosen:
        return 0
    bundles = {item.name: _bundle(ctx, item) for item in chosen if item.bundle}
    entries = [_entry(item, bundles) for item in chosen]
    tracker.add_comment(
        main, record, "\n".join([f"basicly cleanup by session {session}:", *entries])
    )
    for item in chosen:
        out(_delete(ctx, item))
    return 0


def cmd_cleanup(args: argparse.Namespace) -> int:
    options = Options(args.dry_run, args.record, args.discard, Path.home())
    return run(main_checkout(), os.environ, options)
