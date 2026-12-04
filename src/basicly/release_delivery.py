from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import checkout, ci_landing, delivery_pr, gh_cli

REMOTE = "origin"


@dataclass(frozen=True)
class Release:
    tag: str
    date: str
    record: str


def lane_name(tag: str) -> str:
    return f"release-{tag}"


def _git(root: Path, *args: str) -> tuple[int, str]:
    done = checkout.git(list(args), cwd=root, check=False)
    return done.returncode, (done.stdout or "").strip()


def awaited(root: Path, written: list[str]) -> str:
    base = checkout.current_branch(root)
    paths = delivery_pr.changed(root, f"{REMOTE}/{base}", "HEAD")
    paths = None if paths is None else [*paths, *written]
    flows = delivery_pr.started(root, base, paths, delivery_pr.PUSH)
    return f"push the tag only after these are green on the merge commit: {', '.join(flows)}"


def _again(cut: Release) -> str:
    return f"basicly release {cut.tag.removeprefix('v')} --issue {cut.record}"


def repair(root: Path, cut: Release, commit: str) -> str:
    source = _git(root, "rev-parse", f"{commit}^2")[1]
    return (
        f"that commit never gets the tag; in a new lane run git revert {source[:12]} and fix the "
        f"cause, land the lane, then run {_again(cut)}"
    )


def _green(
    root: Path, cut: Release, commit: str, gh: ci_landing.Gh, clock: ci_landing.Clock
) -> tuple[str, ...]:
    base = checkout.current_branch(root)
    before = _git(root, "rev-parse", f"{commit}^1")[1]
    merged = ci_landing.Candidate(lane_name(cut.tag), cut.record, before, commit)
    state = f"the release commit merged as {commit[:12]}, but its push run on {base}"
    try:
        return delivery_pr.green_after_merge(root, base, merged, gh, clock)
    except delivery_pr.RedPushError as error:
        raise delivery_pr.PrDeliveryError(
            f"{state} is not green, so {cut.tag} is not created: {error}; "
            f"{repair(root, cut, commit)}"
        ) from error
    except delivery_pr.PrDeliveryError as error:
        raise delivery_pr.PrDeliveryError(
            f"{state} is not proved, so {cut.tag} is not created: {error}; "
            f"to continue, run {_again(cut)}"
        ) from error


def publish(
    root: Path, cut: Release, commit: str, gh: ci_landing.Gh, clock: ci_landing.Clock
) -> tuple[str, ...]:
    pushed = _green(root, cut, commit, gh, clock)
    tag = cut.tag
    code, held = _git(root, "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}")
    if code == 0 and held != commit:
        raise delivery_pr.PrDeliveryError(
            f"the local tag {tag} names {held[:12]}, not the release merge {commit[:12]}; "
            f"nothing is pushed; check git show {tag}"
        )
    if code != 0 and _git(root, "tag", "-a", tag, "-m", f"{tag} ({cut.date})", commit)[0] != 0:
        raise delivery_pr.PrDeliveryError(
            f"the release commit merged as {commit[:12]}, but git tag {tag} was refused; "
            f"to continue, run {_again(cut)}"
        )
    if _git(root, "push", "-q", REMOTE, f"refs/tags/{tag}")[0] != 0:
        raise delivery_pr.PrDeliveryError(
            f"{tag} is tagged here on {commit[:12]}, but git push of the tag was refused; "
            f"nothing was force-pushed; to continue, run {_again(cut)}"
        )
    return pushed


def deliver(
    root: Path,
    cut: Release,
    gh: ci_landing.Gh = gh_cli.run,
    clock: ci_landing.Clock | None = None,
) -> list[str]:
    base = checkout.current_branch(root)
    head = _git(root, "rev-parse", "HEAD")[1]
    destination = _git(root, "rev-parse", f"{REMOTE}/{base}")[1]
    candidate = ci_landing.Candidate(lane_name(cut.tag), cut.record, destination, head)
    try:
        landed = delivery_pr.deliver(root, candidate, base, gh, clock)
    except delivery_pr.PrDeliveryError as error:
        raise delivery_pr.PrDeliveryError(f"{error}; {cut.tag} is not created") from error
    if _git(root, "merge-base", "--is-ancestor", landed.commit, f"{REMOTE}/{base}")[0] != 0:
        raise delivery_pr.PrDeliveryError(
            f"{REMOTE}/{base} does not hold the merge commit {landed.commit[:12]}, so {cut.tag} "
            f"is not created; run git fetch {REMOTE} and check {landed.pull_request}"
        )
    pushed = publish(root, cut, landed.commit, gh, clock or ci_landing.Clock())
    return [
        f"{landed.pull_request} merged as {landed.commit[:12]}; {', '.join(pushed)} green on it; "
        f"tagged {cut.tag} on it and pushed the tag",
        *landed.notes,
    ]
