from __future__ import annotations

from pathlib import Path

from . import checkout, consumer_proof_tree, release_history
from .config import load_worktree_config

UNREADABLE = "cannot read the tags of origin"


def section_heading(tag: str) -> str:
    return f"## {tag} - "


def merged_section(repo_root: Path, tag: str) -> bool:
    try:
        text = (repo_root / "CHANGELOG.md").read_text(encoding="utf-8")
    except OSError:
        return False
    return any(line.startswith(section_heading(tag)) for line in text.splitlines())


def _rev(repo_root: Path, ref: str) -> str | None:
    found = checkout.git(["rev-parse", "--verify", "--quiet", ref], cwd=repo_root, check=False)
    return found.stdout.strip() if found.returncode == 0 and found.stdout.strip() else None


def _origin_head(repo_root: Path) -> str | None:
    base = load_worktree_config(repo_root).base_branch or "main"
    found = checkout.git(["ls-remote", "origin", f"refs/heads/{base}"], cwd=repo_root, check=False)
    if found.returncode != 0 or not found.stdout.split():
        return None
    return found.stdout.split()[0]


def published(repo_root: Path) -> dict[str, str] | None:
    try:
        return release_history.advertised(repo_root)
    except release_history.HistoryError:
        return None


def refusals(repo_root: Path, tag: str) -> list[str]:
    head = _rev(repo_root, "HEAD^{commit}") or ""
    remote = published(repo_root)
    if remote is None:
        return [
            f"{UNREADABLE}, so the command cannot tell whether {tag} is published; "
            "check `git ls-remote --tags origin`, then run this command again"
        ]
    if tag in remote:
        return [f"{tag} is already published on origin at {remote[tag][:12]}; nothing to resume"]
    reasons: list[str] = []
    main = _origin_head(repo_root)
    held = (
        main is not None
        and checkout.git(
            ["merge-base", "--is-ancestor", head, main], cwd=repo_root, check=False
        ).returncode
        == 0
    )
    if not held:
        reasons.append(
            f"HEAD {head[:12]} is not on the main branch of origin; merge the release pull "
            "request, run `git pull` on main, then run this command again"
        )
    local = _rev(repo_root, f"refs/tags/{tag}^{{commit}}")
    if local is not None and local != head:
        reasons.append(
            f"the local tag {tag} points at {local[:12]}, not at HEAD {head[:12]}, and origin "
            f"does not hold it, so it was never published: run `git tag -d {tag}`, "
            "then run this command again"
        )
    if (proof := consumer_proof_tree.refusal(repo_root)) is not None:
        reasons.append(proof)
    return reasons


def tagged_head(repo_root: Path, tag: str) -> bool:
    head = _rev(repo_root, "HEAD^{commit}")
    return head is not None and _rev(repo_root, f"refs/tags/{tag}^{{commit}}") == head
