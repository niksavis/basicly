from __future__ import annotations

import argparse
import re
import subprocess  # nosec B404
from collections.abc import Callable, Mapping
from pathlib import Path

from . import (
    cleanup_registry,
    lane_sweep,
    live_process,
    own_cleanup,
    removal_log,
    stopped_git,
    worktree,
)
from .checkout import git, git_common_dir, main_checkout, registered_worktrees, run

REMOTE = "origin"
PULL_TIMEOUT_S = 60
PREFIX = "lane cleanup"
COMMAND = "basicly worktree prune-merged"
CLEANUP_COMMAND = "basicly worktree cleanup"
FAILURES = (SystemExit, OSError, ValueError, RuntimeError, subprocess.SubprocessError)
SUBJECT_IDS = re.compile(r"\(([^()]*)\)\s*$")
OWN_COMMITS = 200
REMOVED = re.compile(rf"(?:{PREFIX}|{cleanup_registry.PREFIX}): removed ")
ORDINARY = re.compile(
    r": kept [^:]+: (?:not merged into |no commits of its own yet$|a live session works in it: "
    r"|not clean: git status --porcelain lists "
    r"|its record \S+ is (?:open|not closed in this ledger)$"
    r"|its lane (?:is not merged into |folder still exists$)|younger than )"
)

type Cleanup = Callable[..., None]
type Records = Callable[[Path], tuple[dict[str, str], tuple[tuple[str, str], ...]]]
type Closed = Callable[[Path], set[str]]


def _out(args: list[str], cwd: Path) -> tuple[int, str]:
    done = git(args, cwd=cwd, check=False)
    return done.returncode, (done.stdout or "").strip()


def in_main(cwd: Path) -> bool:
    own = _out(["rev-parse", "--path-format=absolute", "--git-dir"], cwd)
    common = _out(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd)
    return own[0] == 0 and common[0] == 0 and Path(own[1]) == Path(common[1])


def default_ref(main: Path) -> str:
    code, ref = _out(["symbolic-ref", "--quiet", f"refs/remotes/{REMOTE}/HEAD"], main)
    ref = ref if code == 0 and ref else f"refs/remotes/{REMOTE}/main"
    found, _ = _out(["rev-parse", "--verify", "--quiet", ref], main)
    return ref if found == 0 else ""


def all_lanes(main: Path) -> list[worktree.Session]:
    saved = [
        s
        for s in worktree.list_sessions(main)
        if s.branch.startswith(worktree.BRANCH_PREFIX) and Path(s.worktree_path).is_dir()
    ]
    known = {s.path.resolve() for s in saved}
    root = worktree.worktrees_root(main).resolve()
    for path, branch in registered_worktrees(main).items():
        target = path.resolve()
        if (
            branch
            and branch.startswith(worktree.BRANCH_PREFIX)
            and target.parent == root
            and target not in known
            and target.is_dir()
        ):
            saved.append(worktree.Session(path.name, branch, "", "", str(path), ""))
    return saved


def git_reason(main: Path, lane: worktree.Session, ref: str, chain: set[str], live: str) -> str:
    head = own_cleanup.branch_head(main, lane.branch)
    if not head:
        return f"no local branch {lane.branch}"
    merged, _ = _out(["merge-base", "--is-ancestor", head, ref], main)
    if merged != 0:
        return f"not merged into {ref.removeprefix('refs/remotes/')}"
    if head in chain:
        return "no commits of its own yet"
    return live or own_cleanup.clean(lane.path)


def lane_record(lane: worktree.Session, bound: Mapping[str, str], ids: list[str]) -> str:
    found = bound.get(lane.name) or bound.get(lane.branch)
    if found:
        return found
    for ident in ids:
        core = ident.split("-", 1)[-1]
        for form in {core.replace(".", "-"), core.replace(".", "")}:
            if form and (lane.name == form or lane.name.startswith(f"{form}-")):
                return ident
    return ""


def named_record(main: Path, lane: worktree.Session, chain: set[str], ids: list[str]) -> str:
    log = ["log", "--first-parent", f"-n{OWN_COMMITS}", "--format=%H %s", lane.branch]
    _, text = _out(log, main)
    open_ids = set(ids)
    for line in text.splitlines():
        sha, _, subject = line.partition(" ")
        if sha in chain:
            break
        match = SUBJECT_IDS.search(subject)
        named = [part.strip() for part in match.group(1).split(",")] if match else []
        found = next((ident for ident in named if ident in open_ids), "")
        if found:
            return found
    return ""


