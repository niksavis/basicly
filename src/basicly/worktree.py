from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from . import (
    checkout,
    held_branch,
    landed,
    lane_fork,
    lane_hooks,
    lane_lock,
    lane_meta,
    lane_unseen,
    lefthook_artifacts,
    lefthook_binary,
    remote_branches,
    stopped_git,
    tracker_paths,
    verify_log,
    worktree_contents,
    worktree_preservation,
)
from .checkout import (
    current_branch,
    git,
    git_common_dir,
    main_checkout,
    registered_worktrees,
    worktrees_root,
)
from .config import load_project_paths, load_verify_config
from .hooks import hook_stages, install_hooks, load_hook_specs
from .lane_deps import provision_deps

BRANCH_PREFIX = "harness/"

is_linked_checkout = checkout.is_linked_checkout
run = checkout.run


def now_iso() -> str:
    return datetime.now(UTC).astimezone().isoformat()


@dataclass
class Session:
    name: str
    branch: str
    base: str
    base_head: str
    worktree_path: str
    created_at: str

    @property
    def path(self) -> Path:
        return Path(self.worktree_path)

    @property
    def stale(self) -> bool:

        return not self.path.exists()


def sessions_dir(cwd: Path | str | None = None) -> Path:
    directory = git_common_dir(cwd) / "basicly-worktrees"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def session_file(name: str, cwd: Path | str | None = None) -> Path:
    return sessions_dir(cwd) / f"{name}.json"


def save_session(session: Session, cwd: Path | str | None = None) -> None:
    session_file(session.name, cwd).write_text(
        json.dumps(asdict(session), indent=2) + "\n", encoding="utf-8"
    )


def load_session(name: str, cwd: Path | str | None = None) -> Session | None:
    path = session_file(name, cwd)
    if not path.exists():
        return None
    return Session(**json.loads(path.read_text(encoding="utf-8")))


def list_sessions(cwd: Path | str | None = None) -> list[Session]:
    return [
        Session(**json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(sessions_dir(cwd).glob("*.json"))
    ]


def install_worktree_hooks(worktree: Path) -> str:
    stages = hook_stages(load_hook_specs())
    if not stages:
        return "hooks: none defined"
    if note := lane_hooks.left_alone(worktree, stages):
        return note
    ok, message = install_hooks(worktree, stages, load_project_paths(worktree).core_root / "hooks")
    if not ok:
        raise RuntimeError(f"worktree hooks could not be installed: {message}")
    return f"hooks: {', '.join(stages)} — {message}"


def refresh_hooks(main: Path) -> str:
    try:
        return install_worktree_hooks(main)
    except RuntimeError as exc:
        print(f"warning: {exc}", file=sys.stderr)
        return "hooks: not refreshed"


def validate_worktree_name(name: str) -> None:

    reserved = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
    if (
        re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,249}", name) is None
        or ".." in name
        or name.endswith(".")
        or name.lower().endswith(".lock")
        or name.split(".", 1)[0].upper() in reserved
    ):
        raise SystemExit(
            f"invalid worktree name {name!r}: use one portable name starting with a letter "
            "or digit, at most 250 characters long, and containing only letters, digits, "
            "'.', '_' or '-'; reserved "
            "device names, '..', trailing dots and '.lock' are not allowed"
        )


def _provision_worktree(session: Session, repo_root: Path | str | None) -> list[str]:

    worktree = session.path
    main = main_checkout(repo_root)
    notes: list[str] = []
    if (main / tracker_paths.LEDGER_DIR_NAME).is_dir():
        target_ledger = worktree / tracker_paths.LEDGER_DIR_NAME
        target_ledger.mkdir(parents=True, exist_ok=True)
        (target_ledger / tracker_paths.REDIRECT_NAME).write_text(f"{main}\n", encoding="utf-8")
        notes.append(
            f"{(tracker_paths.LEDGER_DIR_NAME / tracker_paths.REDIRECT_NAME).as_posix()}: "
            "tracker shared with the base checkout"
        )
    live = [
        item.path
        for item in list_sessions(repo_root)
        if not item.stale and item.name != session.name
    ]
    notes += provision_deps(worktree, [main, *live])
    notes += lefthook_artifacts.provision_lane(worktree, [main, *live])
    notes.append(install_worktree_hooks(worktree))
    return notes


