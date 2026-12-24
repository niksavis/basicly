from __future__ import annotations

import argparse
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import (
    handover_claims,
    lane_hooks,
    lane_lock,
    lane_owner,
    lefthook_binary,
    own_backups,
    own_cleanup,
    remote_branches,
    removal_log,
    tracker,
    worktree,
    worktree_preservation,
)
from .checkout import git, git_common_dir, main_checkout
from .own_cleanup import Context, Item

KNOWN_LIMIT = (
    "known limit: a live session is seen only through the worktree lock "
    "and the working folder in the orch session store"
)
NO_SESSION = (
    "basicly cleanup needs the session id: run it inside an agent session, "
    "or set BASICLY_TRACKER_SESSION"
)
BACKUP_DELETES = False
BACKUPS_OFF = (
    "basicly cleanup --backups only lists for now and deletes nothing; "
    "run it with --dry-run, or run basicly cleanup --record RECORD without --backups"
)
COMMAND = "basicly cleanup"
NO_CHANGE = "--backups needs --record RECORD, the closed record of the merged change"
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
    parser.add_argument(
        "--backups",
        action="store_true",
        help="With --dry-run: also list own lanes and backups whose commits --record merged",
    )
    parser.add_argument(
        "--end", action="store_true", help="The session ends: also remove its own scratch folders"
    )


def command(record: str) -> str:
    return f"basicly cleanup --record {record}"


def line(item: Item) -> str:
    chosen = "delete a merged copy of the change" if item.older else "delete"
    verdict = item.refusal or ("discard after a bundle" if item.bundle else chosen)
    head = f" at {item.head[:12]}" if item.head else ""
    return f"{item.kind} {item.name}{head}: {verdict}"


def context(main: Path, environ: Mapping[str, str], session: str, options: Options) -> Context:
    bound, texts = own_cleanup.open_records(main)
    default = own_cleanup.default_branch(main)
    return Context(
        main,
        session,
        default,
        frozenset(options.discard),
        bound,
        own_cleanup.live_sessions(main, environ),
        texts,
        options.end,
        options.home,
        options.temp,
        _change(main, default, options),
    )


def _change(main: Path, default: str, options: Options) -> own_backups.Change | None:
    if not options.backups:
        return None
    if not options.record:
        raise SystemExit(NO_CHANGE)
    if not options.dry_run and not BACKUP_DELETES:
        raise SystemExit(BACKUPS_OFF)
    upstream = f"{own_cleanup.REMOTE}/{default}"
    found = own_backups.merged_change(main, options.record, upstream)
    if isinstance(found, str):
        raise SystemExit(f"basicly cleanup --backups deletes nothing: {found}")
    return found


def _bundle(ctx: Context, item: Item) -> str:
    name = f"{re.sub(r'[^A-Za-z0-9._-]', '-', item.branch)}-{item.head[:12]}.bundle"
    target = ctx.home / own_backups.BUNDLES / ctx.main.name / name
    target.parent.mkdir(parents=True, exist_ok=True)
    git(["bundle", "create", str(target), item.branch], cwd=ctx.main)
    git(["bundle", "verify", str(target)], cwd=ctx.main)
    lane_owner.record(target, {lane_owner.SESSION_ENVS[0]: ctx.session})
    return (Path("~") / own_backups.BUNDLES / ctx.main.name / name).as_posix()


def _entry(item: Item, bundles: Mapping[str, str]) -> str:
    text = f"- {item.kind} {item.name}"
    if item.head:
        text += f", branch {item.branch} at {item.head}" if item.branch else f" at {item.head}"
    if item.name in bundles:
        text += f", bundle {bundles[item.name]}"
    return text


def _drop_branch(main: Path, item: Item) -> str:
    ref = f"refs/heads/{item.branch}"
    used = git(["for-each-ref", "--format=%(worktreepath)", ref], cwd=main, check=False)
    if used.returncode != 0 or used.stdout.strip():
        return "another worktree has it checked out, or git could not tell"
    gone = git(["update-ref", "-d", ref, item.head], cwd=main, check=False)
    if gone.returncode != 0:
        return f"git did not delete it at {item.head}: {(gone.stderr or gone.stdout).strip()}"
    git(["config", "--remove-section", f"branch.{item.branch}"], cwd=main, check=False)
    return ""


def _drop_remote(main: Path, item: Item, lane: worktree.Session | None) -> str:
    pushed = remote_branches.remote_head(main, item.branch)
    if pushed and pushed != item.head:
        return f"it is at {pushed}, not at the proved commit"
    return remote_branches.reclaim(main, item.branch, lane, worktree.unlanded_paths)


