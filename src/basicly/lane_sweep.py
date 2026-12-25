from __future__ import annotations

import json
import re
import shutil
import subprocess  # nosec B404
import sys
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from . import (
    landed,
    lane_bundle,
    lane_meta,
    lane_owner,
    own_cleanup,
    removal_log,
    tracker,
    worktree,
)
from .checkout import git, git_common_dir, main_checkout, run

PREFIX = "lane sweep"
COMMAND = "basicly worktree prune"
REMOTE = "origin"
GH_TIMEOUT_S = 30
REMOVE = "remove"
BUNDLE = "bundle-remove"
KEEP = "keep"
FAILED = "failed"
REPORT = "report"
DONE = {REMOVE: "removed", BUNDLE: "bundled and removed"}
READ_FAILURES = (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError)

type Statuses = Callable[[Path], dict[str, str]]
type MergedHeads = Callable[[Path, str], list[str] | None]
type Comment = Callable[[Path, str, str], None]


@dataclass(frozen=True)
class Verdict:
    branch: str
    head: str
    kind: str
    action: str
    record: str = ""
    lane: str = ""
    reason: str = ""

    def line(self) -> str:
        owner = f", record {self.record}" if self.record else ""
        why = f": {self.reason}" if self.reason else ""
        return f"{PREFIX}: {self.action} {self.branch} ({self.kind}{owner}){why}"

    def as_json(self) -> dict[str, str]:
        return {
            "branch": self.branch,
            "head": self.head,
            "class": self.kind,
            "action": self.action,
            "record": self.record,
            "lane": self.lane,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class Scope:
    main: Path
    ref: str
    session: str
    statuses: dict[str, str] | None
    now: datetime
    live: dict[Path, str]
    held: tuple[Path, ...]


def statuses(main: Path) -> dict[str, str]:
    if not tracker.has_ledger(main):
        raise RuntimeError("this repository has no tracker ledger")
    return {str(r.get("id")): str(r.get("status") or "") for r in tracker.all_records(main)}


def comment(main: Path, record: str, text: str) -> None:
    tracker.add_comment(main, record, text)


def _slug(url: object) -> str:
    found = re.search(r"[/:]([^/:]+/[^/:]+?)(?:\.git)?/?$", str(url).split("/pull/")[0])
    return found[1].lower() if found else ""


def _proves(item: object, ref: str, origin: str) -> bool:
    return (
        isinstance(item, dict)
        and bool(item.get("headRefOid"))
        and item.get("baseRefName") == ref
        and item.get("isCrossRepository") is False
        and _slug(item.get("url")) == origin
    )


def gh_merged_heads(main: Path, branch: str) -> list[str] | None:
    ref = default_ref(main).removeprefix(f"refs/remotes/{REMOTE}/")
    argv = ["gh", "pr", "list", "--head", branch, "--base", ref, "--state", "merged"]
    argv = [*argv, "--json", "headRefOid,baseRefName,isCrossRepository,url"]
    try:
        done = run(argv, cwd=main, check=False, timeout=GH_TIMEOUT_S)
        found = json.loads(done.stdout) if done.returncode == 0 else None
    except OSError, ValueError, subprocess.SubprocessError:
        return None
    if not isinstance(found, list):
        return None
    origin = _slug(_out(["remote", "get-url", REMOTE], main)[1])
    heads = [str(item["headRefOid"]) for item in found if origin and _proves(item, ref, origin)]
    return heads if heads or not found else None


def record_from_name(name: str, ids: Collection[str]) -> str:
    for ident in ids:
        core = ident.split("-", 1)[-1]
        for form in {core.replace(".", "-"), core.replace(".", "")}:
            if form and (name == form or name.startswith(f"{form}-")):
                return ident
    return ""


def _out(args: list[str], main: Path) -> tuple[int, str]:
    done = git(args, cwd=main, check=False)
    return done.returncode, (done.stdout or "").strip()


def default_ref(main: Path) -> str:
    code, ref = _out(["symbolic-ref", "--quiet", f"refs/remotes/{REMOTE}/HEAD"], main)
    ref = ref if code == 0 and ref else f"refs/remotes/{REMOTE}/main"
    return ref if _out(["rev-parse", "--verify", "--quiet", ref], main)[0] == 0 else ""


def is_merged(main: Path, head: str, ref: str) -> bool:
    return landed.judge(main, head, ref, ref).held


def on_trunk(main: Path, head: str, ref: str) -> bool:
    code, text = _out(["rev-list", "--first-parent", ref], main)
    return code == 0 and head in text.split()


def _fresh(base: Verdict) -> Verdict:
    reason = (
        "no commits of its own beyond the main line, so nothing proves it merged; "
        "remove it with basicly worktree cleanup when it is done"
    )
    return replace(base, kind="fresh", action=KEEP, reason=reason)


def _expired(meta: lane_meta.LaneMeta | None, now: datetime) -> bool:
    if meta is None or meta.purpose != "experiment" or not meta.expires:
        return False
    try:
        return datetime.fromisoformat(meta.expires) <= now
    except ValueError:
        return False


def _unowned(base: Verdict, merged: bool) -> Verdict:
    if merged:
        return replace(base, kind="merged", action=REMOVE)
    return replace(base, reason="no lane metadata and no record in its name")


def _owned(
    scope: Scope, base: Verdict, meta: lane_meta.LaneMeta | None, merged: bool, status: str
) -> Verdict:
    if status != "closed":
        if _expired(meta, scope.now):
            return replace(base, kind="expired", action=REMOVE if merged else BUNDLE)
        return replace(base, kind="open", action=KEEP)
    if merged and meta is None and on_trunk(scope.main, base.head, scope.ref):
        return _fresh(base)
    if merged:
        return replace(base, kind="merged", action=REMOVE)
    return replace(base, kind="closed", action=BUNDLE)


def _squashed(verdict: Verdict, scope: Scope, merged_heads: MergedHeads | None) -> Verdict:
    if verdict.kind != "closed" or merged_heads is None:
        return verdict
    heads = merged_heads(scope.main, verdict.branch)
    if heads is None:
        name = verdict.branch.removeprefix(worktree.BRANCH_PREFIX)
        reason = (
            "GitHub did not clearly show that a pull request of this repository merged it; "
            f"when you need none of it, run basicly worktree cleanup {name} --force"
        )
        return replace(verdict, action=KEEP, reason=reason)
    if not heads:
        return verdict
    if verdict.head in heads:
        return replace(verdict, kind="squash-merged", action=REMOVE)
    reason = "it moved after its pull request merged"
    return replace(verdict, kind="squash-merged", action=KEEP, reason=reason)


def classify(
    scope: Scope,
    branch: str,
    head: str,
    meta: lane_meta.LaneMeta | None,
    merged_heads: MergedHeads | None = None,
) -> Verdict:
    name = branch.removeprefix(worktree.BRANCH_PREFIX)
    base = Verdict(branch, head, "unknown", REPORT)
    if scope.statuses is None:
        return replace(
            base, kind="owner-unreadable", action=KEEP, reason="the tracker was not read"
        )
    owner = meta.record if meta else record_from_name(name, scope.statuses)
    merged = is_merged(scope.main, head, scope.ref)
    if not owner:
        if merged and on_trunk(scope.main, head, scope.ref):
            return _fresh(base)
        return _unowned(base, merged)
    status = scope.statuses.get(owner)
    base = replace(base, record=owner)
    if status is None:
        reason = f"the tracker holds no record {owner}"
        return replace(base, kind="owner-unreadable", action=KEEP, reason=reason)
    return _squashed(_owned(scope, base, meta, merged, status), scope, merged_heads)


def _owner(branch: str, meta: lane_meta.LaneMeta | None, scope: Scope) -> str:
    if meta is not None:
        return meta.record
    return record_from_name(branch.removeprefix(worktree.BRANCH_PREFIX), scope.statuses or {})


def gate(
    verdict: Verdict, meta: lane_meta.LaneMeta | None, scope: Scope, approve: Collection[str]
) -> Verdict:
    if verdict.action not in DONE or verdict.branch in approve:
        return verdict
    if meta is None:
        why = "no lane metadata"
    elif not meta.session or meta.session != scope.session:
        why = f"made by session {meta.session or 'unknown'}"
    else:
        return verdict
    reason = f"{why}; run {COMMAND} --approve {verdict.branch}"
    return replace(verdict, action=f"would-{verdict.action}", reason=reason)


def guard(verdict: Verdict, scope: Scope, lane: Path | None) -> Verdict:
    if verdict.action not in DONE:
        return verdict
    if needed := landed.base_of(scope.main, verdict.branch):
        return replace(verdict, action=KEEP, reason=needed)
    if lane is None or not lane.exists():
        return verdict
    holds = scope.live.get(lane.resolve(), "") or own_cleanup.clean(lane)
    if lane.resolve() == scope.main.resolve():
        holds = "it is the main checkout"
    if any(path.resolve().is_relative_to(lane.resolve()) for path in scope.held):
        holds = "this command runs inside it"
    return replace(verdict, action=KEEP, reason=holds) if holds else verdict


def act(
    scope: Scope, verdict: Verdict, lane: Path | None, environ: Mapping[str, str], note: Comment
) -> Verdict:
    bundle = "none"
    if verdict.action == BUNDLE:
        try:
            where, since = lane_bundle.write(scope.main, verdict.branch, verdict.head, scope.ref)
            base = scope.ref.removeprefix("refs/remotes/")
            text = (
                f"[{PREFIX}] {verdict.branch} at {verdict.head} bundled to {where}; removal "
                f"follows. The bundle holds only the commits {base} lacked at {since}, so a "
                f"restore needs a clone that holds {since}"
            )
            note(scope.main, verdict.record, text)
            bundle = str(where)
        except (*READ_FAILURES, tracker.TrackerWriteRefusedError) as exc:
            return replace(verdict, action=FAILED, reason=str(exc))
    held = lane_bundle.drop(scope.main, verdict.branch, verdict.head, lane)
    if held:
        return replace(verdict, action=FAILED, reason=held)
    lane_bundle.forget(scope.main, verdict.branch)
    done = replace(verdict, action=DONE[verdict.action])
    try:
        removal_log.write(
            git_common_dir(scope.main),
            removal_log.Removal(
                "worktree" if lane else "branch",
                removal_log.relative(lane, scope.main) if lane else verdict.branch,
                branch=verdict.branch,
                commit=verdict.head,
                remover=removal_log.remover(COMMAND, environ),
                branch_deleted=True,
            ),
        )
    except READ_FAILURES as exc:
        missed = removal_log.missed(exc, lane, verdict.head, bundle)
        return replace(done, reason="; ".join(filter(None, (done.reason, missed))))
    return done


@dataclass(frozen=True)
class Options:
    approve: Collection[str] = ()
    dry_run: bool = False
    records: Statuses = statuses
    comment: Comment = comment
    merged_heads: MergedHeads | None = gh_merged_heads
    now: datetime | None = None
    record: str = ""
    held: tuple[Path, ...] = ()


def _scope(main: Path, environ: Mapping[str, str], options: Options, ref: str) -> Scope:
    try:
        found: dict[str, str] | None = options.records(main)
    except READ_FAILURES:
        found = None
    return Scope(
        main,
        ref,
        lane_owner.session_id(environ),
        found,
        options.now or datetime.now(UTC),
        own_cleanup.live_sessions(main, environ),
        options.held or (Path.cwd(),),
    )


def sweep(main: Path, environ: Mapping[str, str], options: Options | None = None) -> list[Verdict]:
    options = options or Options()
    ref = default_ref(main)
    if not ref:
        return [Verdict("", "", "skipped", KEEP, reason=f"no {REMOTE} default branch")]
    scope = _scope(main, environ, options, ref)
    verdicts = []
    for branch, head, lane in lane_bundle.branches(main):
        meta = lane_meta.read(main, branch)
        if options.record and _owner(branch, meta, scope) != options.record:
            continue
        verdict = classify(scope, branch, head, meta, options.merged_heads)
        verdict = guard(gate(verdict, meta, scope, options.approve), scope, lane)
        verdict = replace(verdict, lane=str(lane) if lane else "")
        if verdict.action in DONE and options.dry_run:
            verdict = replace(verdict, action=f"would-{verdict.action}")
        elif verdict.action in DONE:
            try:
                verdict = act(scope, verdict, lane, environ, options.comment)
            except READ_FAILURES as exc:
                verdict = replace(verdict, action=FAILED, reason=str(exc))
        verdicts.append(verdict)
    if not options.dry_run and not options.record:
        for branch, missed in lane_bundle.stale(main, removal_log.remover(COMMAND, environ)):
            verdicts.append(Verdict(branch, "", "session", DONE[REMOVE], reason=missed))
    return verdicts


def after_close(cwd: Path, record: str, environ: Mapping[str, str]) -> list[str]:
    try:
        main = main_checkout(cwd)
        heads = gh_merged_heads if shutil.which("gh") else None
        options = Options(
            records=statuses,
            comment=comment,
            merged_heads=heads,
            record=record,
            held=(cwd, Path.cwd()),
        )
        verdicts = sweep(main, environ, options)
    except READ_FAILURES as exc:
        return [f"{PREFIX}: kept the lanes of {record}: {exc}"]
    return [verdict.line() for verdict in verdicts if verdict.branch]


def report(main: Path, environ: Mapping[str, str], options: Options, json_out: bool) -> int:
    verdicts = sweep(main, environ, options)
    failed = sum(verdict.action == FAILED for verdict in verdicts)
    if json_out:
        print(json.dumps([v.as_json() for v in verdicts], indent=2))
    else:
        for verdict in verdicts:
            print(verdict.line())
    if options.dry_run:
        print(f"{PREFIX}: dry run, nothing changed", file=sys.stderr)
    if failed:
        print(f"{PREFIX}: {failed} action(s) did not complete", file=sys.stderr)
    unlogged = sum(removal_log.MISSED in v.reason for v in verdicts)
    if unlogged:
        print(f"{PREFIX}: {unlogged} removal(s) are missing from the removal log", file=sys.stderr)
    return 1 if failed or unlogged else 0
