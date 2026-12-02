from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import landing_lock, lane_owner, loop_state, tracker, worktree
from .checkout import git

REMOTE = "origin"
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


@dataclass(frozen=True)
class Context:
    main: Path
    session: str
    default: str
    discard: frozenset[str] = frozenset()
    bound: Mapping[str, str] = field(default_factory=dict)
    live: Mapping[Path, str] = field(default_factory=dict)
    home: Path = field(default_factory=Path.home)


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


def open_lanes(main: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    for record in tracker.all_records(main):
        if record.get("status") == "closed":
            continue
        binding = loop_state.parse_worktree_ref(record.get("external_ref"))
        if binding is not None:
            found[binding.name] = found[binding.branch] = str(record.get("id"))
    return found


def _store(main: Path, environ: Mapping[str, str]) -> Path | None:
    named = environ.get(STORE_ENV, "")
    if named:
        return Path(named) if Path(named).is_dir() else None
    for folder in (main, *main.parents):
        if (folder / ".orchestrator" / "sessions").is_dir():
            return folder / ".orchestrator"
    return None


def _alive(pid: int, began: object) -> bool:
    stat = Path(f"/proc/{pid}/stat")
    if isinstance(began, int) and began and Path("/proc/self/stat").is_file():
        try:
            text = stat.read_text(encoding="utf-8")
        except OSError:
            return False
        return int(text[text.rindex(")") + 2 :].split()[19]) == began
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def live_sessions(main: Path, environ: Mapping[str, str]) -> dict[Path, str]:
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
            and _alive(pid, data.get("pid_start"))
        ):
            found[Path(cwd).resolve()] = str(data.get("name") or path.stem)
    return found


def _head(main: Path, branch: str) -> str:
    code, sha = _out(["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], main)
    return sha if code == 0 else ""


def merged(ctx: Context, branch: str) -> str:
    if not ctx.default:
        return (
            f"not merged: the fetch of {REMOTE} or its default branch failed, "
            "so it was not compared"
        )
    code, out = _out(["cherry", f"{REMOTE}/{ctx.default}", branch], ctx.main)
    if code != 0:
        return f"not merged: git cherry failed: {out}"
    ahead = [line for line in out.splitlines() if line.startswith("+")]
    if not ahead:
        return ""
    return (
        f"not merged: {len(ahead)} commit(s) are not on {REMOTE}/{ctx.default}; "
        "pass --discard with the lane name to bundle the branch and delete it"
    )


def clean(path: Path) -> str:
    if not path.exists():
        return ""
    code, out = _out(["status", "--porcelain"], path)
    if code != 0:
        return f"not clean: git status failed: {out}"
    return f"not clean: git status --porcelain lists {len(out.splitlines())} path(s)" if out else ""


def live(ctx: Context, lane: worktree.Session) -> str:
    held = landing_lock.holder(ctx.main)
    if held is not None and held.lane == lane.name:
        return f"a live session works in it: the landing lock names it for {held.record}"
    target = lane.path.resolve()
    if lane.path.exists():
        code, lock = _out(["rev-parse", "--git-path", "locked"], lane.path)
        if code != 0:
            return f"a live session may work in it: git could not read its lock: {lock}"
        if (lane.path / lock).exists():
            return "a live session works in it: the worktree is locked"
    for cwd, name in ctx.live.items():
        if cwd.is_relative_to(target):
            return f"a live session works in it: {name}"
    return ""


def lane_item(ctx: Context, lane: worktree.Session) -> Item:
    head = _head(ctx.main, lane.branch)
    made = lane_owner.owner(worktree.session_file(lane.name, ctx.main))
    item = Item("worktree", lane.name, head, path=lane.worktree_path, branch=lane.branch)
    if not made:
        return _refused(item, f"not own: no creation log names its session; {CLAIM_LATER}")
    if made != ctx.session:
        return _refused(item, "not own: another session created it")
    record = ctx.bound.get(lane.name) or ctx.bound.get(lane.branch)
    if record:
        return _refused(item, f"an open record names it as its lane: {record}")
    for reason in (live(ctx, lane), clean(lane.path)):
        if reason:
            return _refused(item, reason)
    unmerged = merged(ctx, lane.branch) if head else ""
    if unmerged and lane.name not in ctx.discard:
        return _refused(item, unmerged)
    return Item(item.kind, item.name, head, "", item.path, item.branch, bool(unmerged))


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
        folders += sorted(Path(tempfile.gettempdir(), f"claude-{uid}").glob(f"*/{claude}"))
    return [Item("scratch", folder.name, path=str(folder)) for folder in folders if folder.is_dir()]


def plan(ctx: Context, environ: Mapping[str, str]) -> list[Item]:
    lanes = worktree.list_sessions(ctx.main)
    items = [lane_item(ctx, lane) for lane in lanes]
    return items + orphan_branches(ctx.main, lanes) + tags(ctx.main) + scratch(ctx, environ)
