from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import (
    landed,
    lane_lock,
    lane_owner,
    lane_unseen,
    live_process,
    loop_state,
    own_backups,
    tracker,
    worktree,
)
from .checkout import git

REMOTE = "origin"
NOT_OWN_BACKUP = "not own: no creation log names this session"
STORE_ENV = "ORCH_STATE_ROOT"
SCRATCH = Path(".cache/basicly/scratch")
CLAIM_LATER = (
    "a lane made before basicly cleanup recorded owners stays until a later record adds a claim"
)


@dataclass(frozen=True)
class Item:
    kind: str
    name: str
    head: str = ""
    refusal: str = ""
    path: str = ""
    branch: str = ""
    bundle: bool = False
    older: bool = False


@dataclass(frozen=True)
class Context:
    main: Path
    session: str
    default: str
    discard: frozenset[str] = frozenset()
    bound: Mapping[str, str] = field(default_factory=dict)
    live: Mapping[Path, str] = field(default_factory=dict)
    texts: tuple[tuple[str, str], ...] = ()
    end: bool = False
    home: Path = field(default_factory=Path.home)
    temp: Path = field(default_factory=lambda: Path(tempfile.gettempdir()))
    change: own_backups.Change | None = None


def _out(args: list[str], cwd: Path) -> tuple[int, str]:
    done = git(args, cwd=cwd, check=False)
    return done.returncode, (
        done.stdout if done.returncode == 0 else done.stderr or done.stdout
    ).strip()


def default_branch(main: Path) -> str:
    fetched, _ = _out(["fetch", "--quiet", REMOTE], main)
    if fetched != 0:
        return ""
    code, ref = _out(["symbolic-ref", "--short", f"refs/remotes/{REMOTE}/HEAD"], main)
    return ref.removeprefix(f"{REMOTE}/") if code == 0 and ref.startswith(f"{REMOTE}/") else ""


def open_records(main: Path) -> tuple[dict[str, str], tuple[tuple[str, str], ...]]:
    bound: dict[str, str] = {}
    texts: list[tuple[str, str]] = []
    for record in tracker.all_records(main):
        if record.get("status") == "closed":
            continue
        ident = str(record.get("id"))
        binding = loop_state.parse_worktree_ref(record.get("external_ref"))
        if binding is not None:
            bound[binding.name] = bound[binding.branch] = ident
        texts.append((ident, json.dumps(record, ensure_ascii=False)))
    return bound, tuple(texts)


def holds_record(main: Path, record: str) -> bool:
    return tracker.read_record(main, record) is not None


def closed_records(main: Path) -> set[str]:
    return {
        str(record.get("id"))
        for record in tracker.all_records(main)
        if record.get("status") == "closed"
    }


def _store(main: Path, environ: Mapping[str, str]) -> Path | None:
    named = environ.get(STORE_ENV, "")
    if named:
        return Path(named) if Path(named).is_dir() else None
    for folder in (main, *main.parents):
        if (folder / ".orchestrator" / "sessions").is_dir():
            return folder / ".orchestrator"
    return None


def live_sessions(
    main: Path, environ: Mapping[str, str], skip: Collection[int] = ()
) -> dict[Path, str]:
    root = _store(main, environ)
    found: dict[Path, str] = {}
    for path in sorted((root / "sessions").glob("*.json")) if root else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except OSError, ValueError:
            continue
        cwd, pid = (data.get("cwd"), data.get("pid")) if isinstance(data, dict) else (None, None)
        if (
            isinstance(cwd, str)
            and cwd
            and isinstance(pid, int)
            and pid not in skip
            and live_process.alive(pid, data.get("pid_start"))
        ):
            found[Path(cwd).resolve()] = str(data.get("name") or path.stem)
    return found


def in_use(lane: Path, sessions: Mapping[Path, str], skip: Collection[int] = ()) -> str:
    target = lane.resolve()
    found = next((name for cwd, name in sessions.items() if cwd.is_relative_to(target)), "")
    found = found or (live_process.inside(target, skip) if lane.exists() else "")
    return f"a live session works in it: {found}" if found else ""


