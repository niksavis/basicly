from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from . import landed
from .checkout import git

REMOTE = landed.REMOTE
PR_PREFIX = "pr"


def remote_head(main: Path, branch: str) -> str | None:
    listed = git(["ls-remote", "--heads", REMOTE, f"refs/heads/{branch}"], cwd=main, check=False)
    if listed.returncode != 0:
        return None
    return listed.stdout.split()[0] if listed.stdout.strip() else ""


def _local(main: Path, sha: str) -> bool:
    return git(["cat-file", "-e", f"{sha}^{{commit}}"], cwd=main, check=False).returncode == 0


def _base_head(main: Path, base: str | None) -> tuple[str, str]:
    head = remote_head(main, base) if base else ""
    if head is None:
        return "", f"git ls-remote {REMOTE} failed for the base {base}, so it was not compared"
    if not head:
        return "", f"origin has no base branch {base!r} to compare it with"
    return head, ""


def _fresh(main: Path, head: str, tip: str, started: str | None) -> bool:
    trunk = git(["rev-list", "--first-parent", tip], cwd=main, check=False).stdout.split()
    return head in trunk and (not started or head.startswith(started) or started.startswith(head))


def _keep_reason(main: Path, branch: str, head: str, base: str | None, started: str | None) -> str:
    tip, absent = _base_head(main, base)
    if absent:
        return absent
    shown = f"{REMOTE}/{base}"
    if not _local(main, head) or not _local(main, tip):
        return f"its head or {shown} is not fetched here; run git fetch {REMOTE} and clean up again"
    if _fresh(main, head, tip, started):
        return f"it has no commit of its own beyond {shown}"
    verdict = landed.judge(main, head, tip, shown)
    if verdict.held:
        return ""
    return f"{verdict.why}; land it, or delete it by hand with: {_by_hand(branch, head)}"


def _base_on_origin(main: Path, branch: str) -> str:
    if needed := landed.base_of(main, branch):
        return needed
    names = ["HEAD", "refs/heads/*"]
    listed = git(["ls-remote", "--symref", REMOTE, *names], cwd=main, check=False)
    if listed.returncode != 0:
        return f"git ls-remote {REMOTE} failed, so its other names were not checked"
    for line in listed.stdout.splitlines():
        target, _, name = line.partition("\t")
        if target == f"ref: refs/heads/{branch}":
            return f"{name} on {REMOTE} is another name of it"
    return ""


def _delete(main: Path, branch: str, head: str) -> str:
    ref = f"refs/heads/{branch}"
    argv = ["push", f"--force-with-lease={ref}:{head}", REMOTE, f":{ref}"]
    gone = git(argv, cwd=main, check=False)
    return "" if gone.returncode == 0 else f"git push refused the delete: {gone.stderr.strip()}"


def delete_landed(main: Path, branch: str, base: str | None, started: str | None = None) -> str:
    if git(["remote", "get-url", REMOTE], cwd=main, check=False).returncode != 0:
        return ""
    head = remote_head(main, branch)
    if head is None:
        return f"kept {REMOTE}/{branch}: git ls-remote {REMOTE} failed, so it was not checked"
    if not head:
        return ""
    reason = _keep_reason(main, branch, head, base, started)
    reason = reason or _base_on_origin(main, branch) or _delete(main, branch, head)
    if reason:
        return f"kept {REMOTE}/{branch}: {reason}"
    return f"deleted {REMOTE}/{branch}: {REMOTE}/{base} holds its work"


def reclaim(main: Path, branch: str, record: Any) -> str:
    base, started = (record.base, record.base_head) if record else (None, None)
    note = delete_landed(main, branch, base, started)
    if note.startswith("deleted"):
        print(f"  {note}")
        return ""
    return note


def _default_base(main: Path) -> str | None:
    listed = git(["ls-remote", "--symref", REMOTE, "HEAD"], cwd=main, check=False)
    for line in listed.stdout.splitlines():
        if line.startswith("ref: refs/heads/"):
            return line.removeprefix("ref: refs/heads/").split("\t")[0]
    return None


def lane_extras(main: Path, lane: str) -> list[tuple[str, str]] | None:
    patterns = [f"refs/heads/harness/{lane}-*", f"refs/heads/{PR_PREFIX}/{lane}/*"]
    listed = git(["ls-remote", "--heads", REMOTE, *patterns], cwd=main, check=False)
    if listed.returncode != 0:
        return None
    name = re.escape(lane)
    wanted = re.compile(rf"refs/heads/(harness/{name}-[0-9]+|{PR_PREFIX}/{name}/[0-9a-f]{{12}})")
    found = []
    for line in listed.stdout.splitlines():
        head, _, ref = line.partition("\t")
        if match := wanted.fullmatch(ref.strip()):
            found.append((match.group(1), head))
    return found


def _by_hand(branch: str, head: str) -> str:
    ref = f"refs/heads/{branch}"
    return f"git push --force-with-lease={ref}:{head} {REMOTE} :{ref}"


def _extra_note(main: Path, branch: str, head: str, base: str, tip: str) -> str:
    kept = f"kept {REMOTE}/{branch}:"
    if not _local(main, head):
        return (
            f"{kept} head {head[:12]} is not fetched here; "
            f"run git fetch {REMOTE} and clean up again"
        )
    if needed := _base_on_origin(main, branch):
        return f"{kept} {needed}"
    shown = f"{REMOTE}/{base}"
    verdict = landed.judge(main, head, tip, shown)
    if not verdict.held:
        return (
            f"{kept} head {head[:12]} is not on {shown}: {verdict.why}; land it, "
            f"or delete it by hand with: {_by_hand(branch, head)}"
        )
    if refused := _delete(main, branch, head):
        return (
            f"{kept} {refused}; check git ls-remote {REMOTE} refs/heads/{branch}, "
            f"then delete it by hand with: {_by_hand(branch, head)}"
        )
    return f"deleted {REMOTE}/{branch}: head {head[:12]} is on {shown} (ancestor)"


def delete_lane_extras(
    main: Path, lane: str, base: str | None, owners: Mapping[str, str]
) -> list[str]:
    if git(["remote", "get-url", REMOTE], cwd=main, check=False).returncode != 0:
        return []
    found = lane_extras(main, lane)
    retry = f"run git fetch {REMOTE}, then basicly worktree cleanup {lane} again"
    kept = f"kept the retry and pr branches of {lane}"
    if found is None:
        return [f"{kept}: git ls-remote {REMOTE} failed; {retry}"]
    if not found:
        return []
    base = base or _default_base(main)
    tip, absent = _base_head(main, base)
    if absent or base is None:
        return [f"{kept}: {absent or 'origin has no default branch'}; {retry}"]
    if not _local(main, tip):
        return [f"{kept}: {REMOTE}/{base} is not fetched here; {retry}"]
    notes = []
    for branch, head in found:
        if branch in owners:
            notes.append(
                f"kept {REMOTE}/{branch}: it is the branch of lane {owners[branch]}; "
                f"clean up that lane with basicly worktree cleanup {owners[branch]}"
            )
            continue
        notes.append(_extra_note(main, branch, head, base, tip))
    return notes


def report_extras(main: Path, lane: str, record: Any, sessions: list[Any]) -> None:
    owners = {other.branch: other.name for other in sessions if other.name != lane}
    for note in delete_lane_extras(main, lane, record.base if record else None, owners):
        print(f"  {note}")