def _remove(ctx: Context, item: Item) -> str:
    path = Path(item.path)
    lefthook_binary.refuse_cleanup(ctx.main, item.name)
    if path.exists():
        worktree._assert_removable_checkout(ctx.main, path, item.branch)
        verdict = worktree._worktree_removal_verdict(path)
        if not verdict.may_remove:
            return verdict.holds
        worktree_preservation.preserve(ctx.main, path, verdict.preserve)
        with lane_lock.lifted(ctx.main, path, item.branch):
            done = git(["worktree", "remove", item.path], cwd=ctx.main, check=False)
        if done.returncode != 0:
            return (done.stderr or done.stdout).strip()
    lane_lock.release_missing(ctx.main, path, item.branch)
    git(["worktree", "prune"], cwd=ctx.main, check=False)
    if (ctx.main / "lefthook.yml").exists():
        note = worktree.refresh_hooks(ctx.main)
        if note.startswith(lane_hooks.LEFT):
            print(f"  {note}")
    return ""


def _delete(ctx: Context, item: Item) -> str:
    if item.kind == "scratch":
        shutil.rmtree(item.path)
        return f"deleted scratch {item.name}"
    if item.kind == "backup":
        path = Path(item.path)
        if path.is_dir():
            shutil.rmtree(path)
        else:
            lane_owner.forget(path)
        return f"deleted backup {item.name}"
    lane = worktree.load_session(item.name, ctx.main)
    if own_cleanup.branch_head(ctx.main, item.branch) != item.head:
        return f"kept worktree {item.name}: its branch moved after the check"
    try:
        held = _remove(ctx, item)
    except SystemExit as exc:
        held = str(exc)
    if held:
        return f"kept worktree {item.name}: {held}"
    note = f"deleted worktree {item.name}"
    if item.head:
        if kept := _drop_branch(ctx.main, item):
            return f"kept branch {item.branch}: {kept}"
        if not item.bundle and not item.older:
            remote = _drop_remote(ctx.main, item, lane)
            note += f"; remote branch kept: {remote}" if remote else ""
    lane_owner.forget(worktree.session_file(item.name, ctx.main))
    return note


def _logged_delete(ctx: Context, item: Item) -> tuple[str, bool]:
    path = Path(item.path) if item.path else None
    existed = bool(path and path.exists())
    note = _delete(ctx, item)
    removed = note.startswith("deleted ") or (existed and path is not None and not path.exists())
    if not removed:
        return note, False
    removal = removal_log.Removal(
        item.kind,
        removal_log.relative(path, ctx.main) if path else item.name,
        branch=item.branch,
        commit=item.head,
        remover=f"{COMMAND} session {ctx.session}",
        branch_deleted=bool(item.branch) and not own_cleanup.branch_head(ctx.main, item.branch),
    )
    try:
        removal_log.write(git_common_dir(ctx.main), removal)
    except OSError as exc:
        return f"{note}; could not log it: {exc}", False
    return note, True


@dataclass(frozen=True)
class Options:
    dry_run: bool
    record: str | None
    discard: list[str]
    home: Path
    end: bool = False
    temp: Path = field(default_factory=lambda: Path(tempfile.gettempdir()))
    backups: bool = False


def run(
    main: Path,
    environ: Mapping[str, str],
    options: Options,
    out: Callable[[str], None] = print,
) -> int:
    dry_run, record, discard = options.dry_run, options.record, options.discard
    session = lane_owner.session_id(environ)
    if not session:
        raise SystemExit(NO_SESSION)
    if not dry_run and not record:
        raise SystemExit(NO_RECORD)
    if options.end:
        handover_claims.check(main, environ, out)
    items = own_cleanup.plan(context(main, environ, session, options), environ)
    unknown = set(discard) - {item.name for item in items if item.kind == "worktree"}
    if unknown:
        raise SystemExit(
            f"--discard names no lane of this repository: {', '.join(sorted(unknown))}; "
            "run basicly cleanup --dry-run to list the lanes"
        )
    for item in items:
        out(line(item))
    out(KNOWN_LIMIT)
    if dry_run or not record:
        return 0
    ctx = context(main, environ, session, options)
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
    done = [_logged_delete(ctx, item) for item in chosen]
    notes = [note for note, _ in done]
    for note in notes:
        out(note)
    if any(logged for _, logged in done):
        out(f"{COMMAND}: removals logged to {removal_log.location(git_common_dir(main))}")
    kept = [note for note in notes if note.startswith("kept ")]
    if kept:
        lines = ["basicly cleanup did not delete these listed items:", *kept]
        tracker.add_comment(main, record, "\n- ".join(lines))
    return 1 if kept else 0


def cmd_cleanup(args: argparse.Namespace) -> int:
    options = Options(
        args.dry_run, args.record, args.discard, Path.home(), args.end, backups=args.backups
    )
    return run(main_checkout(), os.environ, options)