def branch_head(main: Path, branch: str) -> str:
    code, sha = _out(["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], main)
    return sha if code == 0 else ""


def merged(ctx: Context, head: str) -> str:
    if not ctx.default:
        return (
            f"not merged: the fetch of {REMOTE} or its default branch failed, "
            "so it was not compared"
        )
    shown = f"{REMOTE}/{ctx.default}"
    verdict = landed.judge(ctx.main, head, f"refs/remotes/{shown}", shown)
    if verdict.held:
        return ""
    span = ["rev-list", "--right-only", f"{shown}...{head}"]
    left = _out([*span, "--cherry-pick"], ctx.main)[1] or _out(span, ctx.main)[1]
    return (
        f"not merged: {len(left.splitlines())} commit(s) are not on {shown}: {verdict.why}; "
        "pass --discard with the lane name to bundle the branch and delete it"
    )


def clean(path: Path) -> str:
    if not path.exists():
        return ""
    code, out = _out(["status", "--porcelain"], path)
    if code != 0:
        return f"not clean: git status failed: {out}"
    if not out:
        return ""
    told = f"not clean: git status --porcelain lists {len(out.splitlines())} path(s)"
    return "\n".join(filter(None, (told, lane_unseen.nested(path))))


def live(ctx: Context, lane: worktree.Session) -> str:
    if used := in_use(lane.path, ctx.live):
        return used
    if lane.path.exists():
        try:
            held = lane_lock.held_by_other(ctx.main, lane.path, lane.branch)
        except RuntimeError as exc:
            return f"a live session may work in it: git could not read its lock: {exc}"
        if held:
            moved = lane_lock.mismatch(ctx.main, lane.path, lane.branch)
            return moved or "a live session works in it: the worktree is locked"
    return ""


def lane_item(ctx: Context, lane: worktree.Session) -> Item:
    head = branch_head(ctx.main, lane.branch)
    made = lane_owner.owner(worktree.session_file(lane.name, ctx.main))
    item = Item("worktree", lane.name, head, path=lane.worktree_path, branch=lane.branch)
    if not made:
        return _refused(item, f"not own: no creation log names its session; {CLAIM_LATER}")
    if made != ctx.session:
        return _refused(item, "not own: another session created it")
    record = ctx.bound.get(lane.name) or ctx.bound.get(lane.branch) or _named(ctx, lane)
    if record:
        return _refused(item, f"an open record names it as its lane: {record}")
    needed = landed.base_of(ctx.main, lane.branch)
    for reason in (live(ctx, lane), clean(lane.path), needed):
        if reason:
            return _refused(item, reason)
    unmerged = merged(ctx, head) if head else ""
    bundle = bool(unmerged) and lane.name in ctx.discard
    older = bool(unmerged) and not bundle and _older(ctx, lane)
    if unmerged and not bundle and not older:
        return _refused(item, unmerged)
    return Item(item.kind, item.name, head, "", item.path, item.branch, bundle, older)


def _older(ctx: Context, lane: worktree.Session) -> bool:
    return ctx.change is not None and own_backups.is_merged_copy(ctx.main, ctx.change, lane.branch)


def backup_items(ctx: Context) -> list[Item]:
    if ctx.change is None:
        return []
    return [
        Item(
            "backup",
            found.name,
            found.head,
            found.refusal if found.owner == ctx.session else NOT_OWN_BACKUP,
            str(found.path),
        )
        for found in own_backups.backups(ctx.main, ctx.home, ctx.change)
    ]


def _named(ctx: Context, lane: worktree.Session) -> str:
    return next(
        (ident for ident, text in ctx.texts if lane.name in text or lane.branch in text), ""
    )


def _refused(item: Item, reason: str) -> Item:
    return Item(item.kind, item.name, item.head, reason, item.path, item.branch)


def orphan_branches(main: Path, lanes: list[worktree.Session]) -> list[Item]:
    code, out = _out(
        ["for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads/harness/"], main
    )
    known = {lane.branch for lane in lanes}
    rows = [line.split(" ", 1) for line in out.splitlines()] if code == 0 else []
    return [
        Item("branch", name, sha, f"not own: no creation log names its session; {CLAIM_LATER}")
        for name, sha in rows
        if name not in known
    ]


def tags(main: Path) -> list[Item]:
    code, out = _out(
        ["for-each-ref", "--format=%(refname:short) %(objectname)", "refs/tags/"], main
    )
    local = [line.split(" ", 1) for line in out.splitlines()] if code == 0 else []
    if not local:
        return []
    listed, remote = _out(["ls-remote", "--tags", REMOTE], main)
    if listed != 0:
        return [Item("tag", "*", refusal=f"not compared: git ls-remote {REMOTE} failed: {remote}")]
    pushed = {
        line.split("\t")[-1].removeprefix("refs/tags/").removesuffix("^{}")
        for line in remote.splitlines()
    }
    reason = "kept: no creation log names the session that made a tag"
    return [Item("tag", name, sha, reason) for name, sha in local if name not in pushed]


def scratch(ctx: Context, environ: Mapping[str, str]) -> list[Item]:
    folders = [ctx.home / SCRATCH / ctx.session]
    claude = lane_owner.session_id(environ, ("CLAUDE_CODE_SESSION_ID",))
    uid = getattr(os, "getuid", lambda: None)()
    if claude and uid is not None:
        folders += sorted((ctx.temp / f"claude-{uid}").glob(f"*/{claude}/scratchpad"))
    reason = "" if ctx.end else "kept: this session is live; pass --end when the session ends"
    return [
        Item(
            "scratch",
            folder.relative_to(folder.parents[1]).as_posix(),
            refusal=reason,
            path=str(folder),
        )
        for folder in folders
        if folder.is_dir()
    ]


def plan(ctx: Context, environ: Mapping[str, str]) -> list[Item]:
    lanes = worktree.list_sessions(ctx.main)
    items = [lane_item(ctx, lane) for lane in lanes]
    items += orphan_branches(ctx.main, lanes) + tags(ctx.main)
    return items + backup_items(ctx) + scratch(ctx, environ)
