from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from . import (
    base_lock,
    decompose,
    owned_store,
    tracker,
    tracker_paths,
    verify,
)
from .worktree import git

MERGE_GATE = "merge"


LANDING_ROUTE = (
    "basicly no longer lands a branch: push the branch, open a pull request, "
    "and merge it with `gh pr merge` once CI is green on its head"
)

ENGINE_PATHS = (owned_store.LEDGER_DIR.as_posix() + "/",)


VERIFY_FOREIGN = "verify-foreign"


@dataclass(frozen=True)
class MergeResult:
    name: str
    status: str
    detail: str
    checks: tuple[verify.CheckResult, ...] = ()

    @property
    def merged(self) -> bool:
        return self.status == "merged"

    @property
    def foreign(self) -> bool:

        return self.status == VERIFY_FOREIGN


def branch_head(repo_root: Path, branch: str) -> str | None:

    proc = git(["rev-parse", "--verify", f"refs/heads/{branch}"], cwd=repo_root, check=False)
    head = proc.stdout.strip()
    return head if proc.returncode == 0 and head else None


def is_ancestor(repo_root: Path, commit: str, target: str) -> bool:

    return (
        git(["merge-base", "--is-ancestor", commit, target], cwd=repo_root, check=False).returncode
        == 0
    )


ENGINE_TRACKER_PATHS = (tracker_paths.LEDGER_DIR_NAME.as_posix(),)

LEDGER_GLOBS = ("events-*.jsonl", "pending-*.jsonl")


def is_engine_tracker_path(path: str) -> bool:
    return tracker_paths.is_ledger_path(path)


def foreign_dirt(repo_root: Path) -> tuple[str, ...]:

    lines = git(["status", "--porcelain"], cwd=repo_root).stdout.splitlines()
    paths = [line[3:] for line in lines if line.strip()]
    return tuple(path for path in paths if not is_engine_tracker_path(path))


def skipped_tracker_commit_warning(repo_root: Path) -> str:

    foreign = foreign_dirt(repo_root)
    if not foreign:
        return ""
    return (
        "WARNING tracker state NOT committed — these paths are dirty in the base "
        f"checkout and are not the loop's to commit: {', '.join(foreign)}; stash or "
        "commit them and re-run the advance to publish the tracker state"
    )


class TrackerCommitRefusedError(RuntimeError):
    pass


def commit_tracker_state(
    repo_root: Path,
    bead: str,
    *,
    action: str = "sync tracker state for the harness loop",
    wait_s: float = base_lock.WAIT_S,
    on_retry: Callable[[str], None] | None = None,
) -> bool:

    with base_lock.hold(repo_root, wait_s=wait_s):
        return _commit_tracker_state(repo_root, bead, action=action, on_retry=on_retry)


def _commit_tracker_state(
    repo_root: Path, bead: str, *, action: str, on_retry: Callable[[str], None] | None = None
) -> bool:
    if owned_store.packaged_kit("vault_cli").harness_config(repo_root) is not None:
        return False
    paths = _dirty_paths(repo_root)
    if not all(is_engine_tracker_path(path) for path in paths):
        return False
    shards = tracker.pending_shards(repo_root)
    if not paths and not shards:
        return False
    tracker.fold_pending_shards(repo_root)
    git(["add", *ENGINE_TRACKER_PATHS], cwd=repo_root)
    _commit_staged_tracker_state(repo_root, f"chore(tracker): {action} ({bead})", on_retry)
    return True


def _dirty_paths(repo_root: Path) -> list[str]:
    lines = git(["status", "--porcelain"], cwd=repo_root).stdout.splitlines()
    return [line[3:] for line in lines if line.strip()]


