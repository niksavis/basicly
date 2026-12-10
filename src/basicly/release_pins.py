from __future__ import annotations

import argparse
import json
import shutil
import subprocess  # nosec B404
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import release

SUBJECT = "chore(release): move install pins to v{version} ({issue})"


@dataclass(frozen=True)
class PinMove:
    steps: tuple[str, ...] = ()
    refusals: tuple[str, ...] = ()


def release_state(repo_root: Path, tag: str) -> str:
    gh = shutil.which("gh")
    if gh is None:
        return "error"
    shown = subprocess.run(  # noqa: S603 — resolved gh receives a literal argv and a tag; no shell  # nosec B603
        [gh, "release", "view", tag, "--json", "isDraft"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if shown.returncode != 0:
        return "unpublished" if "release not found" in shown.stderr + shown.stdout else "error"
    try:
        draft = json.loads(shown.stdout).get("isDraft")
    except ValueError, AttributeError:
        return "error"
    return "unpublished" if draft else "published"


def pinned_versions(repo_root: Path) -> set[str]:
    return {
        found.group("version")
        for rel in release.pin_paths(repo_root)
        if (repo_root / rel).is_file()
        for found in release.INSTALL_PIN_RE.finditer((repo_root / rel).read_text(encoding="utf-8"))
    }


def _tree_refusal(repo_root: Path, version: str) -> str | None:
    engine = release.read_version(repo_root)
    if engine != version:
        return f"the engine is at {engine}, not {version}; move pins only to the released version"
    if release._git(repo_root, ["status", "--porcelain"]).stdout.strip():
        return "working tree is not clean; commit or stash first"
    others = sorted(pinned_versions(repo_root) - {version})
    if not others:
        return f"the install pins already name v{version}"
    if len(others) > 1:
        return f"the install pins name several versions: {', '.join(others)}; set them to one"
    return None


def _refusals(repo_root: Path, version: str, state: Callable[[Path, str], str]) -> list[str]:
    refused = _tree_refusal(repo_root, version)
    if refused is not None:
        return [refused]
    tag = f"v{version}"
    found = state(repo_root, tag)
    if found == "error":
        return [f"gh release view {tag} failed; run it by hand to see why"]
    if found != "published":
        return [f"{tag} is not a published release; move the pins after the release publishes"]
    return []


def _rewrite(repo_root: Path, plan: release.ReleasePlan) -> None:
    release._rewrite_pins(repo_root, plan)
    left = sorted(pinned_versions(repo_root) - {plan.version})
    if left:
        raise SystemExit(f"install pins still name {', '.join(left)} after the rewrite")


def move_pins(
    repo_root: Path,
    version: str,
    *,
    issue_id: str,
    state: Callable[[Path, str], str] = release_state,
) -> PinMove:
    refusals = _refusals(repo_root, version, state)
    if refusals:
        return PinMove(refusals=tuple(refusals))
    previous = sorted(pinned_versions(repo_root) - {version})[0]
    sites = release.pin_sites(repo_root, previous)
    plan = release.ReleasePlan(current_version=previous, version=version, date="", pins=sites)
    try:
        _rewrite(repo_root, plan)
    except SystemExit as exc:
        release._restore(repo_root)
        raise SystemExit(f"{exc}; the tree was restored") from exc
    paths = [site.path.as_posix() for site in sites]
    release._git(repo_root, ["add", "--", *paths])
    release._git(repo_root, ["commit", "-q", "-m", SUBJECT.format(version=version, issue=issue_id)])
    branch = release._git(repo_root, ["branch", "--show-current"]).stdout.strip()
    return PinMove(
        steps=(
            f"moved install pins v{previous} -> v{version}: {', '.join(paths)}",
            f"NOT pushed: run git push origin {branch}, then open a pull request",
        )
    )


def cmd_release_pins(args: argparse.Namespace) -> int:
    root = Path(release._git(Path.cwd(), ["rev-parse", "--show-toplevel"]).stdout.strip())
    result = move_pins(root, args.version, issue_id=args.issue)
    for reason in result.refusals:
        print(f"refused:  {reason}", file=sys.stderr)
    for step in result.steps:
        print(f"step:     {step}")
    return 1 if result.refusals else 0
