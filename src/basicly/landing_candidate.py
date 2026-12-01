from __future__ import annotations

import hashlib
import shlex
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from . import lane_fork, rebase, worktree
from .checkout import git

SUFFIX = "--replay"
CONFLICT = "replay-conflicts"
DIFFERS = "replay-differs"
UNAVAILABLE = "not-ready"


@dataclass(frozen=True)
class Replayed:
    session: worktree.Session | None = None
    status: str = ""
    detail: str = ""
    conflicts: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.status


def name_of(lane: str) -> str:
    return lane + SUFFIX


def diff_digest(cwd: Path, *refs: str) -> str:
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "diff"
        git(["diff", f"--output={out}", *refs], cwd=cwd)
        return hashlib.sha256(out.read_bytes()).hexdigest()


def _head(cwd: Path, ref: str) -> str:
    done = git(["rev-parse", "--verify", "-q", ref], cwd=cwd, check=False)
    return done.stdout.strip() if done.returncode == 0 else ""


def _contains(cwd: Path, ancestor: str, head: str) -> bool:
    done = git(["merge-base", "--is-ancestor", ancestor, head], cwd=cwd, check=False)
    return done.returncode == 0


def engine_inside(path: Path, engine: Path) -> bool:
    return engine.resolve().is_relative_to(path.resolve())


def _as_lane(lane: worktree.Session, found: worktree.Session) -> worktree.Session:
    return replace(found, name=lane.name)


def _reusable(root: Path, found: worktree.Session, upstream: str, want: str) -> bool:
    tip = _head(root, f"refs/heads/{found.branch}")
    return (
        bool(tip)
        and found.path.is_dir()
        and _head(found.path, "HEAD") == tip
        and _contains(root, upstream, tip)
        and _contains(root, found.base_head, tip)
        and diff_digest(root, found.base_head, tip) == want
    )


def build(root: Path, lane: worktree.Session, engine: Path, bead: str) -> Replayed:
    head = _head(root, f"refs/heads/{lane.branch}")
    try:
        upstream, left_out = lane_fork.upstream(lane.name, lane.base, root)
    except SystemExit as error:
        return Replayed(
            status=UNAVAILABLE,
            detail=(
                f"cannot fetch the upstream of {lane.base} to check lane {lane.name}: "
                f"{str(error).split(': ', 1)[-1]}; nothing was pushed; run the merge again"
            ),
        )
    if not head or _contains(root, upstream, head):
        return Replayed()
    if left_out:
        return Replayed(
            status=DIFFERS,
            detail=(
                f"local {lane.base} holds {len(left_out)} commit(s) that {upstream} lacks, so a "
                f"candidate on {upstream} would not match {lane.base}; the lane is unchanged; "
                f"push or drop them, then run the merge again"
            ),
        )
    if carried := rebase.merge_commits(root, lane.base, lane.branch):
        return Replayed(
            status=rebase.MERGE_COMMIT_ON_BRANCH,
            detail=(
                f"{lane.branch} carries {len(carried)} merge commit(s), so no candidate can "
                f"replay it onto {lane.base}: {', '.join(carried)}; the lane is unchanged"
            ),
        )
    reused = _existing(root, lane, head, upstream, engine)
    return reused if reused is not None else _replay(root, lane, head, bead)


def _existing(
    root: Path, lane: worktree.Session, head: str, upstream: str, engine: Path
) -> Replayed | None:
    found = worktree.load_session(name_of(lane.name), root)
    if found is not None:
        want = diff_digest(root, f"{found.base_head}...{head}")
        if _reusable(root, found, upstream, want):
            return Replayed(_as_lane(lane, found))
        if engine_inside(found.path, engine):
            return Replayed(
                status=DIFFERS,
                detail=(
                    f"the replay candidate {found.name} no longer matches lane {lane.name} at "
                    f"{head[:12]} on {upstream}; nothing was pushed; run the merge from the "
                    f"base checkout to rebuild it"
                ),
            )
        discard(root, found)
    return None


def _replay(root: Path, lane: worktree.Session, head: str, bead: str) -> Replayed:
    made = worktree.create(name_of(lane.name), base=lane.base, repo_root=root)
    start = _head(made.path, "HEAD")
    want = diff_digest(root, f"{start}...{head}")
    fork = git(["merge-base", start, head], cwd=root).stdout.strip()
    picked = git(["cherry-pick", f"{fork}..{head}"], cwd=made.path, check=False)
    if picked.returncode != 0:
        conflicts = rebase.unmerged_paths(made.path)
        git(["cherry-pick", "--abort"], cwd=made.path, check=False)
        discard(root, made)
        where = f" in: {', '.join(conflicts)}" if conflicts else ""
        return Replayed(
            status=CONFLICT,
            detail=(
                f"replaying lane {lane.name} at {head[:12]} onto {lane.base} at {start[:12]} "
                f"conflicts{where}; the lane is unchanged; rebuild it on {lane.base}"
            ),
            conflicts=conflicts,
        )
    regenerated = rebase.refresh_generated(root, made.path, bead)
    got = diff_digest(root, start, _head(made.path, "HEAD"))
    if got != want:
        discard(root, made)
        return Replayed(
            status=DIFFERS,
            detail=(
                f"replaying lane {lane.name} onto {lane.base} at {start[:12]} changes its diff: "
                f"sha256 {want[:12]} before, {got[:12]} after"
                + (f" (regenerated {', '.join(regenerated)})" if regenerated else "")
                + f", so the decided diff would not land; the lane is unchanged; rebuild it on "
                f"{lane.base}"
            ),
        )
    return Replayed(_as_lane(lane, made))


def discard(root: Path, candidate: worktree.Session) -> None:
    worktree.cleanup(name_of(candidate.name.removesuffix(SUFFIX)), force=True, repo_root=root)


def finish(root: Path, candidate: worktree.Session, engine: Path, *, landed: bool) -> str:
    if not landed:
        command = shlex.join(["basicly", "worktree", "cleanup", name_of(candidate.name)])
        return (
            f"the replay candidate {name_of(candidate.name)} stays, so a rerun proves the same "
            f"head; remove it with {command} once the lane is rebuilt or dropped"
        )
    if engine_inside(candidate.path, engine):
        command = shlex.join(["basicly", "worktree", "cleanup", name_of(candidate.name)])
        return f"the replay candidate runs this engine; clean it up from the base: {command}"
    discard(root, candidate)
    return ""


def handoff(root: Path, candidate: worktree.Session, lane: str, bead: str) -> str:
    command = shlex.join([
        "uv",
        "run",
        "--project",
        str(candidate.path),
        "--directory",
        str(root),
        "basicly",
        "worktree",
        "merge",
        lane,
        "--bead",
        bead,
        "--delivery",
        "pr",
        "--close",
    ])
    return (
        f"lane {lane} changes the landing engine and is behind its base, so it lands from the "
        f"replay candidate {name_of(lane)} that holds both; nothing was pushed; run `{command}`"
    )