def prune(
    main: Path,
    environ: Mapping[str, str],
    cleanup: Cleanup = worktree.cleanup,
    records: Records = own_cleanup.open_records,
    closed: Closed = own_cleanup.closed_records,
) -> list[str]:
    if not in_main(main):
        return []
    lanes = all_lanes(main)
    registered = cleanup_registry.entries(git_common_dir(main))
    if not lanes and not registered:
        return []
    ref = default_ref(main)
    if not ref:
        return [f"{PREFIX}: skipped, no {REMOTE} default branch to compare with"]
    _, chain_text = _out(["rev-list", "--first-parent", ref], main)
    chain = set(chain_text.split())
    ctx = own_cleanup.Context(main, "", "", live=own_cleanup.live_sessions(main, environ))
    lines, survivors = survey(main, lanes, ref, chain, ctx)
    if not survivors and not registered:
        return lines
    try:
        bound, texts = records(main)
        done = closed(main) if registered else set()
    except FAILURES as exc:
        lines += [f"{PREFIX}: kept {s.name}: tracker not read: {exc}" for s in survivors]
        if registered:
            lines.append(f"{cleanup_registry.PREFIX}: kept every entry: tracker not read: {exc}")
        return lines
    ids = [ident for ident, _ in texts]
    for lane in survivors:
        record = lane_record(lane, bound, ids) or named_record(main, lane, chain, ids)
        if record:
            lines.append(f"{PREFIX}: kept {lane.name}: its record {record} is open")
            continue
        if stopped := stopped_git.stopped(main):
            lines.append(f"{PREFIX}: kept {lane.name}: {stopped}")
            continue
        head = own_cleanup.branch_head(main, lane.branch)
        try:
            cleanup(lane.name, force=False, repo_root=main, local_only=True)
        except FAILURES as exc:
            lines.append(f"{PREFIX}: kept {lane.name}: cleanup refused: {exc}")
            continue
        lines.append(f"{PREFIX}: removed {lane.name} (merged, clean, no record found)")
        lines += logged(main, lane, head, environ)
    if registered:
        lines += cleanup_registry.prune(
            git_common_dir(main),
            done,
            lambda name: lane_reason(main, name, ref, chain, ctx),
            cause=removal_log.Cause(
                removal_log.remover(COMMAND, environ), removal_log.trigger(environ)
            ),
        )
    return lines


def logged(main: Path, lane: worktree.Session, head: str, environ: Mapping[str, str]) -> list[str]:
    try:
        removal = removal_log.Removal(
            "worktree",
            removal_log.relative(lane.path, main),
            branch=lane.branch,
            commit=head,
            remover=removal_log.remover(COMMAND, environ),
            branch_deleted=not own_cleanup.branch_head(main, lane.branch),
            trigger=removal_log.trigger(environ),
        )
        removal_log.write(git_common_dir(main), removal)
    except OSError as exc:
        return [f"{PREFIX}: removed {lane.name} but could not log it: {exc}"]
    return []


def survey(
    main: Path, lanes: list[worktree.Session], ref: str, chain: set[str], ctx: own_cleanup.Context
) -> tuple[list[str], list[worktree.Session]]:
    lines: list[str] = []
    survivors: list[worktree.Session] = []
    for lane in lanes:
        reason = git_reason(main, lane, ref, chain, own_cleanup.live(ctx, lane))
        if reason:
            lines.append(f"{PREFIX}: kept {lane.name}: {reason}")
        else:
            survivors.append(lane)
    return lines, survivors


def lane_reason(main: Path, name: str, ref: str, chain: set[str], ctx: own_cleanup.Context) -> str:
    lane = next((s for s in all_lanes(main) if s.name == name), None)
    if lane is not None:
        found = git_reason(main, lane, ref, chain, own_cleanup.live(ctx, lane))
        return found or "its lane folder still exists"
    head = own_cleanup.branch_head(main, f"{worktree.BRANCH_PREFIX}{name}")
    if head and _out(["merge-base", "--is-ancestor", head, ref], main)[0] != 0:
        return f"its lane is not merged into {ref.removeprefix('refs/remotes/')}"
    return ""