def create(
    name: str,
    base: str | None = None,
    repo_root: Path | str | None = None,
    meta: lane_meta.LaneMeta | None = None,
) -> Session:

    validate_worktree_name(name)
    base = base or current_branch(repo_root)
    branch = f"{BRANCH_PREFIX}{name}"
    worktree = worktrees_root(repo_root) / name
    if worktree.exists():
        raise SystemExit(f"worktree path already exists: {worktree}")
    if load_session(name, repo_root) is not None:
        raise SystemExit(f"a worktree named {name!r} already exists; clean it up first")
    lane_hooks.refuse_conflict(main_checkout(repo_root), hook_stages(load_hook_specs()))
    start, base_head, left_out = lane_fork.fork_point(name, base, repo_root)
    worktree.parent.mkdir(parents=True, exist_ok=True)
    _add_with_meta(repo_root, worktree, branch, start, meta)
    session = Session(name, branch, base, base_head, str(worktree), now_iso())
    save_session(session, repo_root)
    try:
        notes = _provision_worktree(session, repo_root)
    except (OSError, RuntimeError) as exc:
        raise RuntimeError(
            f"worktree {name!r} provisioning failed: {exc}\nCheckout, branch and session "
            f"are retained; inspect {worktree}, then run `basicly worktree cleanup {name}` "
            "before recreating it. Preserve any work before cleanup."
        ) from exc
    print(f"Created worktree {name!r}")
    print(f"  path:   {worktree}")
    print(f"  branch: {branch}  (base {base} @ {base_head})")
    lane_fork.announce(base, start, base_head, left_out)
    for note in notes:
        print(f"  {note}")
    return session


def _add_with_meta(
    repo_root: Path | str | None,
    worktree: Path,
    branch: str,
    start: str,
    meta: lane_meta.LaneMeta | None,
) -> None:
    options = lane_lock.add_options(repo_root, meta)
    saved = lane_meta.snapshot(repo_root, branch) if meta is not None else {}
    try:
        if meta is not None:
            lane_meta.write(repo_root, branch, meta)
        git(["worktree", "add", *options, str(worktree), "-b", branch, start], cwd=repo_root)
    except Exception:
        if meta is not None:
            lane_meta.restore(repo_root, branch, saved)
        raise


def _resolve_worktree(
    name: str,
    main: Path,
    repo_root: Path | str | None = None,
    *,
    missing_ok: bool = False,
) -> tuple[Path, str | None] | None:

    session = load_session(name, repo_root)
    if session is not None:
        validate_worktree_name(name)
        identity = (
            ("name", session.name, name),
            ("worktree path", session.path.resolve(), (worktrees_root(main) / name).resolve()),
            ("branch", session.branch, f"{BRANCH_PREFIX}{name}"),
        )
        for field, stored, expected in identity:
            if stored != expected:
                raise SystemExit(
                    f"cleanup refuses session identity for {name!r}: its {field} must "
                    f"be {expected!r}, got {stored!r}"
                )
        return session.path, session.branch

    target = Path(name)
    for path, branch in registered_worktrees(main).items():
        if path == target or path.name == name:
            return path, branch
    if missing_ok:
        return None
    raise SystemExit(
        f"no worktree named {name!r}: no session record and no registered worktree "
        f"matches it. Run `git worktree list` to see them."
    )


def stale_sessions(cwd: Path | str | None = None) -> list[Session]:

    return [session for session in list_sessions(cwd) if session.stale]


