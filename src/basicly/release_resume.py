from __future__ import annotations

import re
import sys
from typing import TYPE_CHECKING

from . import (
    checkout,
    ci_landing,
    consumer_proof,
    delivery_pr,
    gh_cli,
    landing_lock,
    macos_gate,
    release,
    release_delivery,
    release_history,
)

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

REMOTE = release_delivery.REMOTE


def _git(root: Path, *args: str) -> tuple[int, str]:
    done = checkout.git(list(args), cwd=root, check=False)
    return done.returncode, (done.stdout or "").strip()


def merged(root: Path, version: str) -> str | None:
    base = f"{REMOTE}/{checkout.current_branch(root)}"
    path = release.VERSION_FILE.as_posix()
    if _git(root, "fetch", "-q", REMOTE)[0] != 0:
        raise delivery_pr.PrDeliveryError(
            f"git fetch {REMOTE} failed, so the release commit of v{version} cannot be read; "
            "nothing is changed; run the release again"
        )
    held = release.VERSION_RE.search(_git(root, "show", f"{base}:{path}")[1])
    if held is None or held.group("version") != version:
        return None
    search = ["log", "-1", "--first-parent", "-m", "-G^__version__"]
    commit = _git(root, *search, "--format=%H", base, "--", path)[1]
    subject = _git(root, "log", "-1", "--format=%s", f"{commit}^2")[1] if commit else ""
    return commit if subject.startswith(release.COMMIT_SUBJECT) else None


def _date(root: Path, commit: str, tag: str, fallback: str) -> str:
    notes = _git(root, "show", f"{commit}:{release.CHANGELOG_FILE.as_posix()}")[1]
    found = re.search(rf"^## {re.escape(tag)} - (\d{{4}}-\d{{2}}-\d{{2}})$", notes, re.MULTILINE)
    return found.group(1) if found else fallback


def refusals(
    root: Path, cut: release_delivery.Release, commit: str, args: argparse.Namespace
) -> list[str]:
    if cut.tag in release_history.advertised(root):
        return [f"{cut.tag} is already published on {REMOTE}; nothing is changed"]
    found = []
    if _git(root, "diff", "--quiet", f"{commit}^2", commit)[0] != 0:
        found.append(
            f"the merge {commit[:12]} differs from the release commit that CI proved; "
            f"{release_delivery.repair(root, cut, commit)}"
        )
    if checkout.is_linked_checkout(root):
        found.append("refusing to release from a linked worktree; run this in the main checkout")
    if args.autonomous:
        shipping = args.shipping
        found.append(release.autonomy_refusal(root, args.root or args.issue, shipping=shipping))
    found += [macos_gate.refusal(root), consumer_proof.open_issue_refusal(root)]
    return [reason for reason in found if reason]


def attempt(
    args: argparse.Namespace,
    root: Path,
    plan: release.ReleasePlan,
    gh: ci_landing.Gh = gh_cli.run,
    clock: ci_landing.Clock | None = None,
) -> int | None:
    if plan.version != plan.current_version:
        return None
    tag = plan.tag
    try:
        commit = merged(root, plan.version)
        if commit is None:
            return None
        cut = release_delivery.Release(tag, _date(root, commit, tag, plan.date), args.issue)
        if reasons := refusals(root, cut, commit, args):
            for reason in reasons:
                print(f"refused:  {reason}", file=sys.stderr)
            return 1
        print(f"release:  {tag} merged as {commit[:12]} and has no tag yet; the command resumes it")
        if args.dry_run:
            print(f"step:     tag {commit[:12]} and push {tag} when its push workflows are green")
            print("step:     (dry run: nothing was written)")
            return 0
        lane = f"{landing_lock.RELEASE_LANE}{tag}"
        with landing_lock.hold(root, lane=lane, record=args.issue):
            runs = release_delivery.publish(root, cut, commit, gh, clock or ci_landing.Clock())
    except (
        delivery_pr.PrDeliveryError,
        landing_lock.LandingLockedError,
        release_history.HistoryError,
    ) as error:
        print(f"refused:  {error}", file=sys.stderr)
        return 1
    print(f"step:     {', '.join(runs)} green on {commit[:12]}; tagged {tag} and pushed the tag")
    for line in release.install_lines(plan.version):
        print(f"install:  {line}")
    return 0