def cleanup_named(name: str, *, force: bool, repo_root: Path, environ: Mapping[str, str]) -> None:
    main = main_checkout(repo_root)
    found = worktree._resolve_worktree(name, main, repo_root, missing_ok=True)
    path, branch = found or (None, None)
    if path:
        asked = live_process.callers()
        sessions = own_cleanup.live_sessions(main, environ, asked)
        if used := own_cleanup.in_use(path, sessions, asked):
            raise SystemExit(f"worktree {name!r} not removed: {used}; end it, then clean up again")
    head = own_cleanup.branch_head(main, branch) if branch else ""
    existed = bool(path and path.exists())
    registered = {item.resolve(): ref for item, ref in registered_worktrees(main).items()}
    held = (registered.get(path.resolve()) if path else None) or ""
    held_head = own_cleanup.branch_head(main, held) if held and held != branch else ""
    worktree.cleanup(name, force=force, repo_root=repo_root)
    deleted = bool(branch and head) and not own_cleanup.branch_head(main, branch or "")
    if not deleted and not (existed and path is not None and not path.exists()):
        return
    remover = removal_log.remover(CLEANUP_COMMAND, environ)
    removal = removal_log.Removal(
        "worktree",
        removal_log.relative(path, main) if path else name,
        branch=branch or "",
        commit=head,
        remover=remover,
        branch_deleted=deleted,
    )
    print(f"  removal logged to {removal_log.write(git_common_dir(main), removal)}")
    if held_head and not own_cleanup.branch_head(main, held):
        gone = removal_log.Removal(
            "branch", held, branch=held, commit=held_head, remover=remover, branch_deleted=True
        )
        removal_log.write(git_common_dir(main), gone)


def pull_main(main: Path) -> str:
    ref = default_ref(main) if in_main(main) else ""
    if not ref:
        return ""
    branch = ref.removeprefix(f"refs/remotes/{REMOTE}/")
    code, current = _out(["branch", "--show-current"], main)
    if code != 0 or current != branch:
        return f"main: pull skipped, the main checkout is not on {branch}"
    code, dirty = _out(["status", "--porcelain", "--untracked-files=no"], main)
    if code != 0 or dirty:
        return "main: pull skipped, the main checkout has uncommitted changes"
    try:
        done = run(
            ["git", "pull", "--ff-only", "--quiet"], cwd=main, check=False, timeout=PULL_TIMEOUT_S
        )
    except subprocess.SubprocessError as exc:
        return f"main: pull skipped: {exc}"
    if done.returncode != 0:
        return f"main: pull --ff-only refused: {(done.stderr or done.stdout).strip()[:200]}"
    return ""


def session_start(main: Path, environ: Mapping[str, str]) -> list[str]:
    pulled = pull_main(main)
    return [line for line in (pulled, *counted(prune(main, environ))) if line]


def counted(lines: list[str]) -> list[str]:
    kept = [line for line in lines if ORDINARY.search(line)]
    shown = [line for line in lines if line not in kept]
    if kept:
        items = "item" if len(kept) == 1 else "items"
        shown.append(f"{PREFIX}: kept {len(kept)} {items}; `{COMMAND}` names each with its reason")
    return shown


def add_parser(worktree_sub: argparse._SubParsersAction) -> None:
    worktree_sub.add_parser(
        "prune-merged",
        help="Remove merged, clean lanes of no open record from the main checkout, local only",
    )
    sweep = worktree_sub.add_parser(
        "prune", help="Classify every harness branch by its record and remove the finished ones"
    )
    sweep.add_argument("--json", action="store_true", help="print each branch as JSON")
    sweep.add_argument("--dry-run", action="store_true", help="change nothing")
    sweep.add_argument(
        "--approve",
        action="append",
        default=[],
        metavar="BRANCH",
        help="act on a branch with no metadata or made by another session",
    )


def cmd_sweep(args: argparse.Namespace, main: Path, environ: Mapping[str, str]) -> int:
    options = lane_sweep.Options(
        approve=frozenset(args.approve),
        dry_run=args.dry_run,
        merged_heads=lane_sweep.gh_merged_heads,
    )
    return lane_sweep.report(main_checkout(main), environ, options, args.json)


def cmd_prune(_args: argparse.Namespace, main: Path, environ: Mapping[str, str]) -> int:
    lines = prune(main, environ)
    removed = [line for line in lines if REMOVED.match(line)]
    for line in [line for line in lines if line not in removed] + removed:
        print(line)
    if removed:
        print(f"{PREFIX}: removals logged to {removal_log.location(git_common_dir(main))}")
    return 0