def _reclaim_branch(
    main: Path, branch: str, base: str | None, *, force: bool, purge: bool = True
) -> str:

    ref = f"refs/heads/{branch}"
    known = git(["show-ref", "--verify", "--quiet", ref], cwd=main, check=False).returncode
    if known != 0:
        return "" if known == 1 else f"git show-ref could not check it (exit {known})"
    lane = branch.startswith(BRANCH_PREFIX)
    kept = landed.base_of(main, branch) or ("" if lane else landed.default_unknown(main))
    kept = kept or ("" if force else stopped_git.stopped(main))
    head = held_branch.commit_at(main, ref)
    holder = ""
    if not force and not kept:
        holder, kept = held_branch.holding_base(main, branch, base)
        step = held_branch.next_step(main, branch, base) if kept and base else ""
        kept = f"{kept}; {step}" if step else kept
    if kept:
        return kept
    why = "forced" if force else f"{holder} holds its commits"
    if base and purge and not force:
        refused = held_branch.delete_proved(main, branch, head)
    else:
        deleted = git(["branch", "-D" if force else "-d", branch], cwd=main, check=False)
        refused = (deleted.stderr or deleted.stdout).strip() if deleted.returncode else ""
    if refused:
        return f"git refused to delete it: {refused}"
    print(f"  deleted branch {branch} (was {head}): {why}")
    return ""


def cap_refusal(concurrency: int, cwd: Path | str | None = None) -> str:

    sessions = list_sessions(cwd)
    stale = [session for session in sessions if session.stale]
    live = len(sessions) - len(stale)
    if live < concurrency:
        return ""
    refusal = (
        f"worktree concurrency cap reached ({live}/{concurrency} live); clean up a "
        "worktree or raise [worktree].concurrency in basicly.toml"
    )
    if not stale:
        return refusal
    names = ", ".join(sorted(session.name for session in stale))
    return (
        f"{refusal}. {len(stale)} record(s) whose checkout is already gone hold no slot "
        f"but are still listed — reclaim them with `basicly worktree cleanup <name> "
        f"--force`: {names}"
    )


RemovalVerdict = worktree_contents.RemovalVerdict
classify_worktree_tree = worktree_contents.classify_worktree_tree


def _worktree_removal_verdict(worktree: Path) -> RemovalVerdict:

    return lane_unseen.judged(_tree_verdict(worktree), worktree)


def _tree_verdict(worktree: Path) -> RemovalVerdict:

    try:
        proc = git(
            ["status", "--porcelain", "--ignored=matching", "--ignore-submodules=none"],
            cwd=worktree,
            check=False,
        )
    except OSError, RuntimeError:
        return RemovalVerdict(
            may_remove=False,
            holds=(
                "git could not be run in the worktree, so its contents are unknown; "
                "refusing to remove it (pass force to discard the tree regardless)"
            ),
            indeterminate=True,
        )
    try:
        retained = []
        generated: set[Path] = set()
        archive: set[Path] = set()
        failure_logs = tuple(
            verify_log.log_path(worktree, check.name).name
            for check in load_verify_config(worktree).checks
        )
        for line in proc.stdout.splitlines():
            found = worktree_contents.kept_files(worktree, line, failure_logs)
            if found is None:
                retained.append(line)
            else:
                generated.update(found.delete, found.archive)
                archive.update(found.archive)
        verdict = classify_worktree_tree(proc.returncode, "\n".join(retained))
        if generated and verdict.may_remove:
            tracked = set(git(["ls-files", "-z"], cwd=worktree).stdout.split("\0"))
            held = [path for path in generated if path.relative_to(worktree).as_posix() in tracked]
            if held:
                return RemovalVerdict(False, f"generated artifact is tracked: {held[0]}")
        return RemovalVerdict(
            verdict.may_remove, verdict.holds, verdict.indeterminate, tuple(sorted(archive))
        )
    except ValueError as exc:
        return RemovalVerdict(False, str(exc))
    except (OSError, RuntimeError) as exc:
        return RemovalVerdict(False, f"managed worktree artifacts could not be read: {exc}", True)