def _commit_staged_tracker_state(
    repo_root: Path, message: str, on_retry: Callable[[str], None] | None
) -> None:

    try:
        git(["commit", "-m", message], cwd=repo_root)
    except RuntimeError as first:
        refused = str(first)
    else:
        return
    try:
        git(["commit", "-m", message], cwd=repo_root)
    except RuntimeError as again:
        raise TrackerCommitRefusedError(str(again)) from again
    if on_retry is not None:
        on_retry(f"tracker-sync commit refused once and taken on a retry ({refused})")


def known_bead_ids(repo_root: Path) -> set[str] | None:

    vault = owned_store.packaged_kit("vault_cli").harness_config(repo_root) is not None
    ledger = owned_store.present_ledger(repo_root) if vault else tracker_paths.ledger_dir(repo_root)
    ids: set[str] = set()
    for log in sorted(found for glob in LEDGER_GLOBS for found in ledger.glob(glob)):
        for raw_line in log.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict) and isinstance(event.get("record"), str):
                ids.add(event["record"])
    return ids if vault else ids or None


LANDING_TIMINGS_FILE = Path(".basicly/usage/landing-timings.json")


def _write_landing_timing(repo_root: Path, bead: str, entry: dict[str, object]) -> None:

    path = repo_root / LANDING_TIMINGS_FILE
    try:
        loaded = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except OSError, ValueError:
        loaded = {}
    try:
        records: dict[str, list] = loaded if isinstance(loaded, dict) else {}
        records.setdefault(bead, []).append(entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        gitignore = path.parent / ".gitignore"
        if not gitignore.exists():
            gitignore.write_text("*\n", encoding="utf-8")
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    except OSError, ValueError:
        return


def record_post_merge_verification(
    repo_root: Path, bead: str, report: verify.VerifyReport, source: verify.VerifyReport | None
) -> None:
    _write_landing_timing(
        repo_root,
        bead,
        {
            "recorded_at": datetime.now(UTC).isoformat(),
            "phase": "post-merge-verify",
            "status": "pass" if report.passed else "fail",
            "total_s": report.duration_s,
            "verify_run_id": report.run_id,
            "source_run_id": source.run_id if source else "",
            "executed": [r.name for r in report.results if not r.reused_from],
            "reused": [r.name for r in report.results if r.reused_from],
        },
    )


def coupled_lanes(
    conflicts: tuple[str, ...],
    scopes: Mapping[str, tuple[str, ...]],
    *,
    bounced: str,
) -> tuple[str, ...]:

    collided = {path for path in conflicts if not _engine_owned(path)}
    if not collided:
        return ()
    return tuple(
        bead
        for bead, scope in sorted(scopes.items())
        if bead != bounced and _scope_covers(scope, collided)
    )


def branch_changed_paths(repo_root: Path, base: str, branch: str) -> tuple[str, ...]:

    proc = git(["diff", "--name-only", f"{base}...{branch}"], cwd=repo_root, check=False)
    if proc.returncode != 0:
        return ()
    return tuple(sorted({line.strip() for line in proc.stdout.splitlines() if line.strip()}))


def out_of_scope_paths(changed: Iterable[str], scope: tuple[str, ...]) -> tuple[str, ...]:

    if not scope:
        return ()
    return tuple(
        sorted(
            path
            for path in {raw.strip() for raw in changed if raw.strip()}
            if not _engine_owned(path) and not _scope_covers(scope, {path})
        )
    )


def _scope_covers(scope: tuple[str, ...], paths: set[str]) -> bool:

    return any(decompose.globs_overlap(path, glob) for glob in scope for path in paths)


def declared_scopes(repo_root: Path, beads: Iterable[str]) -> dict[str, tuple[str, ...]]:

    scopes: dict[str, tuple[str, ...]] = {}
    for bead in beads:
        found = decompose.bead_class_and_scope(repo_root, bead)
        if found is not None:
            scopes[bead] = found[1]
    return scopes


def _engine_owned(path: str) -> bool:

    normalized = path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return any(normalized.lstrip("/").startswith(prefix) for prefix in ENGINE_PATHS)