def _assert_removable_checkout(
    main: Path, worktree: Path, branch: str | None, held: held_branch.Held | None = None
) -> None:

    target = worktree.resolve()
    if target == main.resolve():
        raise SystemExit("cleanup refuses to remove the primary checkout")
    registered = {path.resolve(): ref for path, ref in registered_worktrees(main).items()}
    if target not in registered:
        raise SystemExit(f"cleanup refuses an existing checkout that is not registered: {worktree}")
    if registered[target] != (held.branch if held else branch):
        raise SystemExit(
            f"cleanup refuses {worktree}: its registered branch is {registered[target]!r}, "
            f"expected {branch!r}"
        )
    if lane_lock.held_by_other(main, worktree, branch):
        if moved := lane_lock.mismatch(main, worktree, branch):
            raise SystemExit(f"worktree {worktree.name!r} is {moved}")
        raise SystemExit(
            f"worktree {worktree.name!r} is locked; finish its active session, then "
            "unlock it explicitly before cleanup"
        )


def _remove_checkout(
    main: Path, worktree: Path, branch: str | None, held: held_branch.Held | None, *, force: bool
) -> None:
    _assert_removable_checkout(main, worktree, branch, held)
    verdict = _worktree_removal_verdict(worktree)
    if not verdict.may_remove and not force:
        if verdict.indeterminate:
            raise SystemExit(f"worktree {worktree.name!r} not removed: {verdict.holds}")
        raise SystemExit(
            f"worktree {worktree.name!r} has uncommitted changes; commit them or pass "
            f"force to discard:\n{verdict.holds}"
        )
    if verdict.indeterminate:
        print(f"  warning: forcing removal of {worktree.name!r} despite {verdict.holds}")
    if not force:
        manifest = worktree_preservation.preserve(main, worktree, verdict.preserve)
        final = _worktree_removal_verdict(worktree)
        if not final.may_remove or not worktree_preservation.matches(worktree, final, manifest):
            raise SystemExit(f"worktree changed during artifact preservation: {final.holds}")
    with lane_lock.lifted(main, worktree, branch):
        git(["worktree", "remove", "--force", str(worktree)], cwd=main)


def cleanup(
    name: str,
    *,
    force: bool = False,
    repo_root: Path | str | None = None,
    missing_ok: bool = False,
    local_only: bool = False,
) -> None:

    main = main_checkout(repo_root)
    resolved = _resolve_worktree(name, main, repo_root, missing_ok=missing_ok)
    if resolved is None:
        return
    worktree, branch = resolved
    lefthook_binary.refuse_cleanup(main, name)

    record = load_session(name, main)
    base = record.base if record else None
    held = None
    if worktree.exists():
        if not local_only:
            held = held_branch.prove(main, worktree, branch, base, _worktree_removal_verdict)
        force = force and held is None
        _remove_checkout(main, worktree, branch, held, force=force)
    stopped = lane_unseen.forget_missing(main, [(worktree, branch)], force=force)

    if (main / "lefthook.yml").exists():
        print(f"  {refresh_hooks(main)}")

    kept = _reclaim_branch(main, branch, base, force=force, purge=not local_only) if branch else ""
    kept = kept or stopped
    if held:
        owned = {item.branch for item in list_sessions(main)} | {held.base}
        print(f"  {held_branch.reclaim(main, held, BRANCH_PREFIX, owned)}")

    if not kept and branch and not local_only:
        kept = remote_branches.reclaim(main, branch, record)
    if not local_only and not stopped:
        remote_branches.report_extras(main, name, record, list_sessions(main))
    if not kept:
        session_file(name, main).unlink(missing_ok=True)
        print(f"Cleaned up worktree {name!r} (worktree + branch + metadata).")
    elif branch and held_branch.commit_at(main, f"refs/heads/{branch}"):
        noted = " and its record" if record else ""
        print(f"Removed worktree {name!r}; kept branch {branch}{noted} ({kept}).")
    else:
        noted = f"; kept the record of {branch}" if record else ""
        print(f"Removed worktree {name!r}{noted} ({kept}).")
